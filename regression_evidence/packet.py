"""Translate local packets into the same inputs accepted by the pure evaluator."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .data import Files, array, digest, obj
from .decision import evaluate
from .junit import junit
from .model import EvidenceError, Identity, Observation, Requirement, Review, number, token

IDENTITY_FIELDS = "runner variant suite classname name"


def identity(row: dict) -> Identity:
    return Identity(**{k: row[k] for k in IDENTITY_FIELDS.split()})


@dataclass(frozen=True, slots=True)
class Packet:
    review: Review
    files: Files
    version: int = 1
    plan: dict = field(default_factory=dict)
    context: dict = field(default_factory=dict)

    def verify_plan(self, expected: str | None) -> None:
        if expected is not None and self.context.get("plan_sha256") != expected:
            raise EvidenceError("Packet differs from the externally supplied plan digest")

    def compact(self) -> dict:
        result = self.review.as_dict()
        if self.version == 2:
            from dataclasses import asdict

            result.update(
                revision=self.review.revision,
                build=self.review.build,
                findings=[asdict(f) for f in self.review.findings],
                claims=[
                    {
                        "case": c.required.case,
                        "variant": c.required.identity.variant,
                        **asdict(c.claim),
                    }
                    for c in self.review.checks
                    if c.claim
                ],
            )
        return result

    def details(self) -> dict[str, Any]:
        from . import __version__

        return {
            "packet_version": self.version,
            "verifier": __version__,
            "policy": "release-1" if self.version == 2 else "spec-1",
            "plan": self.plan,
            "context": self.context,
            **self.review.details(),
            "digests": {name: digest(data) for name, data in sorted(self.files.contents.items())},
        }


def read(files: Files, *, adapters=None) -> Packet:
    manifest = obj(files.json("manifest.json"), "manifest")
    version = number(manifest.get("version", 1), "version")
    if version == 2:
        from .release import reconcile

        review, plan, context = reconcile(files, manifest, adapters=adapters)
        return Packet(review, files, 2, plan, context)
    if version != 1:
        raise EvidenceError(f"Unsupported manifest version {version}")
    obj(manifest, "manifest", "revision required runs", "version")
    target = token(manifest["revision"], "revision")
    requirements = []
    for item in array(manifest["required"], "required", nonempty=True):
        obj(item, "requirement", "case " + IDENTITY_FIELDS, "")
        requirements.append(Requirement(item["case"], identity(item)))
    observations: list[Observation] = []
    for run in array(manifest["runs"], "runs"):
        obj(run, "run", "runner variant revision attempt file", "")
        for name in ("runner", "variant", "revision"):
            token(run[name], name)
        number(run["attempt"], "attempt")
        observations.extend(junit(files.read(run["file"]), **run))
    return Packet(evaluate(requirements, observations, target=target), files)


def inspect_packet(directory: Path | str, *, adapters=None) -> Packet:
    return read(Files.directory(directory), adapters=adapters)


def review_packet(directory: Path | str, *, adapters=None) -> Review:
    return inspect_packet(directory, adapters=adapters).review

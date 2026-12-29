"""Version-pinned report extraction. Adapters cannot set the target or clear findings."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from ..junit import junit
from ..model import EvidenceError, number, token


@dataclass(frozen=True, slots=True)
class Source:
    file: str
    runner: str
    variant: str
    shard: str
    environment: str
    revision: str
    run: str


@dataclass(frozen=True, slots=True)
class Row:
    suite: str
    classname: str
    name: str
    outcome: str
    locator: str
    attempt: int = 1
    reason: str = ""

    def __post_init__(self):
        for field in ("suite", "classname", "name", "locator"):
            token(getattr(self, field), field)
        number(self.attempt, "attempt")
        if self.outcome not in ("passed", "skipped", "failed", "incomplete", "not-run"):
            raise EvidenceError(f"Invalid adapter outcome {self.outcome!r}")
        if self.reason != "":
            token(self.reason, "reason")


@dataclass(frozen=True, slots=True)
class Extraction:
    rows: tuple[Row, ...]
    warnings: tuple[str, ...] = ()

    def __post_init__(self):
        if not isinstance(self.rows, tuple) or not all(isinstance(r, Row) for r in self.rows):
            raise EvidenceError("Expected a tuple of adapter rows")
        if not isinstance(self.warnings, tuple):
            raise EvidenceError("Expected adapter warning tuple")
        for w in self.warnings:
            token(w, "warning")


@dataclass(frozen=True, slots=True)
class Profile:
    runner: str
    extract: Callable[[bytes, Source], Extraction]

    def __post_init__(self):
        token(self.runner, "profile runner")
        if not callable(self.extract):
            raise EvidenceError("Profile requires a callable extractor")


def _junit(raw: bytes, src: Source) -> Extraction:
    rows = junit(
        raw, runner=src.runner, variant=src.variant, revision=src.revision, attempt=1, file=src.file
    )
    return Extraction(
        tuple(
            Row(o.identity.suite, o.identity.classname, o.identity.name, o.outcome, o.locator)
            for o in rows
        )
    )


def registry(extra: Mapping[str, Profile] | None = None) -> dict[str, Profile]:
    """An explicit extension point for trusted applications. Never load code from a packet."""
    from . import ctrf, node_test, playwright, pytest_events, vitest

    result = {
        "junit-1": Profile("*", _junit),
        "pytest-9.0.2-events-1": Profile("pytest", pytest_events.extract),
        "playwright-1.58.2-json": Profile("playwright", playwright.extract),
        "node-25.2.1-events-1": Profile("node", node_test.extract),
        "pytest-json-ctrf-0.6.5": Profile("pytest", ctrf.extract),
        "playwright-ctrf-json-reporter-0.4.0": Profile("playwright", ctrf.extract),
        "vitest-4.0.18-observer-1": Profile("vitest", vitest.extract),
    }
    for key, value in (extra or {}).items():
        token(key, "profile")
        if key in result or not isinstance(value, Profile):
            raise EvidenceError(f"Conflicting or invalid profile {key}")
        result[key] = value
    return result

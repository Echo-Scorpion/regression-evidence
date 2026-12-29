"""Public value types. No file, clock, subprocess or network access."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


class EvidenceError(ValueError):
    """The supplied packet cannot be interpreted under the stated profile."""


def token(value: Any, field: str) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or any(ord(c) < 32 or 0x7F <= ord(c) <= 0x9F or 0xD800 <= ord(c) <= 0xDFFF for c in value)
    ):
        raise EvidenceError(f"{field} must be a nonblank string without control characters")
    return value


def number(value: Any, field: str, low: int = 1) -> int:
    if type(value) is not int or value < low:
        raise EvidenceError(f"{field} must be an integer >= {low}")
    return value


@dataclass(frozen=True, order=True, slots=True)
class Identity:
    runner: str
    variant: str
    suite: str
    classname: str
    name: str

    def __post_init__(self) -> None:
        for key in self.__slots__:
            token(getattr(self, key), key)

    def label(self) -> str:
        return " / ".join((self.runner, self.variant, self.suite, self.classname, self.name))


@dataclass(frozen=True, slots=True)
class Requirement:
    case: str
    identity: Identity
    slot: str = ""

    def __post_init__(self) -> None:
        token(self.case, "case")
        if not isinstance(self.identity, Identity):
            raise EvidenceError("Each requirement needs a test identity")
        if self.slot != "":
            token(self.slot, "slot")

    @property
    def key(self) -> tuple[str, str]:
        return self.case, self.identity.variant


@dataclass(frozen=True, slots=True)
class Observation:
    identity: Identity
    revision: str
    attempt: int
    outcome: str
    file: str = "memory"
    locator: str = ""
    build: str = ""
    slot: str = ""
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.identity, Identity):
            raise EvidenceError("Each observation needs a test identity")
        token(self.revision, "revision")
        number(self.attempt, "attempt")
        token(self.file, "file")
        for key in ("locator", "build", "slot", "reason"):
            if getattr(self, key) != "":
                token(getattr(self, key), key)
        if self.outcome not in ("passed", "skipped", "failed", "incomplete", "not-run"):
            raise EvidenceError(f"Unsupported test outcome {self.outcome!r}")


@dataclass(frozen=True, order=True, slots=True)
class Finding:
    code: str
    detail: str

    def __post_init__(self) -> None:
        token(self.code, "finding code")
        token(self.detail, "finding detail")


@dataclass(frozen=True, slots=True)
class ClaimResult:
    kind: str
    scenario: str
    subject: str
    expected: str
    status: str
    observed: str = ""
    sources: tuple[str, ...] = ()
    verified: tuple[str, ...] = ()
    outstanding: tuple[str, ...] = ()
    failed: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Check:
    required: Requirement
    status: str
    history: tuple[str, ...] = ()
    observations: tuple[Observation, ...] = ()
    excluded: tuple[Observation, ...] = ()
    notes: tuple[str, ...] = ()
    claim: ClaimResult | None = None

    @property
    def execution(self) -> str:
        return {
            "not-run": "confirmed unexecuted",
            "skipped": "skip recorded",
            "missing": "unknown",
            "stale": "unknown",
            "ambiguous": "conflicting evidence",
            "incomplete": "incomplete evidence",
        }.get(self.status, "result recorded")

    def as_dict(self) -> dict[str, Any]:
        case, variant = self.required.key
        return {
            "case": case,
            "variant": variant,
            "status": self.status,
            "history": list(self.history),
        }


@dataclass(frozen=True, slots=True)
class Review:
    revision: str
    checks: tuple[Check, ...]
    build: str = ""
    findings: tuple[Finding, ...] = ()

    @property
    def status(self) -> str:
        return (
            "complete"
            if self.checks
            and not self.findings
            and all(
                c.status == "passed" and (c.claim is None or c.claim.status == "supported")
                for c in self.checks
            )
            else "review"
        )

    def as_dict(self) -> dict[str, Any]:
        """Exact compact v1 output. Use details for provenance and additional holds."""
        return {"status": self.status, "checks": [c.as_dict() for c in self.checks]}

    def details(self) -> dict[str, Any]:
        result = asdict(self)
        for row, check in zip(result["checks"], self.checks):
            row["execution"] = check.execution
        return {"status": self.status, **result}

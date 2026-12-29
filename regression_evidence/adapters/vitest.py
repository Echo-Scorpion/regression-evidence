"""Vitest TestCase observer. Plain final-only JSON cannot establish a clean run."""

from __future__ import annotations

from ..data import array, decode, obj
from ..model import EvidenceError, number, token
from . import Extraction, Row, Source


def group(names: list) -> str:
    """JSON Pointer escaping avoids flattening a nested title into a single group."""
    return (
        "/".join(token(n, "group title").replace("~", "~0").replace("/", "~1") for n in names)
        or "~root"
    )


def extract(raw: bytes, source: Source) -> Extraction:
    d = obj(decode(raw, source.file), "Vitest observer", "vitest reason errors rows", "")
    if d["vitest"] != "4.0.18":
        raise EvidenceError("Unsupported Vitest version")
    warnings = []
    if d["reason"] not in ("passed", "failed") or number(d["errors"], "errors", 0):
        warnings.append("Interrupted Vitest run or unhandled errors")
    rows = []
    for i, r in enumerate(array(d["rows"], "rows")):
        obj(r, "case", "file groups name state expectedFailure retryCount repeatCount flaky", "")
        state = r["state"]
        if (
            state not in ("passed", "failed", "skipped", "pending")
            or type(r["expectedFailure"]) is not bool
            or not (r["flaky"] is None or type(r["flaky"]) is bool)
        ):
            raise EvidenceError("Unsupported Vitest state or flags")
        for k in ("retryCount", "repeatCount"):
            if r[k] is not None:
                number(r[k], k, 0)
        reason = ""
        if state == "pending":
            state, reason = "incomplete", "Pending result"
        elif state == "passed":
            if r["expectedFailure"]:
                state, reason = "incomplete", "An expected failure can be reported as passed"
            elif r["flaky"] is not False or r["retryCount"] != 0 or r["repeatCount"] != 0:
                state, reason = "incomplete", "Attempt history unavailable or multiple executions"
        rows.append(
            Row(
                r["file"],
                group(array(r["groups"], "groups")),
                r["name"],
                state,
                f"rows[{i}]",
                reason=reason,
            )
        )
    failed = any(r.outcome == "failed" for r in rows)
    if d["reason"] in ("passed", "failed") and (d["reason"] == "failed") != failed:
        warnings.append("Vitest completion reason disagrees with the recorded tests")
    return Extraction(tuple(rows), tuple(warnings))

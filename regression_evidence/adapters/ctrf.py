"""Selected fields for two specific CTRF exporters. Profiles are declared by the producer."""

from __future__ import annotations

from collections import Counter

from ..data import array, canonical, decode, obj
from ..model import EvidenceError, number, token
from . import Extraction, Row, Source
from .vitest import group


def _result(entry: dict, *, require_raw: bool = False) -> str:
    status = token(entry["status"], "status")
    raw = entry.get("rawStatus")
    if raw is not None:
        token(raw, "rawStatus")
    if status == "failed" or raw in ("failed", "timedOut", "error"):
        return "failed"
    if status in ("skipped", "pending", "disabled") or raw in ("skipped", "xfailed"):
        return "skipped"
    if status == "passed" and (raw == "passed" or raw is None and not require_raw):
        return "passed"
    return "incomplete"


def _identity(test: dict, source: Source) -> tuple[str, str, str] | None:
    path = [token(s, "suite element") for s in array(test["suite"], "suite", nonempty=True)]
    name = token(test["name"], "name")
    if source.runner == "playwright":
        token(test.get("testId"), "testId")
        if len(path) < 2:
            raise EvidenceError("Expected Playwright project and file")
        if path[0] != source.variant:
            return None
        return path[1], group(path[2:]), name
    if len(path) != 1 or not name.startswith(path[0] + "::"):
        raise EvidenceError("Expected pytest file and matching full nodeid")
    return "pytest", path[0], name


def _rows(test: dict, source: Source, loc: str, warnings: list[str]) -> list[Row]:
    obj(test, "CTRF test", "name suite status retries")
    identity = _identity(test, source)
    if not identity:
        warnings.append(f"{loc} belongs to another Playwright project")
        return []
    suite, classname, name = identity
    if "parameters" in test:
        parameters = obj(test["parameters"], "parameters")
        name = canonical([name, parameters]).decode("ascii")
    retries = number(test["retries"], "retries", 0)
    earlier = array(test.get("retryAttempts", []), "retryAttempts")
    flaky = test.get("flaky", False)
    if type(flaky) is not bool:
        raise EvidenceError("Expected a boolean flaky flag")
    if retries != len(earlier):
        return [
            Row(
                suite,
                classname,
                name,
                "incomplete",
                loc,
                reason="Retry count and prior attempts disagree",
            )
        ]
    rows = []
    for i, a in enumerate(earlier, 1):
        obj(a, "prior attempt", "status")
        if "attempt" in a and number(a["attempt"], "attempt", 0) != i:
            warnings.append(f"{loc} unordered or duplicate retry attempts")
        rows.append(Row(suite, classname, name, _result(a), f"{loc}.retryAttempts[{i - 1}]", i))
    status = _result(test, require_raw=source.runner == "playwright")
    reason = ""
    if status == "passed" and (flaky or retries) and all(r.outcome == "passed" for r in rows):
        status = "incomplete"
        reason = "A retry was indicated without an earlier non-pass"
    elif status == "incomplete":
        reason = "Unknown or missing raw result"
    elif status != test["status"]:
        reason = "Raw outcome overrides reported status"
    rows.append(Row(suite, classname, name, status, loc, retries + 1, reason))
    return rows


def extract(raw: bytes, source: Source) -> Extraction:
    doc = obj(decode(raw, source.file), "CTRF", "specVersion results")
    results = obj(doc["results"], "CTRF results", "tool tests summary")
    tool = obj(results["tool"], "CTRF tool", "name")
    version = "1.0.0" if source.runner == "pytest" else "0.3.0"
    if doc["specVersion"] != version or tool["name"] != source.runner:
        raise EvidenceError("Unsupported CTRF tool or specification version")
    warnings = []
    for part in (doc, results):
        if "runId" in part and token(part["runId"], "runId") != source.run:
            warnings.append("CTRF runId disagrees with the recorded run")
    env = obj(results.get("environment", {}), "CTRF environment")
    if "commit" in env and token(env["commit"], "commit") != source.revision:
        warnings.append("CTRF commit disagrees with the recorded revision")
    tests = array(results["tests"], "CTRF tests")
    summary = obj(results["summary"], "CTRF summary", "tests")
    if number(summary["tests"], "tests", 0) != len(tests):
        warnings.append("CTRF total differs from observed rows")
    rows = []
    ids = set()
    # Compare the producer's summary to its own final labels before interpreting
    # raw status or applying any independent retry policy.
    counts: Counter[str] = Counter()
    for i, test in enumerate(tests):
        loc = f"results.tests[{i}]"
        rows.extend(_rows(test, source, loc, warnings))
        counts[token(test["status"], "status")] += 1
        if "testId" in test:
            key = token(test["testId"], "testId")
            if key in ids:
                warnings.append(f"{loc} duplicate producer test ID")
            ids.add(key)
    for label in ("passed", "failed", "skipped", "pending", "other"):
        if label in summary and number(summary[label], label, 0) != counts[label]:
            warnings.append(f"CTRF {label} count differs from reported final statuses")
    return Extraction(tuple(rows), tuple(warnings))

"""Read project-scoped Playwright JSON, retaining numeric retries and raw failures."""

from __future__ import annotations

from collections import Counter

from ..data import array, decode, obj
from ..model import EvidenceError, number, token
from . import Extraction, Row, Source
from .vitest import group


def _attempt(raw: dict, expected: str, status: str) -> tuple[str, str]:
    current = raw["status"]
    if current in ("failed", "timedOut"):
        return "failed", ("Expected failure recorded" if expected == "failed" else current)
    if current == "skipped":
        return "skipped", "Runner recorded a skip"
    if current == "interrupted":
        return "incomplete", "Interrupted attempt"
    if current != "passed":
        raise EvidenceError("Unknown Playwright result")
    if raw["workerIndex"] < 0:
        return "incomplete", "No worker executed the attempt"
    if array(raw.get("errors", []), "attempt errors") or raw.get("error") is not None:
        return "incomplete", "Pass contains unexpected error records"
    if expected != "passed" or status not in ("expected", "flaky"):
        return "incomplete", "Expectation differs from a clean pass"
    return "passed", ""


def _test(
    t: dict, path: str, source: Source, ident: tuple[str, str, str], warnings: list[str]
) -> list[Row]:
    obj(t, "test", "projectName expectedStatus status results")
    if token(t["projectName"], "projectName") != source.variant:
        warnings.append(f"{path} belongs to another project")
        return []
    results = array(t["results"], "results")
    status, expected = t["status"], t["expectedStatus"]
    if status not in ("expected", "unexpected", "skipped", "flaky") or expected not in (
        "passed",
        "failed",
        "skipped",
        "interrupted",
        "timedOut",
    ):
        raise EvidenceError("Unknown Playwright status")
    if not results:
        return [
            Row(*ident, "incomplete", path, reason="No execution results, possibly discovery only")
        ]
    rows = []
    for i, r in enumerate(results):
        obj(r, "attempt", "retry status workerIndex")
        number(r["workerIndex"], "workerIndex", -1)
        outcome, reason = _attempt(r, expected, status)
        rows.append(
            Row(*ident, outcome, f"{path}.results[{i}]", number(r["retry"], "retry", 0) + 1, reason)
        )
    # Each native test owns its own attempt series, even when titles collide.
    # A different record must never fill a missing first attempt in this one.
    if {r.attempt for r in rows} != set(range(1, len(rows) + 1)):
        warnings.append(f"{path} has an incomplete or duplicate retry sequence")
    if status == "flaky" and all(r.outcome == "passed" for r in rows):
        warnings.append(f"{path} was flaky but no non-pass is available")
    return rows


def extract(raw: bytes, source: Source) -> Extraction:
    d = obj(decode(raw, source.file), "Playwright report", "config suites errors")
    config = obj(d["config"], "config", "version shard")
    if config["version"] != "1.58.2":
        raise EvidenceError("Unsupported Playwright version")
    warnings = []
    if array(d["errors"], "errors"):
        warnings.append("Playwright reported run errors")
    if config["shard"] is not None:
        shard = obj(config["shard"], "shard", "current total")
        if (
            f"{number(shard['current'], 'current')}/{number(shard['total'], 'total')}"
            != source.shard
        ):
            warnings.append("Playwright shard differs from recorded partition")
    elif source.shard != "1/1":
        warnings.append("Native shard metadata missing")
    rows = []
    counts: Counter[str] = Counter()

    def visit(s: dict, groups: list[str], path: str, file: str) -> None:
        if len(groups) > 64:
            raise EvidenceError("Excessive Playwright group nesting")
        obj(s, "suite", "title specs")
        for i, spec in enumerate(array(s["specs"], "specs")):
            obj(spec, "spec", "title file tests")
            if token(spec["file"], "file") != file:
                raise EvidenceError("Playwright suite and spec paths disagree")
            ident = (file, group(groups), token(spec["title"], "title"))
            for j, t in enumerate(array(spec["tests"], "tests")):
                rows.extend(_test(t, f"{path}.specs[{i}].tests[{j}]", source, ident, warnings))
                counts[token(t["status"], "status")] += 1
        for k, child in enumerate(array(s.get("suites", []), "suites")):
            obj(child, "nested suite", "title")
            visit(child, [*groups, child["title"]], f"{path}.suites[{k}]", file)

    for n, root in enumerate(array(d["suites"], "suites")):
        obj(root, "file suite", "file")
        visit(root, [], f"suites[{n}]", token(root["file"], "file"))
    if "stats" in d:
        stats = obj(d["stats"], "Playwright stats", "expected unexpected skipped flaky")
        for outcome in ("expected", "unexpected", "skipped", "flaky"):
            if number(stats[outcome], outcome, 0) != counts[outcome]:
                warnings.append(f"Playwright {outcome} count differs from rows")
    return Extraction(tuple(rows), tuple(warnings))

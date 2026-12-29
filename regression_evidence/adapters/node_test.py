"""One Node test file with one-deep named suites, observed in reporter order."""

from __future__ import annotations

from collections import Counter

from ..data import array, decode, obj
from ..model import EvidenceError, number, token
from . import Extraction, Row, Source

COUNTS = "tests passed failed cancelled skipped todo topLevel suites"


def _validate(event: dict) -> None:
    obj(event, "Node event", "file kind name line column result level skip todo failure", "")
    for key in ("name", "file"):
        token(event[key], key)
    for key in ("line", "column"):
        number(event[key], key)
    if (event["kind"], number(event["level"], "level", 0)) not in (("test", 1), ("suite", 0)):
        raise EvidenceError("Expected Node test events inside top-level suites")
    if event["result"] not in ("test:pass", "test:fail"):
        raise EvidenceError("Unknown Node test event")
    if type(event["skip"]) is not bool or type(event["todo"]) is not bool:
        raise EvidenceError("Expected boolean skip and todo")
    if event["failure"] is not None:
        token(event["failure"], "failure")


def _status(e: dict) -> tuple[str, str, str]:
    if e["todo"]:
        return "incomplete", "todo", "To-do marker, execution and assertions unconfirmed"
    if e["skip"]:
        return "skipped", "skipped", "Skip flag on reporter event"
    if e["result"] == "test:fail":
        if e["failure"] == "testCodeFailure":
            return "failed", "failed", "Test failed"
        return "incomplete", "cancelled", "Cancelled or unsupported failure"
    if e["failure"] is not None:
        return "incomplete", "failed", "Contradictory failure details"
    return "passed", "passed", ""


def extract(raw: bytes, source: Source) -> Extraction:
    d = obj(decode(raw, source.file), "Node export", "format node events summary", "")
    if d["format"] != "node-events-1" or d["node"] != "25.2.1":
        raise EvidenceError("Unsupported Node event version")
    pending = []
    warnings = []
    rows = []
    counts: Counter[str] = Counter()
    paths = set()
    for i, e in enumerate(array(d["events"], "events")):
        _validate(e)
        paths.add(e["file"])
        if e["kind"] == "test":
            pending.append((i, e))
            continue
        # The parent suite follows its leaves. Never join a pending group across files.
        counts["suites"] += 1
        counts["topLevel"] += 1
        if e["result"] != "test:pass" or e["skip"] or e["todo"] or e["failure"] is not None:
            warnings.append(f"Suite {e['name']} was unsuccessful or incomplete")
        for index, leaf in pending:
            state, key, reason = _status(leaf)
            counts["tests"] += 1
            counts[key] += 1
            if e["file"] != leaf["file"]:
                raise EvidenceError("Node parent and child files disagree")
            rows.append(
                Row(
                    leaf["file"],
                    e["name"],
                    leaf["name"],
                    state,
                    f"events[{index}] at {leaf['line']}:{leaf['column']}",
                    reason=reason,
                )
            )
        pending.clear()
    if pending or len(paths) != 1:
        warnings.append("Unfinished suite or multiple Node source files")
    if d["summary"] is None:
        warnings.append("No Node completion summary")
    else:
        summary = obj(d["summary"], "summary", "success counts", "")
        observed = obj(summary["counts"], "counts", COUNTS, "")
        if summary["success"] is not True or counts["cancelled"]:
            warnings.append("Node run failed or was interrupted")
        for field in COUNTS.split():
            if number(observed[field], field, 0) != counts[field]:
                warnings.append(f"Node {field} count differs from events")
    return Extraction(tuple(rows), tuple(warnings))

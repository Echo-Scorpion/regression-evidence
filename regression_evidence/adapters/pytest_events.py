"""A session comprises pytest hook events in producer order, including collection."""

from __future__ import annotations

from collections import Counter, defaultdict

from ..data import array, decode, obj
from ..model import EvidenceError, number, token
from . import Extraction, Row, Source


def _outcome(phases: list[dict]) -> tuple[str, str]:
    names = [p["phase"] for p in phases]
    statuses = [p["status"] for p in phases]
    if "failed" in statuses:
        return "failed", f"{names[statuses.index('failed')]} failed"
    if names == ["setup", "teardown"] and statuses[0] == "skipped":
        return "skipped", "Setup skipped"
    if names != ["setup", "call", "teardown"]:
        return "incomplete", "No complete setup, call and teardown"
    if "skipped" in statuses:
        return "skipped", f"{names[statuses.index('skipped')]} skipped"
    if any(p["xfail"] for p in phases):
        return "incomplete", "Expected-failure marker or unexpected success"
    return "passed", "Setup, call and teardown passed"


def extract(raw: bytes, source: Source) -> Extraction:
    d = obj(decode(raw, source.file), "pytest export", "format sessions", "")
    if d["format"] != "pytest-events-1":
        raise EvidenceError("Unsupported pytest event version")
    rows = []
    warnings = []
    for attempt, s in enumerate(array(d["sessions"], "sessions", nonempty=True), 1):
        obj(s, "session", "pytest exit selected deselected errors events", "")
        if s["pytest"] != "9.0.2":
            raise EvidenceError("Unsupported pytest version")
        if number(s["exit"], "exit", 0) not in (0, 1) or array(s["errors"], "errors"):
            warnings.append(f"Session {attempt} was incomplete or collection failed")
        selected = Counter(token(t, "selected nodeid") for t in array(s["selected"], "selected"))
        excluded = Counter(
            token(t, "deselected nodeid") for t in array(s["deselected"], "deselected")
        )
        events: dict[str, list[dict]] = defaultdict(list)
        indices: dict[str, list[str]] = defaultdict(list)
        for i, event in enumerate(array(s["events"], "events")):
            obj(event, "phase event", "nodeid phase status xfail", "")
            key = token(event["nodeid"], "nodeid")
            if (
                event["phase"] not in ("setup", "call", "teardown")
                or event["status"] not in ("passed", "failed", "skipped")
                or type(event["xfail"]) is not bool
            ):
                raise EvidenceError("Unsupported pytest phase event")
            events[key].append(event)
            indices[key].append(str(i))
        failed = any(event["status"] == "failed" for event in s["events"])
        if s["exit"] in (0, 1) and (s["exit"] == 1) != failed:
            warnings.append(f"Session {attempt} exit status disagrees with the recorded phases")
        for nodeid in sorted(selected.keys() | excluded.keys() | events.keys()):
            module, sep, name = nodeid.partition("::")
            if not sep or not name:
                raise EvidenceError("Expected a pytest nodeid with a module path")
            locator = f"sessions[{attempt - 1}].events[{','.join(indices[nodeid])}]"
            phases = events[nodeid]
            if excluded[nodeid]:
                outcome, reason = "not-run", "Deselected by pytest"
                locator = f"sessions[{attempt - 1}].deselected"
            elif not selected[nodeid]:
                outcome, reason = "incomplete", "Uncollected test"
            else:
                outcome, reason = _outcome(phases)
            row = Row("pytest", module, nodeid, outcome, locator, attempt, reason)
            rows.append(row)
            if (
                selected[nodeid] + excluded[nodeid] > 1
                or excluded[nodeid]
                and phases
                or len(set(p["phase"] for p in phases)) != len(phases)
            ):
                # Preserve the duplicate so shared matching marks it ambiguous.
                rows.append(
                    Row(
                        "pytest",
                        module,
                        nodeid,
                        "incomplete",
                        locator,
                        attempt,
                        "Repeated or conflicting phase records",
                    )
                )
    return Extraction(tuple(rows), tuple(warnings))

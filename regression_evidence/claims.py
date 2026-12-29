"""Bind a producer's behavioral statement to a specific observed result.

Only the specialist knows how to evaluate an API, replay, recovery, or workload.
No adapter may turn the *success of a detection test* into a claim about its subject.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace

from .data import Files, array, digest, obj
from .model import Check, ClaimResult, EvidenceError, Finding, Review, number, token
from .plan import TARGET_FIELDS, Plan, sha256, target

DIMENSIONS = ("kind", "scenario", "subject")
FIELDS = " ".join(DIMENSIONS)
WITNESS_FIELDS = (
    TARGET_FIELDS
    + " "
    + FIELDS
    + " version case variant slot plan_sha256 report_sha256 attempt locator disposition checkpoints"
)


def claim(value: dict) -> dict:
    obj(value, "claim", FIELDS + " expect checkpoints", "")
    for key in (*DIMENSIONS, "expect"):
        token(value[key], key)
    expected = array(value["checkpoints"], "checkpoints", nonempty=True)
    if len({token(c, "checkpoint") for c in expected}) != len(expected):
        raise EvidenceError("Duplicate checkpoint in claim")
    return value


def _witness(w: dict) -> None:
    obj(w, "witness", WITNESS_FIELDS, "")
    if number(w["version"], "witness version") != 1:
        raise EvidenceError("Unsupported witness version")
    target(w)
    for key in (*DIMENSIONS, "case", "variant", "slot", "locator", "disposition"):
        token(w[key], key)
    for key in ("report_sha256", "plan_sha256"):
        sha256(w[key], key)
    number(w["attempt"], "attempt")
    for point in array(w["checkpoints"], "checkpoints"):
        obj(point, "checkpoint", "id status evidence", "")
        token(point["id"], "checkpoint id")
        if point["status"] not in ("passed", "failed", "not-run", "incomplete", "skipped"):
            raise EvidenceError("Unknown checkpoint status")
        obj(point["evidence"], "checkpoint evidence")


def _match(
    check: Check,
    spec: dict,
    plan: Plan,
    plan_hash: str,
    files: Files,
    entries: list[tuple[str, dict]],
) -> ClaimResult:
    required = tuple(spec["checkpoints"])
    result = ClaimResult(
        spec["kind"],
        spec["scenario"],
        spec["subject"],
        spec["expect"],
        "missing",
        sources=tuple(sorted(f for f, _ in entries)),
        outstanding=required,
    )
    if not entries:
        return result
    if len(entries) > 1:
        return replace(result, status="ambiguous")
    _, w = entries[0]
    result = replace(result, observed=w["disposition"])
    if check.status not in ("passed", "failed"):
        return replace(result, status="blocked")
    final = check.observations[-1]
    binding = {
        **{k: plan.raw[k] for k in TARGET_FIELDS.split()},
        **{k: spec[k] for k in DIMENSIONS},
        "report_sha256": digest(files.read(final.file)),
        "plan_sha256": plan_hash,
        "attempt": final.attempt,
        "locator": final.locator,
        "slot": final.slot,
    }
    if any(w[k] != v for k, v in binding.items()):
        return replace(result, status="unbound")
    points: dict[str, list[dict]] = defaultdict(list)
    for point in w["checkpoints"]:
        points[point["id"]].append(point)
    verified = tuple(
        k
        for k in required
        if len(points[k]) == 1 and points[k][0]["status"] == "passed" and points[k][0]["evidence"]
    )
    satisfied = set(verified)
    outstanding = tuple(k for k in required if k not in satisfied)
    failed = tuple(
        k
        for k in required
        if len(points[k]) == 1 and points[k][0]["status"] == "failed" and points[k][0]["evidence"]
    )
    status = "supported"
    if check.status == "failed":
        # Permit the later proof comparison only for a recorded failure after
        # exactly the preceding controls, with no duplicate or spurious observations.
        ids = [p["id"] for p in w["checkpoints"]]
        ordered_prefix = tuple(ids) == required[: len(ids)] and len(ids) == len(verified) + 1
        if not (failed and ordered_prefix and tuple(ids) == verified + failed):
            failed = ()
        status = "blocked"
    elif outstanding or set(points) != set(required):
        status = "incomplete"
    elif tuple(points) != required:
        status = "out-of-order"
    elif w["disposition"] != spec["expect"]:
        status = "different"
    return replace(result, verified=verified, outstanding=outstanding, status=status, failed=failed)


def bind(review: Review, plan: Plan, plan_hash: str, files: Files, items: list) -> Review:
    entries: dict[tuple[str, str], list[tuple[str, dict]]] = defaultdict(list)
    issues = list(review.findings)
    for item in array(items, "witnesses"):
        obj(item, "witness reference", "file sha256", "")
        file = item["file"]
        raw = files.read(file)
        if digest(raw) != sha256(item["sha256"], "witness sha256"):
            issues.append(Finding("witness-digest", f"{file} differs from its recorded SHA-256"))
            continue
        w = files.json(file)
        _witness(w)
        key = w["case"], w["variant"]
        if key not in plan.claims:
            issues.append(
                Finding("unexpected-witness", f"{file} has no corresponding required claim")
            )
            continue
        entries[key].append((file, w))
    checks = []
    for c in review.checks:
        key = c.required.key
        if key in plan.claims:
            result = _match(c, plan.claims[key], plan, plan_hash, files, entries[key])
            if result.status != "supported":
                issues.append(
                    Finding(
                        "claim-" + result.status,
                        f"{key[0]} / {key[1]} · {result.scenario} requires {result.expected}",
                    )
                )
            c = replace(c, claim=result)
        checks.append(c)
    return replace(review, checks=tuple(checks), findings=tuple(sorted(issues)))

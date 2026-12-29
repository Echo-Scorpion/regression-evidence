"""Compare independently reconciled reviews in caller-supplied chronological order."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict

from .model import EvidenceError, token
from .packet import Packet


def history(packets: Sequence[Packet]) -> dict:
    if len(packets) < 2:
        raise EvidenceError("History needs at least two packets in chronological order")
    reviews = [p.review for p in packets]
    by_key = [{c.required.key: c for c in r.checks} for r in reviews]
    tracks = []
    for case, variant in sorted(set().union(*(set(m) for m in by_key))):
        previous = None
        entries = []
        for i, checks in enumerate(by_key):
            c = checks.get((case, variant))
            if c is None:
                entries.append({"index": i, "status": "not-required", "history": []})
                continue
            current = c.required.identity
            entries.append(
                {
                    "index": i,
                    "identity": asdict(current),
                    "identity_changed": previous is not None and previous != current,
                    "history": list(c.history),
                    "status": c.status,
                    "claim": c.claim.status if c.claim else None,
                    "notes": list(c.notes),
                }
            )
            previous = current
        tracks.append(
            {
                "case": case,
                "variant": variant,
                "entries": entries,
                "retried": sum(e["status"] == "retried" for e in entries),
                "absent": sum(
                    e["status"] in ("missing", "not-required", "stale", "not-run") for e in entries
                ),
            }
        )
    return {
        "current": reviews[-1].status,
        "tracks": tracks,
        "runs": [
            {
                "index": i,
                "revision": p.review.revision,
                "build": p.review.build,
                "run": p.plan.get("run"),
                "generation": p.plan.get("generation"),
                "status": p.review.status,
                "findings": [asdict(f) for f in p.review.findings],
            }
            for i, p in enumerate(packets)
        ],
    }


def prove(
    before: Packet,
    fixed: Packet,
    relapse: Packet,
    *,
    case: str,
    variant: str,
    checkpoint: str,
    defect: str,
) -> dict:
    """Compare a controlled failure, correction and reintroduction under an identical test plan."""
    query = {"case": case, "variant": variant, "checkpoint": checkpoint, "defect": defect}
    for k, v in query.items():
        token(v, k)
    steps = (before, fixed, relapse)
    problems = []
    if any(p.version != 2 for p in steps):
        raise EvidenceError("Controlled proof requires three version 2 packets")
    if len({p.review.build for p in steps}) != 3 or len({p.review.revision for p in steps}) != 3:
        problems.append("Distinct observed builds and revisions are required")
    if len({(p.plan["run"], p.plan["generation"]) for p in steps}) != 3:
        problems.append("Separate workflow executions are required")

    def contract(p: Packet) -> dict:
        return {
            k: v for k, v in p.plan.items() if k not in ("revision", "build", "run", "generation")
        }

    if any(contract(p) != contract(fixed) for p in steps):
        problems.append("Test version, required matrix, claims or mappings changed")
    records = []
    for label, p in zip(("before", "fixed", "relapse"), steps):
        r = p.review
        c = next((row for row in r.checks if row.required.key == (case, variant)), None)
        if not p.context["artifact_verified"]:
            problems.append(f"{label} requires matching artifact bytes")
        if any(
            row.status != "passed" or row.claim and row.claim.status != "supported"
            for row in r.checks
            if row is not c
        ):
            problems.append(f"{label} includes an unrelated unresolved check")
        if c is None or c.claim is None:
            problems.append(f"{label} is missing the required behavioral claim")
            continue
        claim = c.claim
        if len(c.observations) != 1 or c.excluded or c.observations[0].attempt != 1:
            problems.append(f"{label} needs one unambiguous first attempt")
        if claim.expected == defect:
            problems.append(f"{label} expects the defect as success")
        if label == "fixed":
            if r.status != "complete" or checkpoint not in claim.verified:
                problems.append("Correction did not establish the required behavior")
        elif (
            c.status != "failed"
            or claim.status != "blocked"
            or claim.observed != defect
            or claim.failed != (checkpoint,)
            or [f.code for f in r.findings] != ["claim-blocked"]
        ):
            problems.append(f"{label} did not isolate the expected defect at {checkpoint}")
        records.append(
            {
                "step": label,
                "revision": r.revision,
                "build": r.build,
                "status": c.status,
                "observed": claim.observed,
                "sources": list(claim.sources),
                "reports": [o.file for o in c.observations],
                "plan_sha256": p.context["plan_sha256"],
            }
        )
    return {
        "status": "review" if problems else "demonstrated",
        **query,
        "test_sha256": fixed.plan["test_sha256"],
        "steps": records,
        "findings": problems,
    }

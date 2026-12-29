"""Reconcile required tests against observed executions, independent of extraction."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from heapq import nsmallest

from .model import Check, EvidenceError, Finding, Identity, Observation, Requirement, Review, token


@dataclass(frozen=True, slots=True)
class Policy:
    """Additional conservative restrictions. The base rules cannot be relaxed."""

    require_contiguous: bool = False
    review_repeats: bool = False

    def __post_init__(self) -> None:
        if type(self.require_contiguous) is not bool or type(self.review_repeats) is not bool:
            raise EvidenceError("Policy options must be booleans")


DEFAULT_POLICY = Policy()


def _order(o: Observation) -> tuple:
    return (
        o.attempt,
        o.revision,
        o.build,
        o.slot,
        o.file,
        o.locator,
        o.outcome,
        o.identity,
        o.reason,
    )


def _classify(
    req: Requirement, matched: list[Observation], target: str, build: str, policy: Policy
) -> Check:
    current: list[Observation] = []
    excluded: list[Observation] = []
    for obs in sorted(matched, key=_order):
        if obs.build and not build:
            raise EvidenceError(f"{req.case} has build-specific results. Supply a target build")
        if obs.slot and not req.slot:
            raise EvidenceError(f"{req.case} has job-specific results. Supply a required slot")
        here = obs.revision == target and obs.build == build and req.slot == obs.slot
        (current if here else excluded).append(obs)
    seen, old = tuple(current), tuple(excluded)
    if not seen:
        stale = any(not req.slot or req.slot == o.slot for o in old)
        return Check(req, "stale" if stale else "missing", excluded=old)
    attempts = {o.attempt for o in seen}
    if len(attempts) != len(seen):
        return Check(
            req, "ambiguous", (), seen, old, ("Multiple observations at the same attempt",)
        )
    if policy.require_contiguous and max(attempts) != len(attempts):
        return Check(req, "incomplete", (), seen, old, ("Attempt history has a gap",))
    history = tuple(o.outcome for o in seen)
    if any(a in ("incomplete", "not-run") for a in history):
        status = "not-run" if history == ("not-run",) else "incomplete"
    elif history[-1] != "passed":
        status = history[-1]
    elif any(a != "passed" for a in history):
        status = "retried"
    else:
        status = "passed"
    return Check(req, status, history, seen, old)


def evaluate(
    requirements: Iterable[Requirement],
    observations: Iterable[Observation],
    *,
    target: str,
    build: str = "",
    policy: Policy = DEFAULT_POLICY,
    findings: Iterable[Finding] = (),
) -> Review:
    """Classify one target. Never pool histories from different builds."""
    token(target, "target revision")
    if build != "":
        token(build, "target build")
    required = tuple(requirements)
    if not required:
        raise EvidenceError("At least one required check is needed")
    if not isinstance(policy, Policy) or not all(isinstance(r, Requirement) for r in required):
        raise EvidenceError("Expected requirements and a policy")
    if len({r.key for r in required}) != len(required):
        raise EvidenceError("Duplicate case and variant in requirements")
    by_identity: dict[Identity, list[Observation]] = defaultdict(list)
    same_name: dict[str, list[Observation]] = defaultdict(list)
    for obs in observations:
        if not isinstance(obs, Observation):
            raise EvidenceError("Expected observations")
        by_identity[obs.identity].append(obs)
        same_name[obs.identity.name].append(obs)
    issues = list(findings)
    if not all(isinstance(f, Finding) for f in issues):
        raise EvidenceError("Expected findings")
    clues: dict[str, tuple[str, ...]] = {}
    checks = []
    for req in required:
        candidates = by_identity.get(req.identity, [])
        if req.slot:
            for o in candidates:
                if o.slot != req.slot and o.revision == target and (not build or o.build == build):
                    issues.append(
                        Finding(
                            "wrong-slot",
                            f"{req.case} expected {req.slot}, found in {o.slot or 'unassigned'} at {o.file}",
                        )
                    )
        check = _classify(req, candidates, target, build, policy)
        if check.status == "missing" and not candidates:
            # Help find an unrelated pass without putting it in the match or history.
            name = req.identity.name
            if name not in clues:
                alternatives = nsmallest(3, same_name.get(name, []), key=_order)
                clues[name] = tuple(
                    f"Different identity · {o.identity.label()} · {o.file} {o.locator} · {o.outcome}"
                    for o in alternatives
                )
            check = replace(check, notes=clues[name])
        if check.status == "passed" and policy.review_repeats and len(check.history) > 1:
            issues.append(Finding("repeat", f"Repeated execution of {req.identity.label()}"))
        checks.append(check)
    return Review(target, tuple(checks), build, tuple(sorted(issues)))

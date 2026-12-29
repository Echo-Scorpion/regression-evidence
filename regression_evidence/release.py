"""Reconcile a version 2 packet. No scheduling, test execution or inferred inventory."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace

from .adapters import Extraction, Row, Source, registry
from .data import Files, array, digest, filename, obj
from .decision import Policy, evaluate
from .model import Check, EvidenceError, Finding, Identity, Observation, Review
from .plan import SLOT_FIELDS, TARGET_FIELDS, Plan, parse_plan, sha256, target, validate_slot

RUN_FIELDS = SLOT_FIELDS + " " + TARGET_FIELDS + " state history file sha256 plan_sha256"
STATES = ("finished", "interrupted", "cancelled", "cached", "listed", "filtered", "skipped")
HISTORY = ("single", "full", "final-only", "unknown")


def _validate(run: dict) -> None:
    obj(run, "run", RUN_FIELDS, "")
    validate_slot(run)
    target(run)
    filename(run["file"])
    sha256(run["sha256"], "sha256")
    sha256(run["plan_sha256"], "plan_sha256")
    if run["state"] not in STATES or run["history"] not in HISTORY:
        raise EvidenceError(f"{run['file']}: unsupported state or history")


def _row_result(row: Row, run: dict) -> tuple[str, str]:
    state = run["state"]
    if state in ("listed", "filtered", "skipped"):
        if row.outcome in ("passed", "failed"):
            return "incomplete", f"Job {state} conflicts with {row.outcome} result"
        return "not-run", f"Job {state}"
    if state != "finished":
        return "incomplete", f"Job {state}. Reported {row.outcome}"
    if (
        run["history"] in ("final-only", "unknown")
        or run["profile"] == "junit-1"
        and run["history"] != "single"
        or run["history"] == "single"
        and row.attempt != 1
    ):
        return "incomplete", f"Attempt history not established. Reported {row.outcome}"
    return row.outcome, row.reason


@dataclass
class Inventory:
    plan: Plan
    plan_digest: str
    issues: list[Finding] = field(default_factory=list)
    observations: list[Observation] = field(default_factory=list)
    received: Counter[str] = field(default_factory=Counter)
    current: Counter[str] = field(default_factory=Counter)
    reports: Counter[str] = field(default_factory=Counter)
    mappings: dict[Identity, set[str]] = field(default_factory=lambda: defaultdict(set))
    origins: dict[Identity, set[Identity]] = field(default_factory=lambda: defaultdict(set))
    unexecuted: dict[str, str] = field(default_factory=dict)

    def issue(self, code: str, message: str) -> None:
        self.issues.append(Finding(code, message))

    def accept(self, run: dict, raw: bytes) -> bool:
        """Validate envelope against plan. Preserve parseable stale rows for explanation."""
        name = run["file"]
        slot_id = run["slot"]
        key = digest(raw)
        self.reports[key] += 1
        if key != run["sha256"]:
            self.issue("digest-mismatch", f"{name} differs from its recorded SHA-256")
            return False
        expected = self.plan.slots.get(slot_id)
        if expected is None:
            self.issue("unexpected-slot", f"{name} declares unknown slot {slot_id}")
            return False
        self.received[slot_id] += 1
        mismatches = [f for f in SLOT_FIELDS.split() if expected[f] != run[f]]
        mismatches.extend(f for f in ("run", "generation") if self.plan.raw[f] != run[f])
        if run["plan_sha256"] != self.plan_digest:
            mismatches.append("plan_sha256")
        if mismatches:
            self.issue("context-mismatch", f"{name} · {slot_id} differs on {', '.join(mismatches)}")
            return False
        if any(run[f] != self.plan.raw[f] for f in ("revision", "build")):
            self.issue(
                "stale-target", f"{name} · {slot_id} observed {run['revision']} / {run['build']}"
            )
        else:
            self.current[slot_id] += 1
            if run["state"] in ("listed", "skipped", "filtered"):
                self.unexecuted[slot_id] = f"{name} · job {run['state']} according to manifest"
        if run["state"] != "finished":
            self.issue("nonexecution", f"{name} · {slot_id} job {run['state']}")
        if run["history"] in ("final-only", "unknown"):
            self.issue("incomplete-history", f"{name} · attempt history {run['history']}")
        return True

    def record(self, run: dict, extracted: Extraction) -> None:
        for warning in extracted.warnings:
            self.issue("producer", f"{run['file']} · {warning}")
        for row in extracted.rows:
            ident = Identity(run["runner"], run["variant"], row.suite, row.classname, row.name)
            original = ident
            alias = self.plan.aliases.get((run["slot"], ident))
            if alias:
                new, version = alias
                self.mappings[new].add(
                    f"Alias {version} · {ident.label()} in {run['file']} · {row.locator}"
                )
                ident = new
            self.origins[ident].add(original)
            result, reason = _row_result(row, run)
            if result == "passed" and extracted.warnings:
                result = "incomplete"
                reason = "Reported pass held because the producer evidence conflicts"
            self.observations.append(
                Observation(
                    ident,
                    run["revision"],
                    row.attempt,
                    result,
                    run["file"],
                    row.locator,
                    run["build"],
                    run["slot"],
                    reason,
                )
            )

    def _annotate(self, c: Check) -> Check:
        slot = c.required.slot
        notes = c.notes + tuple(sorted(self.mappings.get(c.required.identity, ())))
        if len(self.origins.get(c.required.identity, ())) > 1 and c.observations:
            return replace(
                c,
                status="ambiguous",
                history=(),
                notes=notes + ("Both the alias and canonical identity appeared",),
            )
        if c.status == "missing" and slot in self.unexecuted and self.received[slot] == 1:
            return replace(c, status="not-run", notes=notes + (self.unexecuted[slot],))
        return replace(c, notes=notes)

    def review(self) -> Review:
        partitions: dict[tuple[str, str], list[str]] = defaultdict(list)
        for slot, s in self.plan.slots.items():
            partitions[(s["runner"], s["variant"])].append(s["shard"])
            label = f"{slot} · {s['runner']} / {s['variant']} · shard {s['shard']}"
            if not self.current[slot]:
                self.issue("missing-slot", f"No current report for {label}")
            if self.received[slot] > 1:
                self.issue("duplicate-slot", f"{self.received[slot]} deliveries for {label}")
        for (runner, variant), shards in partitions.items():
            totals = {int(shard.split("/")[1]) for shard in shards}
            # The plan has already checked each index and rejected duplicate partitions.
            if totals != {len(shards)}:
                self.issue(
                    "shard-inventory",
                    f"{runner} / {variant} has an incomplete or inconsistent plan · {', '.join(sorted(shards))}",
                )
        for ident, originals in self.origins.items():
            if len(originals) > 1:
                self.issue(
                    "alias-collision",
                    f"Both original and mapped names observed for {ident.label()}",
                )
        for h, n in self.reports.items():
            if n > 1:
                self.issue("duplicate-report", f"{n} copies of report {h}")
        r = evaluate(
            self.plan.checks,
            self.observations,
            target=self.plan.raw["revision"],
            build=self.plan.raw["build"],
            policy=Policy(require_contiguous=True),
            findings=self.issues,
        )
        return replace(r, checks=tuple(self._annotate(c) for c in r.checks))


def reconcile(files: Files, m: dict, *, adapters=None) -> tuple[Review, dict, dict]:
    obj(m, "manifest", "version plan plan_sha256 runs", "artifact witnesses")
    profiles = registry(adapters)
    plan = parse_plan(files.json(m["plan"]), profiles)
    plan_hash = digest(files.read(m["plan"]))
    inventory = Inventory(plan, plan_hash)
    if sha256(m["plan_sha256"], "plan_sha256") != plan_hash:
        inventory.issue("plan-mismatch", "Plan bytes differ from the recorded plan SHA-256")
    artifact_ok = False
    if "artifact" in m:
        artifact_ok = digest(files.read(m["artifact"])) == plan.raw["build"]
        if not artifact_ok:
            inventory.issue("artifact-mismatch", f"{m['artifact']} does not match the target build")
    runs = array(m["runs"], "runs")
    for run in runs:
        _validate(run)
        raw = files.read(run["file"])
        if not inventory.accept(run, raw):
            continue
        src = Source(**{f: run[f] for f in Source.__slots__})
        try:
            extracted = profiles[run["profile"]].extract(raw, src)
        except EvidenceError as e:
            raise EvidenceError(f"{src.file}: {e}") from e
        if not isinstance(extracted, Extraction):
            raise EvidenceError(f"{src.file}: adapter returned no extraction")
        inventory.record(run, extracted)
    review = inventory.review()
    if plan.claims or "witnesses" in m:
        from .claims import bind

        review = bind(review, plan, plan_hash, files, m.get("witnesses", []))
    context = {
        "plan_sha256": plan_hash,
        "artifact_verified": artifact_ok,
        "profiles": sorted({s["profile"] for s in plan.slots.values()}),
        "runs": sorted(runs, key=lambda r: tuple(r[k] for k in RUN_FIELDS.split())),
    }
    return review, plan.raw, context

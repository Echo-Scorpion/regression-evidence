"""Validate the independently supplied release plan before joining any evidence."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .adapters import Profile
from .data import array, obj
from .model import EvidenceError, Identity, Requirement, number, token

SLOT_FIELDS = "slot runner variant shard environment profile"
TARGET_FIELDS = "revision build run generation"
TEST_FIELDS = "suite classname name"


def sha256(value: str, label: str) -> str:
    if not re.fullmatch("[0-9a-f]{64}", token(value, label)):
        raise EvidenceError(f"{label} must be a lowercase SHA-256 digest")
    return value


def target(d: dict) -> None:
    token(d["revision"], "revision")
    sha256(d["build"], "build")
    token(d["run"], "run")
    number(d["generation"], "generation")


def validate_slot(s: dict) -> None:
    for key in SLOT_FIELDS.split():
        token(s[key], key)
    m = re.fullmatch(r"([1-9][0-9]{0,5})/([1-9][0-9]{0,5})", s["shard"])
    if not m or int(m[1]) > int(m[2]):
        raise EvidenceError("shard must be a one-based index/total")


def identity(slot: dict, entry: dict) -> Identity:
    return Identity(
        slot["runner"], slot["variant"], entry["suite"], entry["classname"], entry["name"]
    )


@dataclass(frozen=True, slots=True)
class Plan:
    raw: dict
    slots: dict[str, dict]
    checks: tuple[Requirement, ...]
    aliases: dict[tuple[str, Identity], tuple[Identity, str]]
    claims: dict[tuple[str, str], dict]


def _slots(values: list, profiles: dict[str, Profile]) -> dict:
    result = {}
    seen = set()
    for s in array(values, "slots", nonempty=True):
        obj(s, "slot", SLOT_FIELDS, "")
        validate_slot(s)
        key = (s["runner"], s["variant"], s["shard"])
        if s["slot"] in result or key in seen:
            raise EvidenceError("Duplicate slot or partition")
        profile = profiles.get(s["profile"])
        if profile is None or profile.runner not in ("*", s["runner"]):
            raise EvidenceError(f"Unsupported profile or runner {s['profile']} / {s['runner']}")
        result[s["slot"]] = s
        seen.add(key)
    return result


def _aliases(values: list, slots: dict, checks: list[Requirement]) -> dict:
    required = {c.identity: c.slot for c in checks}
    aliases = {}
    sources = set()
    targets = set()
    for mapping in array(values, "aliases"):
        obj(mapping, "alias", "slot version from to", "")
        slot = token(mapping["slot"], "alias slot")
        if slot not in slots:
            raise EvidenceError("Unknown alias slot")
        old, new = (
            identity(slots[slot], obj(mapping[key], "alias identity", TEST_FIELDS, ""))
            for key in ("from", "to")
        )
        if old in sources or new in targets or old in required or required.get(new) != slot:
            raise EvidenceError("Conflicting alias or target outside the required slot")
        aliases[(slot, old)] = (new, token(mapping["version"], "alias version"))
        sources.add(old)
        targets.add(new)
    return aliases


def parse_plan(raw: dict, profiles: dict[str, Profile]) -> Plan:
    obj(raw, "plan", TARGET_FIELDS + " test_sha256 slots required", "aliases")
    target(raw)
    sha256(raw["test_sha256"], "test_sha256")
    slots = _slots(raw["slots"], profiles)
    checks = []
    claims = {}
    for r in array(raw["required"], "required", nonempty=True):
        obj(r, "requirement", "case slot " + TEST_FIELDS, "claim")
        slot = token(r["slot"], "slot")
        if slot not in slots:
            raise EvidenceError(f"Unknown required slot {slot}")
        req = Requirement(r["case"], identity(slots[slot], r), slot)
        checks.append(req)
        if "claim" in r:
            from .claims import claim

            claims[req.key] = claim(r["claim"])
    if len({r.key for r in checks}) != len(checks) or len({r.identity for r in checks}) != len(
        checks
    ):
        raise EvidenceError("Duplicate case/variant or full identity in plan")
    if {r.slot for r in checks} != set(slots):
        raise EvidenceError("Every planned slot must have a required check")
    return Plan(raw, slots, tuple(checks), _aliases(raw.get("aliases", []), slots, checks), claims)

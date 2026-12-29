"""Independent acceptance predicates and single-fault changes to known-good packets."""

from __future__ import annotations

import json
import unittest
from copy import deepcopy
from dataclasses import replace
from itertools import product
from pathlib import Path

from regression_evidence import (
    EvidenceError,
    Identity,
    Observation,
    Policy,
    Requirement,
    evaluate,
    inspect_packet,
)
from regression_evidence.adapters import Extraction, Profile, Row
from regression_evidence.comparison import history
from regression_evidence.data import Files, canonical, digest
from regression_evidence.packet import read
from tests.packets import Inputs, slot

ROOT = Path(__file__).resolve().parents[1]
ID = Identity("fixture", "phone", "view", "stock", "fresh")
REQ = Requirement("VIEW-1", ID)


class Invariants(unittest.TestCase):
    def test_all_short_attempt_histories_in_both_orders(self):
        total = adverse = 0
        # A separate predicate answers only whether every attempt is a clean pass.
        # No shared ordering or status helper is used to derive the answer.
        for n in range(1, 6):
            for labels in product(("passed", "skipped", "failed"), repeat=n):
                target = tuple(Observation(ID, "now", i, v) for i, v in enumerate(labels, 1))
                irrelevant = (
                    Observation(ID, "then", 1, "passed"),
                    Observation(replace(ID, runner="other"), "now", 1, "passed"),
                )
                expected = (
                    "complete" if len(set(labels)) == 1 and labels[0] == "passed" else "review"
                )
                total += 1
                adverse += expected == "review"
                for rows in (target + irrelevant, tuple(reversed(irrelevant + target))):
                    r = evaluate([REQ], rows, target="now")
                    self.assertEqual(r.status, expected)
                    self.assertEqual(r.checks[0].history, labels)
                r = evaluate([REQ], target + (target[0],), target="now")
                self.assertEqual(
                    (r.status, r.checks[0].status, r.checks[0].history), ("review", "ambiguous", ())
                )
        self.assertEqual((total, adverse), (363, 358))

    def test_any_single_wrong_witness_binding_invalidates_the_corrected_build(self):
        p = inspect_packet(ROOT / "demo" / "fixed")
        self.assertEqual(p.review.status, "complete")
        m = json.loads(p.files.contents["manifest.json"])
        changes = {
            "slot": "another",
            "case": "unknown",
            "variant": "wrong",
            "attempt": 2,
            "revision": "r8",
            "build": digest(b"bad"),
            "plan_sha256": digest(b"old"),
            "report_sha256": digest(b"unrelated"),
            "run": "other",
            "generation": 22,
            "locator": "missing",
            "subject": "unrelated",
            "scenario": "stale",
            "disposition": "other",
            "kind": "other",
        }
        mutations = 0
        for i, spec in enumerate(m["witnesses"]):
            original = json.loads(p.files.contents[spec["file"]])
            for key, value in changes.items():
                with self.subTest(file=spec["file"], field=key):
                    self.assertNotEqual(value, original[key])
                    witness = canonical({**original, key: value})
                    variant = deepcopy(m)
                    # Rehash so that the reader must check the binding itself.
                    variant["witnesses"][i]["sha256"] = digest(witness)
                    data = {
                        **p.files.contents,
                        spec["file"]: witness,
                        "manifest.json": canonical(variant),
                    }
                    result = read(Files.memory(data))
                    self.assertEqual(result.review.status, "review")
                    self.assertNotIn("witness-digest", {f.code for f in result.review.findings})
                    self.assertTrue(all(c.status == "passed" for c in result.review.checks))
                    mutations += 1
        self.assertEqual(mutations, 90)

    def test_removing_a_requirement_from_later_scope_never_invents_a_pass(self):
        earlier = Inputs()
        earlier.add()
        later = Inputs()
        later.plan["required"][0]["case"] = "OTHER"
        later.add()
        result = history([earlier.read(), later.read()])
        self.assertEqual(result["current"], "complete")
        self.assertEqual(
            {t["case"]: t["entries"][1]["status"] for t in result["tracks"]},
            {"SCREEN-2": "not-required", "OTHER": "passed"},
        )

    def test_invalid_in_memory_inputs_fail_with_profile_errors(self):
        cases = [
            lambda: Policy(require_contiguous=1),
            lambda: Observation(ID, "r1", 1, "unknown"),
            lambda: Observation("other", "r1", 1, "passed"),
            lambda: Requirement("C", None),
            lambda: evaluate([], [], target="r"),
            lambda: evaluate([None], [], target="r"),
            lambda: evaluate([REQ], [None], target="r"),
            lambda: evaluate([REQ], [], target="r", findings=["warning"]),
            lambda: evaluate([REQ, REQ], [], target="r"),
            lambda: Profile("other", None),
            lambda: Extraction(("text",)),
            lambda: Extraction((), ["warning"]),
            lambda: Row("s", "c", "n", "unknown", "line"),
        ]
        for i, make in enumerate(cases):
            with self.subTest(index=i), self.assertRaises(EvidenceError):
                make()

    def test_invalid_plan_dimensions_and_missing_check_cannot_clear(self):
        for field, value in (
            ("shard", "0/2"),
            ("shard", "2/1"),
            ("runner", ""),
            ("profile", "not-installed"),
            ("environment", 0),
        ):
            p = Inputs()
            p.plan["slots"][0][field] = value
            p.add()
            with self.subTest(field=field), self.assertRaises(EvidenceError):
                p.read()
        p = Inputs(slot("first"), slot("second"))
        p.plan["required"].pop()
        with self.assertRaises(EvidenceError):
            p.read()
        p = Inputs()
        p.plan["required"][0]["slot"] = "unplanned"
        with self.assertRaises(EvidenceError):
            p.read()

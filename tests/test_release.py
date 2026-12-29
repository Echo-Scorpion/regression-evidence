import unittest

from regression_evidence import EvidenceError
from tests.packets import Inputs, encode, sha, slot, xml


class ReleaseTests(unittest.TestCase):
    def test_release_reads_observed_and_planned_identity(self):
        p = Inputs()
        p.add()
        packet = p.read()
        self.assertEqual(packet.version, 2)
        self.assertEqual(packet.review.status, "complete")
        self.assertEqual(packet.review.checks[0].observations[0].slot, "phone")
        self.assertEqual(packet.details()["plan"]["test_sha256"], p.plan["test_sha256"])
        self.assertEqual(packet.details()["context"]["artifact_verified"], True)
        self.assertIn("junit-1", packet.details()["context"]["profiles"])

    def test_wrong_or_absent_slot_cannot_satisfy_check(self):
        for field, value in {
            "slot": "alien",
            "variant": "wide",
            "runner": "other",
            "profile": "other-1",
            "shard": "2/2",
            "environment": "old",
            "generation": 2,
            "run": "other",
            "plan_sha256": sha(b"stale"),
        }.items():
            with self.subTest(field=field):
                p = Inputs()
                p.add(**{field: value})
                r = p.review()
                self.assertEqual(r.status, "review")
                self.assertEqual(r.checks[0].status, "missing")
                self.assertIn("missing-slot", {i.code for i in r.findings})

    def test_misdelivered_bytes_dont_count(self):
        for swap in ("digest", "artifact", "plan"):
            p = Inputs()
            row = p.add()
            if swap == "digest":
                row["sha256"] = sha(b"other")
            if swap == "artifact":
                p.artifact = b"previous binary"
            if swap == "plan":
                p.extra["plan_sha256"] = sha(b"previous plan")
            r = p.review()
            self.assertEqual(r.status, "review")
            self.assertIn(swap + "-mismatch", {f.code for f in r.findings})

    def test_difficult_release_keeps_three_distinct_diagnostics(self):
        p = Inputs(slot("wide", "browser", shard="1/2"), slot("phone", "browser", shard="2/2"))
        p.add()
        p.add()
        p.add(index=1, build=sha(b"old binary"))
        r = p.review()
        self.assertEqual([c.status for c in r.checks], ["ambiguous", "stale"])
        self.assertEqual([c.history for c in r.checks], [(), ()])
        codes = {f.code for f in r.findings}
        self.assertTrue(
            {"duplicate-slot", "stale-target", "missing-slot", "duplicate-report"} <= codes, codes
        )
        self.assertTrue(any("phone" in i.detail for i in r.findings if i.code == "missing-slot"))
        p.runs.reverse()
        self.assertEqual(r, p.review())

    def test_cannot_hide_duplicates_or_invalid_shapes(self):
        p = Inputs()
        p.add()
        for field, value in (
            ("generation", False),
            ("state", "ok"),
            ("sha256", "ABC"),
            ("history", False),
        ):
            bad = p.copy()
            bad.runs[0][field] = value
            with self.subTest(field=field), self.assertRaises(EvidenceError):
                bad.read()
        for key in ("required", "slots"):
            bad = p.copy()
            bad.plan[key].append(bad.plan[key][0])
            with self.assertRaises(EvidenceError):
                bad.read()

    def test_partial_and_cached_reports_are_not_execution_proof(self):
        for state in ("interrupted", "cancelled", "cached", "listed", "filtered", "skipped"):
            p = Inputs()
            p.add(state=state)
            r = p.review()
            self.assertEqual(r.status, "review")
            self.assertNotEqual(r.checks[0].status, "passed")
            self.assertIn("nonexecution", {f.code for f in r.findings})
        p = Inputs()
        p.add(history="final-only")
        self.assertEqual(p.review().checks[0].status, "incomplete")

    def test_nonidentical_uploads_with_same_slot_also_block(self):
        p = Inputs()
        p.add()
        p.add(xml(name="other"))
        self.assertIn("duplicate-slot", {f.code for f in p.review().findings})

    def test_shard_delivering_another_shards_required_row_cannot_clear(self):
        left, right = slot(), slot()
        left.update(slot="first", shard="1/2")
        right.update(slot="second", shard="2/2")
        p = Inputs(left, right)
        p.plan["required"][1].update(case="SCREEN-3", name="open")
        p.add(xml(name="open"))
        p.add(xml(name="trace"), index=1)
        self.assertEqual(p.review().status, "review")
        self.assertIn("wrong-slot", {f.code for f in p.review().findings})

    def test_one_missing_file_is_input_error_absent_run_is_review(self):
        p = Inputs()
        self.assertEqual(p.review().checks[0].status, "missing")
        p.add()
        p.files.clear()
        with self.assertRaisesRegex(EvidenceError, "missing"):
            p.read()

    def test_alias_is_scoped_reviewable_and_must_not_collide(self):
        p = Inputs()
        p.plan["aliases"] = [
            {
                "version": "rename-2",
                "slot": "phone",
                "from": {"suite": "canvas", "classname": "Sheet", "name": "trace"},
                "to": {"suite": "drawing", "classname": "Sheet", "name": "trace"},
            }
        ]
        p.add(xml(suite="canvas"))
        result = p.review()
        self.assertEqual(result.status, "complete")
        self.assertIn("rename-2", str(result.checks[0].notes))
        self.assertIn("canvas", str(result.checks[0].notes))
        p.plan["aliases"] *= 2
        with self.assertRaisesRegex(EvidenceError, "alias"):
            p.read()
        p.plan.pop("aliases")
        p.runs[0]["plan_sha256"] = sha(encode(p.plan))
        self.assertEqual(p.review().checks[0].status, "missing")

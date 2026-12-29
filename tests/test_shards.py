"""Replay the two real Playwright partitions without selecting or executing tests."""

import json
import unittest
from pathlib import Path

from regression_evidence import inspect_packet
from regression_evidence.bundle import replay, seal
from regression_evidence.data import Files, digest
from regression_evidence.packet import read

ROOT = Path(__file__).resolve().parents[1]


class ShardedCI(unittest.TestCase):
    def setUp(self):
        self.original = inspect_packet(ROOT / "demo" / "shards")
        self.items = dict(self.original.files.contents)
        self.manifest = json.loads(self.items["manifest.json"])

    def packet(self):
        self.items["manifest.json"] = json.dumps(self.manifest).encode()
        return read(Files.memory(self.items))

    def test_real_shards_can_arrive_in_reverse(self):
        for name, index in (("part-1.json", 1), ("part-2.json", 2)):
            d = json.loads(self.items[name])
            self.assertEqual(d["config"]["shard"], {"current": index, "total": 2})
            self.assertEqual(d["stats"]["expected"], 1)
        self.assertEqual(self.original.review.status, "complete")
        self.manifest["runs"].reverse()
        reordered = self.packet()
        self.assertEqual(reordered.review, self.original.review)
        self.assertEqual(replay(seal(reordered)).review, self.original.review)

    def test_two_green_results_still_cannot_clear_when_the_first_is_absent(self):
        self.manifest["runs"][0] = self.manifest["runs"][1].copy()
        p = self.packet()
        self.assertEqual(p.review.status, "review")
        self.assertEqual([c.status for c in p.review.checks], ["missing", "ambiguous"])
        self.assertIn("unrelated", str(p.review.checks[0].notes))
        self.assertTrue(
            {"duplicate-slot", "duplicate-report", "missing-slot"}
            <= {f.code for f in p.review.findings}
        )
        restored = replay(seal(p))
        self.assertEqual(p.review, restored.review)
        self.assertNotIn("part-1.json", restored.files.contents)
        self.assertTrue(any("1/2" in f.detail for f in restored.review.findings))

    def test_counterfeit_assignment_even_when_the_report_digest_is_current(self):
        data = json.loads(self.items["part-1.json"])
        data["config"]["shard"]["current"] = 2
        raw = json.dumps(data).encode()
        self.items["part-1.json"] = raw
        self.manifest["runs"][0]["sha256"] = digest(raw)
        p = self.packet()
        self.assertEqual(p.review.status, "review")
        self.assertEqual(p.review.checks[0].status, "incomplete")
        self.assertEqual(p.review.checks[1].status, "passed")
        self.assertTrue(any("shard differs" in f.detail for f in p.review.findings))

    def test_recovery_is_a_fresh_packet_no_change_to_frozen_review(self):
        original = self.manifest["runs"].pop()
        partial = seal(self.packet())
        self.manifest["runs"].append(original)
        self.assertEqual(self.packet().review.status, "complete")
        self.assertEqual(replay(partial).review.status, "review")

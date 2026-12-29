import json
import unittest
from pathlib import Path

from regression_evidence import EvidenceError, inspect_packet
from regression_evidence.bundle import replay, seal
from tests.test_native import native

ROOT = Path(__file__).resolve().parents[1] / "demo" / "node"
PROFILE = "node-25.2.1-events-1"


def check(data, name):
    return native(PROFILE, ("stock.test.mjs", "shipment", name), data)


class NodeProfile(unittest.TestCase):
    def test_local_node_runner_acceptance_and_negative_controls(self):
        for mode, status, decision in (
            ("clean", "passed", "complete"),
            ("filter", "missing", "review"),
            ("fault", "failed", "review"),
        ):
            with self.subTest(mode=mode):
                p = inspect_packet(ROOT / mode)
                self.assertEqual(p.review.status, decision)
                self.assertEqual(p.review.checks[0].status, status)
                self.assertEqual(p.review, replay(seal(p)).review)

    def test_positive_events_with_skip_or_todo_do_not_pass(self):
        data = json.loads((ROOT / "clean" / "events.json").read_bytes())
        for name, want in (
            ("disabled", "skipped"),
            ("pending", "incomplete"),
            ("trace [wide]", "passed"),
        ):
            self.assertEqual(check(data, name).checks[0].status, want)
        for key in ("skip", "todo"):
            event = next(e for e in data["events"] if e[key])
            self.assertEqual(event["result"], "test:pass")

    def test_todo_marker_is_insufficient_to_prove_nonexecution(self):
        data = json.loads((ROOT / "clean" / "events.json").read_bytes())
        event = next(e for e in data["events"] if e["todo"])
        event.update(result="test:fail", failure="testCodeFailure")
        c = check(data, "pending").checks[0]
        self.assertEqual(c.execution, "incomplete evidence")
        self.assertNotEqual(c.status, "passed")

    def test_unfinished_report_or_undocumented_version(self):
        data = json.loads((ROOT / "clean" / "events.json").read_bytes())
        name = "trace [phone]"
        self.assertEqual(check({**data, "summary": None}, name).status, "review")
        self.assertEqual(check({**data, "events": data["events"][:-1]}, name).status, "review")
        with self.assertRaises(EvidenceError):
            check({**data, "node": "26"}, name)
        with self.assertRaises(EvidenceError):
            check({**data, "events": [{**data["events"][0], "level": True}]}, name)

    def test_duplicate_suite_names_and_rows_are_ambiguous(self):
        data = json.loads((ROOT / "clean" / "events.json").read_bytes())
        data["events"][-1]["name"] = "shipment"
        result = check(data, "trace [phone]")
        self.assertEqual(result.checks[0].status, "ambiguous")

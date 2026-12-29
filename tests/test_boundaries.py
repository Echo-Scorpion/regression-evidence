"""Negative controls for gaps discovered when reviewing actual producer and CLI boundaries."""

import json
import unittest
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from regression_evidence import EvidenceError, inspect_packet
from regression_evidence.adapters import Extraction, Profile, Row
from regression_evidence.data import Files
from regression_evidence.packet import read
from regression_evidence.report import html_report, text_report
from tests.packets import Inputs, slot, xml
from tests.test_native import PW, PW_TEST, native, pw

ROOT = Path(__file__).resolve().parents[1]


def extension(rows):
    return {"lab-1": Profile("browser", lambda data, source: Extraction(tuple(rows)))}


class Boundaries(unittest.TestCase):
    def test_incomplete_partition_declaration_appears_green_in_isolation(self):
        p = Inputs(slot(shard="1/2"))
        p.add()
        result = p.review()
        self.assertEqual(result.status, "review")
        self.assertIn("shard-inventory", {f.code for f in result.findings})

    def test_matching_all_partitions(self):
        left, right = slot(shard="1/2"), slot(shard="2/2")
        left["slot"] = "left"
        right["slot"] = "right"
        p = Inputs(left, right)
        p.plan["required"][1].update(case="SCREEN-3", name="detail")
        p.add()
        p.add(xml(name="detail"), index=1)
        self.assertEqual(p.review().status, "complete")
        p.plan["slots"][1]["shard"] = "2/3"
        p.runs = []
        p.add()
        p.add(xml(name="detail"), index=1)
        self.assertIn("shard-inventory", {f.code for f in p.review().findings})

    def test_coexisting_source_and_canonical_name_are_not_one_clean_history(self):
        p = Inputs(slot(profile="lab-1"))
        p.plan["aliases"] = [
            {
                "version": "v9",
                "slot": "phone",
                "from": {"suite": "canvas", "classname": "Sheet", "name": "trace"},
                "to": {"suite": "drawing", "classname": "Sheet", "name": "trace"},
            }
        ]
        p.add(data=b"trusted caller", history="full")
        old = Row("canvas", "Sheet", "trace", "passed", "one")
        current = Row("drawing", "Sheet", "trace", "passed", "two", attempt=2)
        a = p.read(adapters=extension([old, current]))
        self.assertEqual(a.review.status, "review")
        self.assertIn("alias-collision", {f.code for f in a.review.findings})
        self.assertEqual(a.review.checks[0].status, "ambiguous")
        self.assertEqual(a.review.checks[0].history, ())
        same = replace(current, suite="canvas")
        self.assertEqual(p.read(adapters=extension([old, same])).review.status, "complete")

    def test_only_explicit_nonexecution_allows_a_claim_that_nothing_ran(self):
        empty = b'<testsuite name="drawing" />'
        for state in (
            "listed",
            "filtered",
            "skipped",
            "finished",
            "interrupted",
            "cancelled",
            "cached",
        ):
            p = Inputs()
            p.add(empty, state=state)
            c = p.review().checks[0]
            expected = "not-run" if state in ("listed", "filtered", "skipped") else "missing"
            with self.subTest(state=state):
                self.assertEqual(c.status, expected)
                self.assertFalse(c.observations)
                self.assertFalse(c.history)
        p = Inputs()
        p.add(state="skipped")
        self.assertEqual(p.review().checks[0].status, "incomplete")

    def test_no_execution_evidence_for_a_missing_row_but_human_can_find_the_decoy(self):
        p = Inputs()
        p.add(xml(suite="unrelated"))
        r = p.read()
        self.assertEqual(r.review.checks[0].status, "missing")
        for renderer in (text_report, html_report):
            self.assertIn("unrelated", renderer(r))
            self.assertIn("result-1.data", renderer(r))

    def test_unavailable_job_is_not_equivalent_to_a_late_valid_upload(self):
        p = Inputs()
        earlier = p.review()
        p.add()
        verified = p.review()
        p.add()
        duplicate = p.review()
        self.assertEqual(
            [r.status for r in (earlier, verified, duplicate)], ["review", "complete", "review"]
        )
        self.assertEqual(earlier.checks[0].status, "missing")

    def test_playwright_raw_contradictions_must_not_be_clean(self):
        for edit in ("errors", "flaky", "interrupted", "count"):
            data = pw("passed")
            t = data["suites"][0]["suites"][0]["specs"][0]["tests"][0]
            if edit == "errors":
                t["results"][0]["errors"] = [{"message": "unexpected error"}]
            elif edit == "flaky":
                t["status"] = "flaky"
            elif edit == "interrupted":
                t["results"][0]["status"] = "interrupted"
            else:
                data["stats"] = {"expected": 0, "skipped": 0, "unexpected": 0, "flaky": 0}
            with self.subTest(edit=edit):
                self.assertEqual(native(PW, PW_TEST, data).status, "review")

    def test_junit_unsupported_shapes_not_silently_treated_as_pass(self):
        for raw in (
            xml().replace(b"<testcase", b"interrupted<testcase"),
            xml().replace(b"</testsuite>", b"unknown</testsuite>"),
            xml().replace(b"<testsuite ", b'<testsuite status="cancelled" '),
            b"<testsuites>bad" + xml() + b"</testsuites>",
        ):
            p = Inputs()
            p.add(raw)
            with self.subTest(raw=raw), self.assertRaises(EvidenceError):
                p.read()

    def test_unsupported_profile_overrides_and_alias_chains(self):
        p = Inputs()
        p.add()
        with self.assertRaises(EvidenceError):
            p.read(adapters={"junit-1": Profile("browser", lambda *_: Extraction(()))})
        p.plan["aliases"] = [
            {
                "version": "v9",
                "slot": "phone",
                "from": {"suite": "drawing", "classname": "Sheet", "name": "trace"},
                "to": {"suite": "drawing", "classname": "Sheet", "name": "trace"},
            }
        ]
        with self.assertRaises(EvidenceError):
            p.read()

    def test_terminal_and_html_do_not_execute_log_markup(self):
        p = Inputs()
        evil = "<script>alert(1)</script>"
        p.plan["required"][0]["case"] = evil
        p.add(xml("<failure>private diagnostic</failure>"))
        report = html_report(p.read())
        self.assertNotIn("<script", report)
        self.assertIn("&lt;script&gt;", report)
        self.assertNotIn("private diagnostic", report)
        self.assertNotIn("private diagnostic", text_report(p.read()))

    def test_v1_reordering_keeps_exact_decision_and_original_bytes(self):
        root = ROOT / "examples" / "05-retry-pass"
        p = inspect_packet(root)
        contents = deepcopy(p.files.contents)
        m = json.loads(contents["manifest.json"])
        m["runs"].reverse()
        contents["manifest.json"] = json.dumps(m).encode()
        rev = read(Files.memory(contents))
        self.assertEqual(p.review, rev.review)
        self.assertNotEqual(p.details()["digests"], rev.details()["digests"])

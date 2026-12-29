"""Trace the source of each brief decision using only the public examples."""

import json
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from regression_evidence import Identity, Observation, Requirement, evaluate, inspect_packet
from regression_evidence.report import brief_report, decision_source
from tests.packets import Inputs

ROOT = Path(__file__).resolve().parents[1]


class QuickReview(unittest.TestCase):
    def test_hold_explains_the_revision_and_count_even_in_one_file(self):
        stale = brief_report(inspect_packet(ROOT / "examples" / "04-other-revision"))
        self.assertIn("REVIEW · v9", stale)
        self.assertIn("stale · run-1.xml · observed v8", stale)
        duplicate = brief_report(inspect_packet(ROOT / "examples" / "08-ambiguous"))
        self.assertIn("ambiguous · run-1.xml · 2 records at attempt 1", duplicate)
        disturbed = inspect_packet(ROOT / "demo" / "disrupted")
        brief = brief_report(disturbed)
        self.assertIn("2 records at attempt 1", brief)
        previous = disturbed.review.checks[1].excluded[0]
        self.assertIn(f"observed r9 / different build {previous.build[:12]}", brief)

    def test_do_not_count_other_attempts_as_duplicates(self):
        from dataclasses import replace

        packet = inspect_packet(ROOT / "examples" / "08-ambiguous")
        row = packet.review.checks[0]
        third = replace(row.observations[0], attempt=2, file="later.xml")
        changed = replace(row, observations=row.observations + (third,))
        report = brief_report(replace(packet, review=replace(packet.review, checks=(changed,))))
        self.assertIn("2 records at attempt 1", report)
        self.assertNotIn("3 records", report)
        self.assertNotIn("records at attempt 2", report)

    def test_a_wrong_job_is_not_the_decisive_file_for_a_stale_build(self):
        from dataclasses import replace

        packet = inspect_packet(ROOT / "demo" / "disrupted")
        check = packet.review.checks[1]
        old = check.excluded[0]
        foreign = replace(old, slot="elsewhere", revision="x1", file="foreign.json")
        changed = replace(check, excluded=(foreign, old))
        report = brief_report(replace(packet, review=replace(packet.review, checks=(changed,))))
        self.assertIn("phone.json", report)
        self.assertNotIn("foreign.json", report)
        self.assertNotIn("x1", report)

    def test_no_loss_of_multiple_sources_or_first_nonpass(self):
        packet = inspect_packet(ROOT / "examples" / "05-retry-pass")
        self.assertEqual(decision_source(packet.review.checks[0]), "run-2.xml")
        self.assertIn("failed → passed", brief_report(packet))
        p = Inputs()
        p.add()
        p.add()
        row = p.read().review.checks[0]
        self.assertEqual(decision_source(row), "result-1.data, result-2.data")

    def test_incomplete_and_stale_evidence_are_labeled(self):
        packet = inspect_packet(ROOT / "demo" / "disrupted")
        concise = brief_report(packet)
        for term in (
            "REVIEW",
            "ambiguous",
            "stale",
            "missing-slot",
            "break-detected",
            "claim missing",
        ):
            self.assertIn(term, concise)

    def test_brief_matches_reference_answers_and_decisive_sources(self):
        # A retry points at its first non-pass. A repeated clean pass points at its last run.
        sources = [
            ("run-1.xml", "run-2.xml"),
            ("run-1.xml", "run-2.xml"),
            ("run-1.xml", "no match"),
            ("run-1.xml",),
            ("run-2.xml",),
            ("no match",),
            ("run-1.xml",),
            ("run-1.xml",),
            ("no match",),
            ("run-1.xml",),
            ("no match", "no match"),
            ("run-2.xml",),
            ("run-1.xml",),
        ]
        for path, files in zip(sorted((ROOT / "expected").glob("*.json")), sources, strict=True):
            packet = inspect_packet(ROOT / "examples" / path.stem)
            answer = json.loads(path.read_bytes())
            header, *lines = brief_report(packet).splitlines()
            self.assertEqual(header, answer["status"].upper() + " · v9")
            for row, file, line in zip(answer["checks"], files, lines, strict=True):
                prefix = f"{row['case']} / {row['variant']} · {row['status']} · {file}"
                self.assertTrue(line.startswith(prefix), line)

    def test_same_name_clues_are_bounded_and_deterministic(self):
        planned = []
        observed = []
        for i in range(17):
            phone = Identity("lab", "phone", f"s{i}", "fixture", "same title")
            wide = Identity("lab", "wide", f"s{i}", "fixture", "same title")
            planned.append(Requirement(f"C-{i}", phone))
            observed.append(Observation(wide, "r9", 1, "passed", file=f"report-{i}.xml"))
        left = evaluate(planned, observed, target="r9")
        self.assertEqual(left, evaluate(planned, reversed(observed), target="r9"))
        for check in left.checks:
            self.assertEqual(check.status, "missing")
            self.assertEqual(len(check.notes), 3)
            self.assertIn("report-0.xml", check.notes[0])

    def test_a_title_only_search_would_miss_known_review_cases(self):
        misleading = []
        reports = rows = checks = holds = missing = 0
        for path in sorted((ROOT / "examples").iterdir()):
            manifest = json.loads((path / "manifest.json").read_bytes())
            expected = json.loads((ROOT / "expected" / (path.name + ".json")).read_bytes())
            self.assertEqual(inspect_packet(path).compact(), expected)
            passed = set()
            for run in manifest["runs"]:
                reports += 1
                for row in ET.parse(path / run["file"]).iter("testcase"):
                    rows += 1
                    if not any(c.tag in ("failure", "error", "skipped") for c in row):
                        passed.add(row.attrib["name"])
            checks += len(expected["checks"])
            missing += sum(c["status"] == "missing" for c in expected["checks"])
            if expected["status"] == "review":
                holds += 1
                if all(r["name"] in passed for r in manifest["required"]):
                    misleading.append(path.name)
        self.assertEqual((reports, rows, checks, holds, missing), (19, 21, 17, 11, 5))
        self.assertEqual(
            [s[:2] for s in misleading], ["01", "03", "04", "05", "06", "07", "08", "10", "12"]
        )

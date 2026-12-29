"""Reduced test vectors using fields observed from specific producers. See docs/profiles.md."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from regression_evidence import EvidenceError
from tests.packets import Inputs, slot

HERE = Path(__file__).parent / "fixtures" / "ctrf"
PW = "playwright-ctrf-json-reporter-0.4.0"
PY = "pytest-json-ctrf-0.6.5"


def fixture(runner):
    return json.loads((HERE / (runner + "-retry.json")).read_bytes())


def check(d, profile=PW, *, group="drawing", name="trace"):
    runner = "playwright" if profile == PW else "pytest"
    p = Inputs(slot("wide", runner, profile))
    p.plan.update(revision="v9", run="fixture-1")
    p.plan["required"][0].update(
        suite="shape.spec.js" if profile == PW else "pytest", classname=group, name=name
    )
    p.add(d, history="full")
    return p.review()


def clean():
    d = fixture("playwright")
    t = d["results"]["tests"][0]
    t.update(flaky=False, retries=0)
    del t["retryAttempts"]
    return d


class CtrfProfiles(unittest.TestCase):
    def test_native_history_and_independent_suite(self):
        d = fixture("playwright")
        r = check(d)
        self.assertEqual(r.checks[0].status, "retried")
        self.assertEqual(r.checks[0].history, ("failed", "passed"))
        self.assertEqual(check(d, group="search").status, "complete")
        self.assertEqual(check(clean()).status, "complete")

    def test_parameter_values_are_identity(self):
        d = fixture("pytest")

        def get(name):
            return check(d, PY, group="test_drawing.py", name=name).checks[0]

        wide = '["test_drawing.py::test_trace[wide]",{"size":1024}]'
        self.assertEqual(get(wide).history, ("failed", "passed"))
        self.assertEqual(get(wide.replace("1024", "390")).status, "missing")
        self.assertEqual(
            get('["test_drawing.py::test_trace[phone]",{"size":390}]').status, "skipped"
        )
        self.assertEqual(get("test_drawing.py::test_known").status, "skipped")
        t = d["results"]["tests"][0]
        t.update(retries=0, flaky=False)
        del t["retryAttempts"]
        self.assertEqual(get(wide).status, "passed")
        t["rawStatus"] = "xpassed"
        self.assertNotEqual(get(wide).status, "passed")

    def test_raw_failure_takes_precedence_over_expected_pass(self):
        d = clean()
        t = d["results"]["tests"][0]
        t["rawStatus"] = "failed"
        self.assertEqual(check(d).checks[0].status, "failed")
        del t["rawStatus"]
        self.assertEqual(check(d).status, "review")

    def test_no_clearance_on_missing_retries_or_disagreement(self):
        for k, v in (
            ("retries", 2),
            ("retryAttempts", []),
            ("retryAttempts", [{"status": "passed"}]),
        ):
            d = fixture("playwright")
            d["results"]["tests"][0][k] = v
            with self.subTest(key=k):
                self.assertEqual(check(d).status, "review")
        for section, key, value in (("environment", "commit", "v8"), ("summary", "tests", 3)):
            d = clean()
            d["results"][section][key] = value
            self.assertEqual(check(d).status, "review")
        d = clean()
        d["runId"] = "another"
        self.assertEqual(check(d).status, "review")
        d = clean()
        d["results"]["tests"][0]["suite"][0] = "phone"
        self.assertEqual(check(d).checks[0].status, "missing")

    def test_mixed_versions_or_producers_are_errors(self):
        for profile in (PW, PY):
            for bad in ("spec", "tool", "type"):
                d = deepcopy(fixture("playwright" if profile == PW else "pytest"))
                if bad == "spec":
                    d["specVersion"] = "other"
                if bad == "tool":
                    d["results"]["tool"]["name"] = "another"
                if bad == "type":
                    d["results"]["tests"][0]["retries"] = True
                with self.subTest(profile=profile, bad=bad), self.assertRaises(EvidenceError):
                    check(d, profile)

    def test_contradictory_outcome_count_blocks_even_with_correct_total(self):
        for bucket in ("failed", "passed", "skipped", "pending", "other"):
            d = clean()
            d["results"]["summary"][bucket] = 1
            with self.subTest(bucket=bucket):
                review = check(d)
                self.assertEqual(review.status, "review")
                self.assertIn("producer", [f.code for f in review.findings])
                self.assertEqual(review.checks[0].status, "incomplete")

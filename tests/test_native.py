import unittest
from copy import deepcopy

from regression_evidence import EvidenceError
from tests.packets import Inputs, slot


def native(profile, test_id, data, **run):
    runner = profile.split("-")[0]
    p = Inputs(slot(runner=runner, profile=profile))
    p.plan["required"][0].update(zip(("suite", "classname", "name"), test_id))
    p.add(data, history="full", **run)
    return p.review()


PY = "pytest-9.0.2-events-1"
PW = "playwright-1.58.2-json"
VI = "vitest-4.0.18-observer-1"
PY_TEST = ("pytest", "test_view.py", "test_view.py::test_screen[phone]")
PW_TEST = ("screen.spec.cjs", "view", "keeps revision")
VI_TEST = ("view.test.mjs", "view", "keeps revision")


def session(*phases, xfail=False):
    if not phases:
        phases = ("passed", "passed", "passed")
    return {
        "pytest": "9.0.2",
        "exit": int("failed" in phases),
        "selected": [PY_TEST[2]],
        "deselected": [],
        "errors": [],
        "events": [
            {"nodeid": PY_TEST[2], "phase": k, "status": v, "xfail": xfail and k == "call"}
            for k, v in zip(("setup", "call", "teardown"), phases, strict=True)
        ],
    }


def py(*parts):
    return {"format": "pytest-events-1", "sessions": list(parts or [session()])}


def pw(*statuses, expected="passed", status="expected"):
    results = [{"retry": i, "status": v, "workerIndex": 0} for i, v in enumerate(statuses)]
    return {
        "config": {"version": "1.58.2", "shard": None},
        "errors": [],
        "suites": [
            {
                "title": "screen.spec.cjs",
                "file": "screen.spec.cjs",
                "specs": [],
                "suites": [
                    {
                        "title": "view",
                        "specs": [
                            {
                                "title": "keeps revision",
                                "file": "screen.spec.cjs",
                                "tests": [
                                    {
                                        "projectName": "phone",
                                        "expectedStatus": expected,
                                        "status": status,
                                        "results": results,
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ],
    }


def vi(**edits):
    return {
        "vitest": "4.0.18",
        "reason": "passed",
        "errors": 0,
        "rows": [
            {
                "file": "view.test.mjs",
                "groups": ["view"],
                "name": "keeps revision",
                "state": "passed",
                "expectedFailure": False,
                "retryCount": 0,
                "repeatCount": 0,
                "flaky": False,
                **edits,
            }
        ],
    }


class Native(unittest.TestCase):
    def test_failed_run_without_any_failed_row_cannot_clear_a_pass(self):
        # A run-level failure with no corresponding event could hide a lost result.
        data = py()
        data["sessions"][0]["exit"] = 1
        for profile, identity, report in (
            (PY, PY_TEST, data),
            (VI, VI_TEST, {**vi(), "reason": "failed"}),
        ):
            with self.subTest(profile=profile):
                evaluation = native(profile, identity, report)
                self.assertEqual(evaluation.status, "review")
                self.assertEqual(evaluation.checks[0].status, "incomplete")
                self.assertIn("producer", [f.code for f in evaluation.findings])

    def test_success_flag_cannot_hide_disagreeing_failed_rows(self):
        data = py(session("passed", "failed", "passed"))
        data["sessions"][0]["exit"] = 0
        for profile, identity, report in ((PY, PY_TEST, data), (VI, VI_TEST, vi(state="failed"))):
            with self.subTest(profile=profile):
                evaluation = native(profile, identity, report)
                self.assertEqual(evaluation.checks[0].status, "failed")
                self.assertIn("producer", [f.code for f in evaluation.findings])

    def test_pytest_only_a_complete_session_and_exact_nodeid_can_pass(self):
        self.assertEqual(native(PY, PY_TEST, py()).status, "complete")
        for result in (
            session("passed", "failed", "passed"),
            session("passed", "skipped", "passed"),
            session("passed", "passed", "failed"),
            session(xfail=True),
        ):
            self.assertEqual(native(PY, PY_TEST, py(result)).status, "review")
        interrupted = session()
        interrupted["events"].pop()
        self.assertEqual(native(PY, PY_TEST, py(interrupted)).checks[0].status, "incomplete")
        other = (*PY_TEST[:2], PY_TEST[2].replace("phone", "wide"))
        self.assertEqual(native(PY, other, py()).checks[0].status, "missing")

    def test_pytest_filter_duplicate_and_retry(self):
        s = session()
        s.update(selected=[], events=[], deselected=[PY_TEST[2]])
        self.assertEqual(native(PY, PY_TEST, py(s)).checks[0].status, "not-run")
        s = session()
        s["events"].append(s["events"][1])
        self.assertEqual(native(PY, PY_TEST, py(s)).checks[0].status, "ambiguous")
        failed = session("passed", "failed", "passed")
        self.assertEqual(native(PY, PY_TEST, py(failed, session())).checks[0].status, "retried")

    def test_playwright_no_attempt_is_not_a_pass(self):
        for data, result in (
            (pw("passed"), "passed"),
            (pw(status="skipped"), "incomplete"),
            (pw("skipped", expected="skipped", status="skipped"), "skipped"),
            (pw("failed", expected="failed"), "failed"),
            (pw("failed", "passed", status="flaky"), "retried"),
            (pw("timedOut", status="unexpected"), "failed"),
            (pw("interrupted", status="unexpected"), "incomplete"),
        ):
            with self.subTest(result=result):
                self.assertEqual(native(PW, PW_TEST, data).checks[0].status, result)
        data = pw("passed")
        test = data["suites"][0]["suites"][0]["specs"][0]["tests"][0]
        test["projectName"] = "wide"
        self.assertEqual(native(PW, PW_TEST, data).status, "review")
        test["projectName"] = "phone"
        test["results"][0]["workerIndex"] = -1
        self.assertNotEqual(native(PW, PW_TEST, data).status, "complete")

    def test_playwright_numeric_retries_and_missing_history(self):
        data = pw("failed", "passed", status="flaky")
        attempts = data["suites"][0]["suites"][0]["specs"][0]["tests"][0]["results"]
        attempts.reverse()
        self.assertEqual(native(PW, PW_TEST, data).checks[0].history, ("failed", "passed"))
        attempts.pop()
        self.assertEqual(native(PW, PW_TEST, data).checks[0].status, "incomplete")
        data = pw("passed")
        data["errors"] = [{"message": "interrupted"}]
        self.assertEqual(native(PW, PW_TEST, data).status, "review")

    def test_playwright_never_splices_attempts_from_different_test_records(self):
        report = pw("passed")
        records = report["suites"][0]["suites"][0]["specs"][0]["tests"]
        # This other record lost its initial attempt. Both titles are identical.
        second = deepcopy(records[0])
        second["results"][0]["retry"] = 1
        records.append(second)
        review = native(PW, PW_TEST, report)
        self.assertEqual(review.status, "review")
        self.assertEqual(review.checks[0].status, "incomplete")
        self.assertTrue(any("retry" in issue.detail for issue in review.findings))

    def test_vitest_final_status_loses_retry_and_expectation_evidence(self):
        self.assertEqual(native(VI, VI_TEST, vi()).status, "complete")
        for changes in (
            {"flaky": True},
            {"retryCount": 1},
            {"expectedFailure": True},
            {"repeatCount": 1},
            {"state": "skipped"},
            {"state": "failed"},
            {"retryCount": None},
        ):
            self.assertEqual(native(VI, VI_TEST, vi(**changes)).status, "review")

    def test_version_mismatch_requires_explicit_support(self):
        for profile, ident, data in (
            (PY, PY_TEST, py()),
            (PW, PW_TEST, pw("passed")),
            (VI, VI_TEST, vi()),
        ):
            changed = deepcopy(data)
            if profile == PY:
                changed["sessions"][0]["pytest"] = "10"
            elif profile == PW:
                changed["config"]["version"] = "2"
            else:
                changed["vitest"] = "other"
            with self.subTest(profile=profile), self.assertRaises(EvidenceError):
                native(profile, ident, changed)

"""Real reporter controls, captured locally. No runner installations needed to replay."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from regression_evidence import inspect_packet
from regression_evidence.bundle import replay, seal
from regression_evidence.comparison import prove
from tests.test_native import PW, PY, VI, native
from tools.capture import plan_for
from tools.runners import package, prepare, pytest_capture

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "native"
DEMO = ROOT / "demo"


def capture(name):
    return json.loads((FIXTURES / (name + ".json")).read_bytes())


class CapturedProfiles(unittest.TestCase):
    def test_pytest_run_uses_only_its_own_collection_root(self):
        # A temporary directory under a configured parent would otherwise add a
        # random prefix to every node ID. Inspect the command without requiring pytest.
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "pytest.ini").write_text("[pytest]\naddopts = --collect-only\n")
            job = root / "a temporary job"
            job.mkdir()
            prepare(job, package("fixed"))
            (job / "pytest-session.json").write_text('{"exit": 0}')
            with (
                patch("tools.runners.version", return_value="9.0.2"),
                patch("tools.runners.run", return_value=0) as runner,
            ):
                pytest_capture(job)
            cwd, args = runner.call_args.args
            self.assertEqual(cwd, job)
            self.assertIn("--confcutdir=.", args)
            self.assertIn("-c", args)
            config = cwd / args[args.index("-c") + 1]
            self.assertEqual(config.parent, job)
            self.assertEqual(config.read_text(encoding="ascii"), "[pytest]\n")

    def test_playwright(self):
        ident = ("screen.spec.cjs", "inventory", "keeps newest revision")
        for suffix, status in (
            ("skip", "skipped"),
            ("list", "incomplete"),
            ("filter", "missing"),
            ("retry", "retried"),
            ("expected", "failed"),
        ):
            with self.subTest(suffix=suffix):
                data = capture("playwright-" + suffix)
                r = native(PW, ident, data)
                self.assertEqual(r.checks[0].status, status)
                self.assertEqual(r.status, "review")
                if suffix == "retry":
                    self.assertEqual(r.checks[0].history, ("failed", "passed"))
                if suffix == "list":
                    r = native(PW, ident, data, state="listed")
                    self.assertEqual(r.checks[0].execution, "confirmed unexecuted")
        unrelated = ("screen.spec.cjs", "unrelated", "keeps newest revision")
        self.assertEqual(native(PW, unrelated, capture("playwright-filter")).status, "complete")

    def test_pytest(self):
        for name, status, mode in (
            ("test_parameter[wide]", "passed", "filter"),
            ("test_parameter[phone]", "not-run", "filter"),
            ("test_parameter[phone]", "skipped", "full"),
            ("test_expected", "skipped", "full"),
            ("test_unexpected_success", "incomplete", "full"),
            ("test_deliberate_retry", "retried", "retry"),
        ):
            with self.subTest(name=name, mode=mode):
                data = (
                    capture("pytest-" + mode)
                    if mode != "full"
                    else json.loads((DEMO / "fixed" / "service.json").read_bytes())
                )
                ident = ("pytest", "check_service.py", "check_service.py::" + name)
                r = native(PY, ident, data)
                self.assertEqual(r.checks[0].status, status)
                if mode == "retry":
                    self.assertEqual(r.checks[0].history, ("failed", "passed"))

    def test_vitest(self):
        data = json.loads((DEMO / "fixed" / "clients.json").read_bytes())
        for name, status in (
            ("deliberate retry", "incomplete"),
            ("known break", "incomplete"),
            ("optional phone", "skipped"),
        ):
            check = native(VI, ("contract.test.mjs", "diagnostics", name), data).checks[0]
            self.assertEqual(check.status, status)
        ident = ("contract.test.mjs", "compatibility", "strict v1 reads candidate")
        self.assertEqual(native(VI, ident, capture("vitest-filter")).checks[0].status, "skipped")

    def test_actual_regression_one_fault_all_other_controls_pass(self):
        steps = []
        for mode in ("broken", "fixed", "relapse"):
            p = inspect_packet(DEMO / mode)
            self.assertEqual(p.files.contents["sample.zip"], package(mode))
            self.assertEqual(p.plan, plan_for(mode, package(mode)))
            self.assertEqual(p.review.checks[1].status, "passed" if mode == "fixed" else "failed")
            self.assertEqual(
                [c.status for i, c in enumerate(p.review.checks) if i != 1], ["passed"] * 5
            )
            self.assertEqual(replay(seal(p)).review, p.review)
            steps.append(p)
        args = dict(
            case="VIEW-7", variant="phone", checkpoint="late response", defect="stale-visible"
        )
        result = prove(*steps, **args)
        self.assertEqual(result["status"], "demonstrated", result["findings"])
        self.assertEqual(
            prove(steps[0], inspect_packet(DEMO / "disrupted"), steps[2], **args)["status"],
            "review",
        )
        self.assertEqual(
            [c.claim.observed for c in steps[1].review.checks],
            [
                "kept-current",
                "kept-current",
                "applied-once",
                "eligible-to-measure",
                "break-detected",
                "compatible",
            ],
        )

    def test_only_the_phone_shows_a_stale_value_after_reconnect(self):
        for mode in ("broken", "fixed", "relapse"):
            for view in ("phone", "wide"):
                payload = json.loads((DEMO / mode / (view + "-view.json")).read_bytes())
                point = payload["checkpoints"][2]
                self.assertEqual(point["id"], "late response")
                bad = mode != "fixed" and view == "phone"
                self.assertEqual(
                    point["evidence"]["displayed"],
                    {"revision": 8, "quantity": 0} if bad else {"revision": 9, "quantity": 3},
                )
                self.assertEqual(point["status"], "failed" if bad else "passed")

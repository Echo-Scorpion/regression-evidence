import contextlib
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from regression_evidence.cli import main
from regression_evidence.packet import inspect_packet

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo"


def run(*args, exit_code=0):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        result = main([str(s) for s in args])
    if result != exit_code:
        raise AssertionError(err.getvalue())
    if exit_code:
        assert not out.getvalue()
        return err.getvalue()
    assert not err.getvalue()
    return out.getvalue()


class Commands(unittest.TestCase):
    def test_claims_locations_and_provenance_visible(self):
        for mode in ("html", "text"):
            answer = run("explain", DEMO / "fixed", "--format", mode)
            for piece in (
                "break-detected",
                "kept-current",
                "strict-v1",
                "wide-view.json",
                "release-1",
                "lab-fixed",
                "1/1",
                "playwright-1.58.2-json",
                "0.1.0",
            ):
                self.assertIn(piece, answer)
        answer = run("explain", DEMO / "disrupted")
        self.assertIn("missing-slot", answer)
        self.assertIn("duplicate-report", answer)

    def test_roundtrip_command_and_external_pin(self):
        with TemporaryDirectory() as td:
            path = Path(td) / "release evidence.json"
            sealed = json.loads(run("seal", DEMO / "fixed", path))
            original = run("explain", DEMO / "fixed", "--format", "json")
            reproduced = run("replay", path, "--expect", sealed["sha256"], "--format", "json")
            self.assertEqual(original, reproduced)
            self.assertIn("external", run("replay", path, "--expect", "0" * 64, exit_code=2))
            self.assertIn(
                "plan", run("check", DEMO / "fixed", "--expect-plan", "0" * 64, exit_code=2)
            )

    def test_artifact_comparison_and_history(self):
        for other, result in (("fixed", "matched"), ("broken", "mismatch")):
            self.assertEqual(
                json.loads(run("artifact", DEMO / "fixed", DEMO / other / "sample.zip"))["status"],
                result,
            )
        data = json.loads(run("history", DEMO / "fixed", DEMO / "disrupted"))
        self.assertEqual(data["current"], "review")
        self.assertEqual(len(data["tracks"]), 6)

    def test_detailed_output_explains_even_unsatisfied_claims(self):
        data = json.loads(run("explain", DEMO / "disrupted", "--format", "json"))
        self.assertEqual(data["checks"][1]["execution"], "unknown")
        self.assertEqual(data["checks"][1]["claim"]["status"], "missing")
        self.assertIn("plan.json", data["digests"])
        self.assertFalse(any(s["status"] == "passed" for s in data["checks"][:2]))

    def test_externally_pinned_plan_identifies_the_scope(self):
        packet = inspect_packet(DEMO / "fixed")
        result = json.loads(
            run("check", DEMO / "fixed", "--expect-plan", packet.context["plan_sha256"])
        )
        self.assertEqual(result["status"], "complete")
        self.assertIn("claims", result)
        self.assertIn("break-detected", str(result["claims"]))

    def test_drawing_example_contract_and_escape(self):
        packet = ROOT / "examples" / "01-skipped-phone"
        self.assertEqual(json.loads(run(packet)), json.loads(run("check", packet)))
        page = run("explain", packet, "--format", "html")
        self.assertIn("Content-Security-Policy", page)
        self.assertNotIn("<script", page)

import json
import os
import subprocess
import sys
import tempfile
import unittest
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
from regression_evidence.data import Files
from regression_evidence.packet import read

ROOT = Path(__file__).resolve().parents[1]
KEY = Identity("browser", "phone", "drawing", "Sheet", "stays current")


class Rules(unittest.TestCase):
    def test_reversed_originals(self):
        for d in sorted((ROOT / "examples").iterdir()):
            with self.subTest(d=d.name):
                captured = inspect_packet(d)
                want = json.loads((ROOT / "expected" / (d.name + ".json")).read_text())
                self.assertEqual(want, captured.review.as_dict())
                data = captured.files.contents.copy()
                manifest = json.loads(data["manifest.json"])
                manifest["runs"].reverse()
                data["manifest.json"] = json.dumps(manifest).encode()
                reversed_packet = read(Files.memory(data))
                self.assertEqual(reversed_packet.review, captured.review)

    def test_exact_match_all_five_fields(self):
        for field in KEY.__slots__:
            values = {k: getattr(KEY, k) for k in KEY.__slots__}
            values[field] += "-other"
            observation = Observation(Identity(**values), "v9", 1, "passed")
            result = evaluate([Requirement("D", KEY)], [observation], target="v9")
            self.assertEqual("missing", result.checks[0].status, field)

    def test_error_outranks_skip(self):
        d = inspect_packet(ROOT / "examples/01-skipped-phone").files.contents
        d["run-2.xml"] = d["run-2.xml"].replace(b"<skipped", b"<error/><skipped")
        self.assertEqual(read(Files.memory(d)).review.checks[1].status, "failed")

    def test_only_exact_build(self):
        old = Observation(KEY, "v9", 1, "passed", build="old")
        result = evaluate([Requirement("D", KEY)], [old], target="v9", build="new")
        self.assertEqual(result.checks[0].status, "stale")
        self.assertEqual(result.checks[0].history, ())
        self.assertEqual(result.checks[0].excluded, (old,))

    def test_build_scoped_observations_cannot_silently_become_revision_only(self):
        # The revision is the same, but these two attempts came from different binaries.
        rows = [
            Observation(KEY, "v9", i, "passed", build=b) for i, b in enumerate(("old", "new"), 1)
        ]
        with self.assertRaisesRegex(EvidenceError, "target build"):
            evaluate([Requirement("D", KEY)], rows, target="v9")
        correct = evaluate([Requirement("D", KEY)], rows, target="v9", build="old")
        self.assertEqual(correct.checks[0].history, ("passed",))
        self.assertEqual(correct.checks[0].excluded, (rows[1],))

    def test_job_scoped_observations_require_a_planned_slot(self):
        rows = [
            Observation(KEY, "v9", i, "passed", slot=s) for i, s in enumerate(("first", "other"), 1)
        ]
        with self.assertRaisesRegex(EvidenceError, "required slot"):
            evaluate([Requirement("D", KEY)], rows, target="v9")
        correct = evaluate([Requirement("D", KEY, slot="first")], rows, target="v9")
        self.assertIn("wrong-slot", [f.code for f in correct.findings])
        self.assertEqual(correct.status, "review")

    def test_stronger_policy_preserves_proven_outcomes(self):
        observations = [Observation(KEY, "v9", n, "passed") for n in [2, 1]]
        result = evaluate(
            [Requirement("D", KEY)], observations, target="v9", policy=Policy(review_repeats=True)
        )
        self.assertEqual(("review", "passed"), (result.status, result.checks[0].status))

    def test_provenance_for_ambiguous(self):
        check = inspect_packet(ROOT / "examples/08-ambiguous").review.checks[0]
        self.assertEqual(check.history, ())
        self.assertEqual(len(set(o.locator for o in check.observations)), 2)

    def test_invalid_xml_or_decision_cannot_pass(self):
        data = inspect_packet(ROOT / "examples/01-skipped-phone").files.contents
        good = data["run-1.xml"]
        for xml in [
            b"<summary/>",
            b"<!DOCTYPE x>" + good,
            good.decode().encode("utf-16"),
            good.replace(b"/>", b"><flakyFailure/></testcase>"),
            good.replace(b"classname=", b"status='disabled' classname="),
            good.replace(b" />", b">ignored</testcase>"),
            b"<testsuite name='a'><extra/></testsuite>",
            b"<testsuite name='a'><testcase name='t'/></testsuite>",
            b"<testsuites><testcase/></testsuites>",
            b"<?>",
        ]:
            with self.subTest(xml=xml), self.assertRaises(EvidenceError):
                read(Files.memory({**data, "run-1.xml": xml}))

    def test_invalid_manifest(self):
        data = inspect_packet(ROOT / "examples/01-skipped-phone").files.contents
        for key, bad in [
            ("attempt", 0),
            ("attempt", True),
            ("attempt", 1.5),
            ("variant", None),
            ("file", "../other.xml"),
            ("file", r"..\other.xml"),
            ("file", "https://example.org/x"),
            ("file", "C:other.xml"),
            ("file", "other.xml"),
            ("file", "CON"),
            ("runner", " "),
        ]:
            m = json.loads(data["manifest.json"])
            m["runs"][0][key] = bad
            with self.subTest(key=key, value=bad), self.assertRaises(EvidenceError):
                read(Files.memory({**data, "manifest.json": json.dumps(m).encode()}))
        for m in [b"[]", b'{"a":1,"a":2}', b'{"x": NaN}', b'{"x":1e500}', b"{}"]:
            with self.subTest(m=m), self.assertRaises(EvidenceError):
                read(Files.memory({"manifest.json": m}))

    def test_malformed_has_diagnostic_and_no_stdout(self):
        with tempfile.TemporaryDirectory(prefix="input folder ") as p:
            (Path(p) / "manifest.json").write_text("{")
            r = subprocess.run(
                [sys.executable, str(ROOT / "app.py"), p], capture_output=True, timeout=30
            )
            self.assertNotEqual(r.returncode, 0)
            self.assertIn(b"manifest.json", r.stderr)
            self.assertEqual(r.stdout, b"")
            self.assertNotIn(b"Traceback", r.stderr)

    def test_hard_link_does_not_escape_boundary(self):
        with tempfile.TemporaryDirectory() as p:
            a = Path(p) / "a"
            a.write_bytes(b"{}")
            os.link(a, Path(p) / "manifest.json")
            with self.assertRaisesRegex(EvidenceError, "regular file"):
                inspect_packet(p)

    def test_review_report_and_missing_identity(self):
        packet = ROOT / "examples/03-missing-variant"
        result = subprocess.run(
            [sys.executable, str(ROOT / "app.py"), "explain", str(packet)],
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        for word in [
            "REVIEW",
            "MISSING",
            "browser / phone / drawing / Sheet / stays current",
            "run-1.xml",
            "attempt 1",
        ]:
            self.assertIn(word, result.stdout.decode("utf-8"))

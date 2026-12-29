import unittest

from regression_evidence import EvidenceError
from tests.packets import Inputs, encode, sha, xml


def trial():
    p = Inputs()
    p.plan["required"][0]["claim"] = {
        "kind": "api",
        "scenario": "legacy-reader",
        "subject": "strict-v1/client-to-server",
        "expect": "break-detected",
        "checkpoints": ["control", "changed payload"],
    }
    row = p.add()
    w = {
        k: row[k]
        for k in ("revision", "build", "plan_sha256", "run", "generation", "slot", "variant")
    }
    w.update(
        version=1,
        case="SCREEN-2",
        attempt=1,
        report_sha256=row["sha256"],
        locator="suite[1]/child[1]",
        kind="api",
        scenario="legacy-reader",
        subject="strict-v1/client-to-server",
        disposition="break-detected",
        checkpoints=[
            {"id": "control", "status": "passed", "evidence": {"accepted": True}},
            {
                "id": "changed payload",
                "status": "passed",
                "evidence": {"accepted": False, "extra": "price"},
            },
        ],
    )
    return p, w


def attach(p, w):
    p.files["witness.json"] = encode(w)
    p.extra["witnesses"] = [{"file": "witness.json", "sha256": sha(encode(w))}]
    return p.review()


class ClaimTests(unittest.TestCase):
    def test_checkpoints_must_follow_the_declared_order(self):
        p, w = trial()
        w["checkpoints"].reverse()
        r = attach(p, w)
        self.assertEqual(r.status, "review")
        self.assertEqual(r.checks[0].claim.status, "out-of-order")

    def test_a_detection_can_pass_without_claiming_compatibility(self):
        p, w = trial()
        r = attach(p, w)
        self.assertEqual(r.status, "complete")
        self.assertEqual(r.checks[0].claim.status, "supported")
        self.assertEqual(r.checks[0].claim.observed, "break-detected")
        w["disposition"] = "compatible"
        r = attach(p, w)
        self.assertEqual(r.checks[0].status, "passed")
        self.assertEqual(r.checks[0].claim.status, "different")
        self.assertEqual(r.status, "review")

    def test_missing_or_duplicate_evidence_prevents_claim(self):
        p, w = trial()
        r = p.review()
        self.assertEqual(r.checks[0].claim.status, "missing")
        self.assertEqual(r.status, "review")
        attach(p, w)
        p.extra["witnesses"] *= 2
        self.assertEqual(p.review().checks[0].claim.status, "ambiguous")
        p.extra["witnesses"].pop()
        p.extra["witnesses"][0]["sha256"] = sha(b"other")
        self.assertEqual(p.review().status, "review")

    def test_checkpoint_must_be_observed_and_pass(self):
        for problem in ("missing", "failed", "duplicate", "wrong", "empty", "not-run"):
            p, w = trial()
            c = w["checkpoints"]
            if problem == "missing":
                c.pop()
            elif problem in ("failed", "not-run"):
                c[1]["status"] = problem
            elif problem == "duplicate":
                c.append(c[1])
            elif problem == "wrong":
                c[1]["id"] = "different"
            elif problem == "empty":
                c[1]["evidence"] = {}
            with self.subTest(problem=problem):
                result = attach(p, w)
                self.assertEqual(result.status, "review")
                self.assertIn("changed payload", str(result.checks[0].claim))

    def test_binding_rejects_misattributed_witness(self):
        for field, value in {
            "revision": "r1",
            "build": sha(b"old"),
            "slot": "tablet",
            "run": "job-1",
            "generation": 2,
            "report_sha256": sha(b"unrelated"),
            "locator": "suite[1]/child[2]",
            "plan_sha256": sha(b"unbound"),
            "case": "SCREEN-3",
            "attempt": 2,
            "variant": "wide",
            "kind": "other",
            "scenario": "native-reader",
            "subject": "tolerant-v1",
        }.items():
            p, w = trial()
            w[field] = value
            with self.subTest(field=field):
                r = attach(p, w)
                self.assertEqual(r.status, "review")
                self.assertNotEqual(r.checks[0].claim.status, "supported")

    def test_witness_cannot_clear_skipped_observation(self):
        p, w = trial()
        p.files["result-1.data"] = raw = xml("<skipped/>")
        p.runs[0]["sha256"] = w["report_sha256"] = sha(raw)
        result = attach(p, w)
        self.assertEqual(result.checks[0].claim.status, "blocked")
        self.assertEqual(result.status, "review")

    def test_claim_and_witness_schema_matters(self):
        p, w = trial()
        w["attempt"] = True
        with self.assertRaises(EvidenceError):
            attach(p, w)
        p.plan["required"][0]["claim"]["checkpoints"] = []
        with self.assertRaises(EvidenceError):
            p.review()

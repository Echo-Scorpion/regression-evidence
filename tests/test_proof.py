import unittest

from regression_evidence.comparison import prove
from tests.packets import encode, sha, xml
from tests.test_claims import attach, trial


def step(
    index,
    failing,
    *,
    test="suite",
    point="failed",
    locator="suite[1]/child[1]",
    header="regression",
):
    p, w = trial()
    p.artifact = f"product-{index}".encode()
    p.plan["test_sha256"] = sha(test.encode())
    for part in (p.plan, p.runs[0], w):
        part.update(revision="r" + str(index), run="id" + str(index), build=sha(p.artifact))
    p.runs[0]["plan_sha256"] = w["plan_sha256"] = sha(encode(p.plan))
    if failing:
        w["locator"] = locator
        w["disposition"] = header
        w["checkpoints"][-1]["status"] = point
        p.files["result-1.data"] = xml("<failure/>")
        p.runs[0]["sha256"] = w["report_sha256"] = sha(p.files["result-1.data"])
    attach(p, w)
    return p.read()


def compare(a, b, c):
    return prove(
        a, b, c, case="SCREEN-2", variant="phone", checkpoint="changed payload", defect="regression"
    )


class ProofTests(unittest.TestCase):
    def test_all_three_actual_artifacts_are_needed(self):
        a, b, c = step(1, True), step(2, False), step(3, True)
        c.context["artifact_verified"] = False
        self.assertEqual(compare(a, b, c)["status"], "review")

    def test_controlled_reappearance_requires_same_checkpoint_every_time(self):
        a, b, c = step(1, True), step(2, False), step(3, True)
        self.assertEqual(compare(a, b, c)["status"], "demonstrated")
        for bad in (
            a,
            b,
            step(3, True, test="replacement"),
            step(3, True, point="passed"),
            step(3, True, locator="suite[1]/child[2]"),
            step(3, True, header="different"),
        ):
            with self.subTest(revision=bad.review.revision):
                self.assertEqual(compare(a, b, bad)["status"], "review")
        self.assertEqual(compare(a, a, c)["status"], "review")

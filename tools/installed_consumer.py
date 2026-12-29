"""Executed via an isolated interpreter outside the checkout, using only the installed wheel."""

from __future__ import annotations

import sys
from importlib.metadata import version
from pathlib import Path

import regression_evidence as api
from regression_evidence.adapters import Extraction, Profile, Row
from regression_evidence.bundle import replay, seal
from regression_evidence.comparison import history, prove


def main():
    assert sys.flags.isolated and not sys.flags.optimize
    root = Path(sys.argv[1])
    location = Path(api.__file__).resolve()
    assert location.is_relative_to(Path(sys.prefix).resolve()) and not location.is_relative_to(root)
    assert api.__version__ == version("regression-evidence")
    assert (location.with_name("py.typed")).is_file()
    test = api.Identity("browser", "phone", "drawing", "Sheet", "fresh")
    req = api.Requirement("VIEW-7", test)
    stale = api.Observation(test, "r8", 1, "passed")
    current = api.Observation(test, "r9", 1, "skipped")
    result = api.evaluate([req], [stale, current], target="r9")
    assert result.status == "review" and result.checks[0].status == "skipped"

    def example(raw, ctx):
        return Extraction((Row("drawing", "Sheet", "fresh", "passed", "line 1"),))

    profile = Profile("example", example)
    assert callable(profile.extract)
    steps = [api.inspect_packet(root / "demo" / name) for name in ("broken", "fixed", "relapse")]
    assert history(steps)["current"] == "review"
    assert (
        prove(
            *steps,
            case="VIEW-7",
            variant="phone",
            checkpoint="late response",
            defect="stale-visible",
        )["status"]
        == "demonstrated"
    )
    assert api.review_packet(root / "demo" / "node" / "clean").status == "complete"
    other = api.inspect_packet(root / "demo" / "disrupted")
    assert replay(seal(other)).review == other.review
    assert {"missing-slot", "duplicate-slot", "stale-target"} <= {
        f.code for f in other.review.findings
    }
    print("Installed library consumer verified")


if __name__ == "__main__":
    main()

"""Local CI, sequential by design. Uses already installed Python versions and no services."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX = tomllib.loads((ROOT / "ci" / "matrix.toml").read_text(encoding="utf-8"))


def command(args, *, cwd=ROOT, timeout=600, env=None, echo=False) -> str:
    settings = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PIP_NO_INDEX": "1",
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PYTHONUTF8": "1",
        "PYTHONOPTIMIZE": "0",
        "PYTHONHASHSEED": "0",
        "SOURCE_DATE_EPOCH": "1704067200",
        **(env or {}),
    }
    settings.pop("PYTHONPATH", None)
    child = subprocess.run(
        args,
        cwd=cwd,
        capture_output=True,
        timeout=timeout,
        env=settings,
        encoding="utf-8",
        errors="replace",
    )
    if child.returncode:
        raise RuntimeError(
            f"{Path(args[0]).name} failed with {child.returncode}\n"
            + child.stdout[-1700:]
            + child.stderr[-2200:]
        )
    if echo:
        print(child.stdout.strip(), flush=True)
    return child.stdout


def interpreters() -> dict[str, list[str]]:
    result = {}
    for v in MATRIX["python"]:
        if v == ".".join(map(str, sys.version_info[:2])):
            prefix = [sys.executable]
        elif shutil.which("py") and os.name == "nt":
            prefix = ["py", "-" + v]
        elif executable := shutil.which("python" + v):
            prefix = [executable]
        else:
            raise RuntimeError(f"Required Python {v} not found")
        # Resolve once. Never substitute another interpreter for a missing matrix entry.
        exe = command([*prefix, "-I", "-B", "-c", "import sys; print(sys.executable)"]).strip()
        found = command(
            [exe, "-I", "-B", "-c", "import platform; print(platform.python_version())"]
        ).strip()
        if not found.startswith(v + "."):
            raise RuntimeError(f"Expected Python {v}, got {found}")
        result[v] = [exe]
    return result


def check_source() -> None:
    if sys.flags.optimize:
        raise RuntimeError("Checks require Python assertions")
    v = ".".join(map(str, sys.version_info[:2]))
    if v not in MATRIX["python"]:
        raise RuntimeError(f"Python {v} is outside the tested matrix")
    print(f"Source checks on Python {sys.version.split()[0]}", flush=True)
    count = MATRIX["required_cases"]
    for args, expect in (
        ([], "case pairs readable"),
        (["--run", sys.executable, "app.py"], "implementation cases matched"),
    ):
        report = command([sys.executable, "-B", "verify.py", *args])
        if f"{count}/{count} {expect}" not in report:
            raise RuntimeError(report)
        print(report.strip().splitlines()[-1], flush=True)
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
    result = unittest.TextTestRunner(verbosity=0).run(suite)
    if (
        not result.wasSuccessful()
        or result.testsRun < MATRIX["minimum_tests"]
        or result.skipped
        or result.expectedFailures
    ):
        raise RuntimeError("Missing, failed, skipped or unexpectedly unexecuted tests")
    print(f"{result.testsRun} tests executed without skips", flush=True)
    command([sys.executable, "-B", "-m", "tools.walkthrough", "--check"])
    runner_names = set()
    for directory in (ROOT / "demo" / "fixed", ROOT / "demo" / "node" / "clean"):
        plan = json.loads((directory / "plan.json").read_bytes())
        runner_names.update(s["runner"] for s in plan["slots"])
    if runner_names != set(MATRIX["profiles"]):
        raise RuntimeError("Runner matrix changed")
    paths = [str(ROOT / "demo" / mode) for mode in MATRIX["release_steps"]]
    proof = json.loads(
        command(
            [
                sys.executable,
                "-B",
                "app.py",
                "prove",
                *paths,
                "--case",
                "VIEW-7",
                "--variant",
                "phone",
                "--checkpoint",
                "late response",
                "--defect",
                "stale-visible",
            ]
        )
    )
    if proof["status"] != "demonstrated":
        raise RuntimeError(proof)
    print("Controlled phone regression demonstrated", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--matrix", action="store_true", help="Run checks for each Python in ci/matrix.toml"
    )
    parser.add_argument(
        "--package", action="store_true", help="Build and check isolated installs on both versions"
    )
    parser.add_argument("--output", type=Path, help="Keep verified builds in a new directory")
    opts = parser.parse_args()
    if opts.output is not None and not opts.package:
        parser.error("--output requires --package")
    if opts.matrix:
        for prefix in interpreters().values():
            command([*prefix, "-B", "-m", "tools.ci"], echo=True, timeout=1200)
    else:
        check_source()
    if opts.package:
        from .distribution import verify_distributions

        verify_distributions(opts.output)


if __name__ == "__main__":
    main()

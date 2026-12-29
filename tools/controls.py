"""Capture intentionally adverse runner controls locally, outside the library."""

from __future__ import annotations

import argparse
from pathlib import Path

from . import runners as lab
from .capture import browser_report, encoded, write_new


def controls():
    artifact = lab.package("fixed")
    for mode in ("retry", "filter"):
        with lab.sandbox() as root:
            p = lab.prepare(root, artifact)
            yield "pytest-" + mode, lab.pytest_capture(p, mode)
    with lab.sandbox() as root:
        p = lab.prepare(root, artifact)
        yield "vitest-filter", lab.vitest_capture(p, "filter")
    for mode in ("skip", "retry", "expected", "filter", "list"):
        with lab.sandbox() as root:
            p = lab.prepare(root, artifact)
            report = lab.playwright_capture(p, "phone", mode)
            yield "playwright-" + mode, browser_report(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    dest = parser.parse_args().target
    if dest.exists():
        raise FileExistsError(dest)
    files = {}
    for name, data in controls():
        files[name + ".json"] = encoded(data)
        print(f"{name} captured", flush=True)
    write_new(files, dest)


if __name__ == "__main__":
    main()

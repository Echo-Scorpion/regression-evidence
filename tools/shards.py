"""Two single-worker Playwright jobs and an intentionally incomplete delivery."""

from __future__ import annotations

import argparse
from pathlib import Path

from regression_evidence.data import Files, digest
from regression_evidence.packet import read

from . import runners as lab
from .capture import browser_report, encoded, project, test_digest, write_new


def collect():
    artifact = lab.package("fixed")
    context = {"revision": "r9", "build": digest(artifact), "run": "sharded-lab", "generation": 1}
    # Declare the assignment before either job starts. The second suite is an independent control.
    slots = [
        {
            "slot": f"part-{n}",
            "variant": "phone",
            "runner": "playwright",
            "profile": "playwright-1.58.2-json",
            "environment": "chromium-390x844",
            "shard": f"{n}/2",
        }
        for n in (1, 2)
    ]
    required = [
        {
            "slot": f"part-{n}",
            "case": case,
            "suite": "screen.spec.cjs",
            "classname": group,
            "name": "keeps newest revision",
        }
        for n, case, group in ((1, "VIEW-7", "inventory"), (2, "CONTROL", "unrelated"))
    ]
    plan = {**context, "test_sha256": test_digest(), "slots": slots, "required": required}
    files = {"plan.json": encoded(plan), "sample.zip": artifact}
    plan_hash = digest(files["plan.json"])
    manifest = {
        "version": 2,
        "artifact": "sample.zip",
        "plan": "plan.json",
        "plan_sha256": plan_hash,
        "runs": [],
    }
    for slot in slots:
        with lab.sandbox() as root:
            p = lab.prepare(root, artifact)
            raw = lab.playwright_capture(p, shard=slot["shard"])
            clean = browser_report(raw)
            clean["stats"] = project(raw["stats"], "expected unexpected skipped flaky")
            file = slot["slot"] + ".json"
            files[file] = encoded(clean)
            manifest["runs"].append(
                {
                    **context,
                    **slot,
                    "state": "finished",
                    "history": "full",
                    "file": file,
                    "sha256": digest(files[file]),
                    "plan_sha256": plan_hash,
                }
            )
            print("Captured", slot["shard"], clean["config"]["shard"], clean["stats"], flush=True)
    files["manifest.json"] = encoded(manifest)
    complete = read(Files.memory(files))
    if complete.review.status != "complete":
        raise RuntimeError(str(complete.review.findings) + str(complete.compact()))
    return files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    dest = parser.parse_args().destination
    if dest.exists():
        raise FileExistsError(dest)
    write_new(collect(), dest)
    print("Verified both same-title checks against their declared partitions.")

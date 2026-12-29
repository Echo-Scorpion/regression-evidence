"""An external producer for the included fictional application. Never consumes arbitrary packets."""

from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path
from time import perf_counter

from regression_evidence.data import Files, canonical, digest
from regression_evidence.packet import read

from . import runners as lab

SLOTS = [
    ("wide", "playwright", "wide", "playwright-1.58.2-json", "chromium-1024x768"),
    ("phone", "playwright", "phone", "playwright-1.58.2-json", "chromium-390x844"),
    ("service", "pytest", "packaged", "pytest-9.0.2-events-1", "python"),
    ("clients", "vitest", "js", "vitest-4.0.18-observer-1", "node"),
]
CONTEXT = ("revision", "build", "run", "generation")


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode()


def project(data, fields):
    return {k: data[k] for k in fields.split()}


def browser_report(data):
    """Whitelist native JSON fields. Drop paths, timestamps, traces, host IDs and log bodies."""

    def suite(s):
        out = project(s, "title")
        if "file" in s:
            assert s["file"] == "screen.spec.cjs"
            out["file"] = s["file"]
        out["specs"] = []
        for spec in s["specs"]:
            item = project(spec, "title file")
            item["tests"] = []
            for t in spec["tests"]:
                result = project(t, "projectName expectedStatus status")
                result["results"] = [project(r, "retry status workerIndex") for r in t["results"]]
                item["tests"].append(result)
            out["specs"].append(item)
        if "suites" in s:
            out["suites"] = [suite(c) for c in s["suites"]]
        return out

    return {
        "config": project(data["config"], "version shard"),
        "suites": [suite(s) for s in data["suites"]],
        "errors": [{"message": "run error"} for _ in data["errors"]],
    }


def test_digest():
    return digest(canonical({name: digest(lab.source(name)) for name in lab.TESTS}))


def plan_for(mode, artifact):
    slots = [
        dict(zip(("slot", "runner", "variant", "profile", "environment"), values), shard="1/1")
        for values in SLOTS
    ]
    required = []

    def add(case, slot, suite, cls, name, kind, scenario, subject, expect, points):
        required.append(
            {
                "case": case,
                "slot": slot,
                "suite": suite,
                "classname": cls,
                "name": name,
                "claim": {
                    "kind": kind,
                    "scenario": scenario,
                    "subject": subject,
                    "expect": expect,
                    "checkpoints": points,
                },
            }
        )

    for platform in ("wide", "phone"):
        add(
            "VIEW-7",
            platform,
            "screen.spec.cjs",
            "inventory",
            "keeps newest revision",
            "replay",
            "delayed response",
            "inventory after reconnect",
            "kept-current",
            ["initial", "reconnect", "late response", "settled"],
        )
    for case, test, kind, scenario, subject, expect, points in (
        (
            "POST-4",
            "test_recover",
            "recovery",
            "lost acknowledgement",
            "packaged service",
            "applied-once",
            ["reply lost after commit", "restart and retry", "one durable effect"],
        ),
        (
            "WORK-3",
            "test_workload",
            "benchmark",
            "equivalent workload",
            "three input rows",
            "eligible-to-measure",
            ["same workload", "known control", "candidate output"],
        ),
    ):
        add(
            case,
            "service",
            "pytest",
            "check_service.py",
            "check_service.py::" + test,
            kind,
            scenario,
            subject,
            expect,
            points,
        )
    add(
        "API-1",
        "clients",
        "contract.test.mjs",
        "compatibility",
        "strict v1 reads candidate",
        "api",
        "old reader and new payload",
        "strict-v1",
        "break-detected",
        ["passing control", "rejected payload"],
    )
    add(
        "API-2",
        "clients",
        "contract.test.mjs",
        "compatibility",
        "candidate reads v1",
        "api",
        "new reader and old payload",
        "tolerant-v2",
        "compatible",
        ["passing control", "accepted payload"],
    )
    return {
        "revision": {"broken": "r8", "fixed": "r9", "relapse": "r10"}[mode],
        "build": digest(artifact),
        "test_sha256": test_digest(),
        "run": "lab-" + mode,
        "generation": 1,
        "slots": slots,
        "required": required,
    }


def collect(mode):
    artifact = lab.package(mode)
    plan = plan_for(mode, artifact)
    files = {"sample.zip": artifact, "plan.json": encoded(plan)}
    plan_hash = digest(files["plan.json"])
    manifest = {
        "version": 2,
        "plan": "plan.json",
        "plan_sha256": plan_hash,
        "artifact": "sample.zip",
        "runs": [],
        "witnesses": [],
    }
    context = {field: plan[field] for field in CONTEXT}
    for slot in plan["slots"]:
        name = slot["slot"]
        before = perf_counter()
        with lab.sandbox() as root:
            p = lab.prepare(root, artifact)
            if name in ("wide", "phone"):
                observed = browser_report(lab.playwright_capture(p, name, broken=mode != "fixed"))
                receipts = [("VIEW-7", "view", "suites[0].suites[0].specs[0].tests[0].results[0]")]
            elif name == "service":
                observed = lab.pytest_capture(p)
                receipts = [
                    ("POST-4", "recovery", "sessions[0].events[0,1,2]"),
                    ("WORK-3", "eligibility", "sessions[0].events[3,4,5]"),
                ]
            else:
                observed = lab.vitest_capture(p)
                receipts = [("API-1", "strict", "rows[0]"), ("API-2", "reverse", "rows[1]")]
            for source in lab.TESTS:
                assert (p / source).read_bytes() == lab.source(source)
            file = name + ".json"
            files[file] = encoded(observed)
            run = {
                **context,
                **slot,
                "plan_sha256": plan_hash,
                "sha256": digest(files[file]),
                "state": "finished",
                "history": "full",
                "file": file,
            }
            manifest["runs"].append(run)
            for case, stem, locator in receipts:
                claim = next(
                    r["claim"] for r in plan["required"] if r["case"] == case and r["slot"] == name
                )
                witness = {
                    **context,
                    "slot": name,
                    "version": 1,
                    "case": case,
                    "variant": slot["variant"],
                    "attempt": 1,
                    "plan_sha256": plan_hash,
                    "report_sha256": run["sha256"],
                    "locator": locator,
                    **project(claim, "kind subject scenario"),
                    **lab.get_json(p, stem + ".json"),
                }
                receipt = f"{name}-{stem}.json"
                files[receipt] = encoded(witness)
                manifest["witnesses"].append({"file": receipt, "sha256": digest(files[receipt])})
        print(f"{mode}/{name} {perf_counter() - before:.2f}s", flush=True)
    files["manifest.json"] = encoded(manifest)
    return files


def disrupted(fixed, previous):
    """A duplicate upload, stale tested binary and no current phone result in one packet."""
    files = deepcopy(fixed)
    manifest = json.loads(files["manifest.json"])
    del files["phone-view.json"]
    manifest["witnesses"] = [w for w in manifest["witnesses"] if w["file"] != "phone-view.json"]
    duplicate = deepcopy(manifest["runs"][0])
    manifest["runs"].append(duplicate)
    phone = manifest["runs"][1]
    # Deliberately substitute a green observation with an older artifact label.
    # This is a synthetic delivery fault, not a claim to have executed the old archive.
    phone["build"] = digest(previous)
    files["manifest.json"] = encoded(manifest)
    return files


def write_new(files, target):
    target.mkdir(exist_ok=False, parents=True)
    for name, contents in files.items():
        with (target / name).open("xb") as stream:
            stream.write(contents)


def check_mode(mode, files):
    r = read(Files.memory(files)).review
    statuses = [c.status for c in r.checks]
    print(mode, r.status, statuses, [f.code for f in r.findings], flush=True)
    if mode == "fixed":
        if r.status != "complete":
            raise RuntimeError(
                str(r.findings)
                + str(
                    [
                        (c.required.key, c.status, c.claim)
                        for c in r.checks
                        if c.claim and c.claim.status != "supported"
                    ]
                )
            )
    elif mode == "disrupted":
        assert statuses[:2] == ["ambiguous", "stale"] and r.status == "review"
    else:
        assert statuses == ["passed", "failed"] + ["passed"] * 4 and r.status == "review"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New local directory for each capture")
    parser.add_argument("--mode", choices=("broken", "fixed", "relapse", "all"), default="all")
    opts = parser.parse_args()
    modes = ("fixed", "broken", "relapse") if opts.mode == "all" else (opts.mode,)
    for mode in modes:
        target = opts.output / mode
        if target.exists():
            raise FileExistsError(target)
        files = collect(mode)
        check_mode(mode, files)
        write_new(files, target)
        if mode == "fixed":
            difficult = disrupted(files, lab.package("broken"))
            check_mode("disrupted", difficult)
            write_new(difficult, opts.output / "disrupted")


if __name__ == "__main__":
    main()

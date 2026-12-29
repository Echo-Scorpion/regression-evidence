"""A fourth runner integration with no edits to matching, policy or other profiles."""

import argparse
from pathlib import Path

from regression_evidence.data import canonical, digest

from .capture import encoded, write_new
from .runners import ROOT, get_json, node, run, sandbox


def inputs(mode):
    folder = ROOT / "tools" / "node"
    files = {
        name: (folder / name).read_text(encoding="utf-8").encode("utf-8")
        for name in ("stock.test.mjs", "events.mjs", "store.mjs")
    }
    if mode == "fault":
        files["store.mjs"] = files["store.mjs"].replace(b"Math.max(current, incoming)", b"incoming")
    artifact = files["store.mjs"]
    slot = {
        "slot": "phone",
        "runner": "node",
        "profile": "node-25.2.1-events-1",
        "variant": "phone",
        "shard": "1/1",
        "environment": "node",
    }
    test_hash = digest(canonical({k: digest(v) for k, v in files.items() if k != "store.mjs"}))
    context = {
        "revision": "fixture-" + mode,
        "build": digest(artifact),
        "run": "node-" + mode,
        "generation": 1,
    }
    plan = {
        **context,
        "test_sha256": test_hash,
        "slots": [slot],
        "required": [
            {
                "case": "SHIP-1",
                "slot": "phone",
                "suite": "stock.test.mjs",
                "classname": "shipment",
                "name": "trace [phone]",
            }
        ],
    }
    plan_digest = digest(encoded(plan))
    with sandbox() as p:
        for name, data in files.items():
            (p / name).write_bytes(data)
        args = [
            node(),
            "--test",
            "--test-reporter=./events.mjs",
            "--test-reporter-destination=events.json",
        ]
        if mode == "filter":
            args += ["--test-name-pattern=unrelated"]
        run(p, [*args, "stock.test.mjs"], codes=(1,) if mode == "fault" else (0,))
        events = get_json(p, "events.json")
    if events["node"] != "25.2.1":
        raise RuntimeError("This lab requires Node 25.2.1.")
    manifest = {
        "version": 2,
        "plan": "plan.json",
        "plan_sha256": plan_digest,
        "artifact": "product.txt",
        "runs": [
            {
                **slot,
                **context,
                "plan_sha256": plan_digest,
                "file": "events.json",
                "sha256": digest(encoded(events)),
                "state": "finished",
                "history": "single",
            }
        ],
    }
    return {
        "manifest.json": encoded(manifest),
        "plan.json": encoded(plan),
        "events.json": encoded(events),
        "product.txt": artifact,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    target = parser.parse_args().output
    for mode in ("clean", "filter", "fault"):
        write_new(inputs(mode), target / mode)
        print(mode, "captured", flush=True)


if __name__ == "__main__":
    main()

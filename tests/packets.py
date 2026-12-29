"""Builders for independent CLI and release rules. These produce inputs only."""

import hashlib
import json
from copy import deepcopy

from regression_evidence.data import Files
from regression_evidence.packet import read


def encode(data):
    return json.dumps(data, ensure_ascii=True, sort_keys=True).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def slot(name="phone", runner="browser", profile="junit-1", shard="1/1"):
    return {
        "slot": name,
        "runner": runner,
        "variant": name,
        "profile": profile,
        "environment": "isolated",
        "shard": shard,
    }


def requirement(s, case="SCREEN-2", suite="drawing", classname="Sheet", name="trace"):
    return {"case": case, "slot": s["slot"], "suite": suite, "classname": classname, "name": name}


def xml(tag="", suite="drawing", classname="Sheet", name="trace"):
    return (
        f'<testsuite name="{suite}"><testcase name="{name}" classname="{classname}">'
        f"{tag}</testcase></testsuite>"
    ).encode()


class Inputs:
    def __init__(self, *slots):
        if not slots:
            slots = (slot(),)
        self.artifact = b"fixture 2"
        self.plan = {
            "revision": "r2",
            "build": sha(self.artifact),
            "run": "job-7",
            "generation": 1,
            "test_sha256": sha(b"test definition"),
            "slots": list(slots),
            "required": [requirement(s) for s in slots],
        }
        self.runs = []
        self.files = {}
        self.extra = {}

    def add(self, data=None, index=0, **updates):
        name = f"result-{len(self.runs) + 1}.data"
        raw = xml() if data is None else data if isinstance(data, bytes) else encode(data)
        self.files[name] = raw
        run = {
            **self.plan["slots"][index],
            **{k: self.plan[k] for k in ("revision", "build", "run", "generation")},
            "state": "finished",
            "history": "single",
            "file": name,
            "sha256": sha(raw),
            "plan_sha256": sha(encode(self.plan)),
            **updates,
        }
        self.runs.append(run)
        return run

    def contents(self):
        raw = encode(self.plan)
        manifest = {
            "version": 2,
            "plan": "plan.json",
            "plan_sha256": sha(raw),
            "runs": self.runs,
            "artifact": "app.bin",
            **self.extra,
        }
        return {
            "plan.json": raw,
            "manifest.json": encode(manifest),
            "app.bin": self.artifact,
            **self.files,
        }

    def read(self, **kwargs):
        return read(Files.memory(self.contents()), **kwargs)

    def review(self):
        return self.read().review

    def copy(self):
        return deepcopy(self)

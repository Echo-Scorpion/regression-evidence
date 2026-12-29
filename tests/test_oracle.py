"""An independently supplied 25-pattern answer key, expanded across 10 contexts.

No production model, parser or policy constructs this workload or its labels.
The single-letter history codes are expanded by table lookup only.
"""

import json
import unittest
from pathlib import Path
from xml.sax.saxutils import quoteattr

from regression_evidence.data import Files
from regression_evidence.packet import read

OUTCOMES = {"F": "failed", "P": "passed", "S": "skipped"}
OFFSETS = {"r": "runner", "v": "variant", "u": "suite", "c": "classname", "n": "name"}
TRACES = (Path(__file__).with_name("oracle.txt")).read_text().splitlines()
CONTEXTS = (
    ("pytest", "core", "lot", "Transfer", "balanced[red]"),
    ("playwright", "phone", "drawing", "Sheet", "stays current"),
    ("vitest", "tiny", "page", "Row", "shows & clears"),
    ("dotnet", "64-bit", "imports", "Book", "writes <cell>"),
    ("node", "wide", "drawing", "Sheet", "stays current"),
    ("rust", "debug", "ledger", "booking", "same::event"),
    ("runner.1", "east", "parts", "trace", "returns 'α'"),
    ("browser", "tablet", "history", "Snapshot", "opens #42"),
    ("PyTest", "quiet", "line", "Frame", "révision"),
    ("browser", "portable", "绘图", "订单", "保持最新"),
)


def packet(keys, trace):
    required = dict(zip(("runner", "variant", "suite", "classname", "name"), keys, strict=True))
    runs = []
    files = {}
    for n, act in enumerate(trace.split(), 1):
        if act == "-":
            continue
        row = required.copy()
        prefix = act[0] if act[0].islower() else ""
        if prefix in OFFSETS:
            row[OFFSETS[prefix]] += "-unrelated"
        outcome = act[len(prefix)]
        file = f"{n:02d} part.xml"
        runs.append(
            {
                "runner": row["runner"],
                "variant": row["variant"],
                "revision": "v8" if prefix == "o" else "v9",
                "attempt": int(act[len(prefix) + 1 :]),
                "file": file,
            }
        )
        child = {"F": "<error/>" if n % 2 else "<failure/>", "S": "<skipped/>", "P": ""}[outcome]
        text = (
            f"<testsuite name={quoteattr(row['suite'])}>"
            f"<testcase classname={quoteattr(row['classname'])} name={quoteattr(row['name'])}>"
            f"{child}</testcase></testsuite>"
        )
        if n % 2 == 0:
            text = "<testsuites>" + text + "</testsuites>"
        files[file] = text.encode("utf-8")
    manifest = {"revision": "v9", "required": [{"case": "F-1", **required}], "runs": runs}
    files["manifest.json"] = json.dumps(manifest, ensure_ascii=False).encode("utf-8")
    return files


class IndependentOracle(unittest.TestCase):
    def test_adverse_and_clean(self):
        stats = {"adverse": 0, "clean": 0, "false_clearances": 0, "false_holds": 0}
        self.assertEqual(len(set(TRACES)), 25)
        for context in CONTEXTS:
            for line in TRACES:
                trace, status, history = line.split(" | ")
                with self.subTest(context=context, trace=trace):
                    expected = {
                        "status": "complete" if status == "passed" else "review",
                        "checks": [
                            {
                                "case": "F-1",
                                "variant": context[1],
                                "status": status,
                                "history": [OUTCOMES[x] for x in history if x != "-"],
                            }
                        ],
                    }
                    actual = read(Files.memory(packet(context, trace))).review.as_dict()
                    if status == "passed":
                        stats["clean"] += 1
                        stats["false_holds"] += actual["status"] != "complete"
                    else:
                        stats["adverse"] += 1
                        stats["false_clearances"] += actual["status"] == "complete"
                    self.assertEqual(actual, expected)
        self.assertEqual(
            stats, {"adverse": 200, "clean": 50, "false_clearances": 0, "false_holds": 0}
        )


if __name__ == "__main__":
    unittest.main()

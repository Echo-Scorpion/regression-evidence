"""Render the fictional three-build experiment and static reports from the recorded packets."""

from __future__ import annotations

import argparse
import json
from html import escape
from pathlib import Path

from regression_evidence import inspect_packet
from regression_evidence.comparison import prove
from regression_evidence.report import STYLE, html_report

ROOT = Path(__file__).resolve().parents[1]
STEPS = ("broken", "fixed", "relapse")
CAPTIONS = ("Original defect", "Corrected build", "Defect reintroduced")


def walkthrough(root=ROOT):
    paths = [root / "demo" / name for name in (*STEPS, "disrupted")]
    packets = [inspect_packet(p) for p in paths]
    result = prove(
        *packets[:3],
        case="VIEW-7",
        variant="phone",
        checkpoint="late response",
        defect="stale-visible",
    )
    if result["status"] != "demonstrated":
        raise ValueError("The three-build proof no longer holds")
    if not {"duplicate-report", "stale-target", "missing-slot"} <= {
        f.code for f in packets[3].review.findings
    }:
        raise ValueError("Delivery faults were not detected")
    graphs = []
    cards = []
    for i, (step, title) in enumerate(zip(STEPS, CAPTIONS, strict=True)):
        row = packets[i].review.checks[1]
        data = json.loads(packets[i].files.contents["phone-view.json"])
        points = data["checkpoints"]
        values = [p["evidence"]["displayed"] for p in points]
        if [p["id"] for p in points][:3] != ["initial", "reconnect", "late response"]:
            raise ValueError("Unexpected checkpoint order")
        outcome = "ok" if row.status == "passed" else "bad"
        late = values[2]
        parts = []
        for j in range(3):
            element = values[j]
            css = outcome if j == 2 else ""
            parts.append(
                f'<span class="{css}">r{int(element["revision"])}<small>Qty {int(element["quantity"])}</small></span>'
            )
        graphs.append(f"""<a class="timeline" href="{step}.html">
        <strong>{escape(title)}<small>{escape(packets[i].review.revision)} · {escape(row.status)}</small></strong>
        {"".join(parts)}</a>""")
        cards.append(f"""<a class="step" href="{step}.html">
        <span>{escape(title)}<b class="{outcome}">{escape(row.status)}</b></span>
        <span>Phone after delay · revision {int(late["revision"])}, quantity {int(late["quantity"])}</span></a>""")
    claims = []
    for c in packets[1].review.checks:
        proof = c.claim
        if proof is None:
            raise ValueError("Missing demo claim")
        claims.append(f"""<div class="check">
         <div><strong>{escape(c.required.case)} · {escape(c.required.identity.variant)}</strong>
         <p class="muted">{escape(proof.scenario)} · {escape(proof.subject)}</p></div>
         <code>{escape(proof.observed)}</code></div>""")
    template = (ROOT / "tools" / "walkthrough.html").read_text(encoding="utf-8")
    return (
        template.replace("/*STYLE*/", STYLE)
        .replace("<!--GRAPHS-->", "".join(graphs))
        .replace("<!--CARDS-->", "".join(cards))
        .replace("<!--CLAIMS-->", "".join(claims))
        .replace("<!--HASH-->", result["test_sha256"])
    )


def pages():
    yield "index.html", walkthrough()
    for mode in (*STEPS, "disrupted"):
        yield mode + ".html", html_report(inspect_packet(ROOT / "demo" / mode)) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for filename, content in pages():
        output = ROOT / "demo" / filename
        if args.check:
            if output.read_text(encoding="utf-8") != content:
                raise SystemExit(f"{filename} is stale. Run python -m tools.walkthrough")
        else:
            output.write_text(content, encoding="utf-8", newline="\n")
        print(f"demo/{filename}")

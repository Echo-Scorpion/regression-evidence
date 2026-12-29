"""Local views of one decision. Never display runner log bodies."""

from __future__ import annotations

from collections import Counter
from html import escape

from . import __version__
from .model import Check, Observation
from .packet import Packet

ACTIONS = {
    "missing": "No matching execution evidence. Check selection and report delivery.",
    "not-run": "No execution recorded by the producer. Inspect selection or cancellation.",
    "stale": "Only other revisions or builds matched. Obtain evidence for this target.",
    "incomplete": "Resolve the incomplete execution or missing attempts.",
    "ambiguous": "Compare the original observations. Even identical duplicate passes need review.",
    "skipped": "The last attempt was skipped. Check why and rerun this variant externally.",
    "retried": "Review the preceding non-pass before relying on the final pass.",
    "failed": "Investigate the final failure on this target.",
    "passed": "All recorded attempts passed.",
}


def observation_line(o: Observation, excluded: bool = False) -> str:
    source = o.file + (f" · {o.locator}" if o.locator else "")
    return (
        ("Excluded · " if excluded else "")
        + f"{source} · attempt {o.attempt} · {o.outcome} · {o.revision}"
        + (f" · build {o.build}" if o.build else "")
        + (f" · {o.slot}" if o.slot else "")
        + (f" · {o.reason}" if o.reason else "")
    )


def evidence(check: Check) -> list[str]:
    return (
        [observation_line(o) for o in check.observations]
        + [observation_line(o, True) for o in check.excluded]
        + list(check.notes)
    )


def _context(packet: Packet) -> list[str]:
    plan = packet.plan
    if packet.version == 1:
        return []
    artifact = (
        "matched supplied bytes" if packet.context["artifact_verified"] else "reported digest only"
    )
    return [
        f"Run {plan['run']} · generation {plan['generation']} · artifact {artifact}",
        f"Verifier {__version__} · policy release-1 · plan {packet.context['plan_sha256']}",
        f"Test definitions {plan['test_sha256']}",
    ]


def _slot(packet: Packet, c: Check) -> str:
    if not c.required.slot:
        return ""
    s = next(s for s in packet.plan["slots"] if s["slot"] == c.required.slot)
    return f"Slot {s['slot']} · shard {s['shard']} · {s['environment']} · {s['profile']}"


def _claim(c: Check) -> list[str]:
    claim = c.claim
    if not claim:
        return []
    lines = [
        f"{claim.kind} · {claim.scenario} · {claim.subject}",
        f"Required {claim.expected} · observed {claim.observed or 'unknown'}",
    ]
    for label, items in (
        ("Verified", claim.verified),
        ("Failed", claim.failed),
        ("Outstanding", tuple(k for k in claim.outstanding if k not in claim.failed)),
        ("Source", claim.sources),
    ):
        if items:
            lines.append(f"{label} · " + ", ".join(items))
    return lines


def _stale_rows(c: Check) -> tuple[Observation, ...]:
    # A wrong slot can explain an inventory finding, but it cannot be the
    # evidence for this slot's stale build or revision.
    return tuple(o for o in c.excluded if o.slot == c.required.slot)


def decision_source(c: Check) -> str:
    """Locate the decisive file without conflating missing with confirmed nonexecution."""
    if c.status == "missing":
        return "no match"
    if c.status == "stale":
        return ", ".join(dict.fromkeys(o.file for o in _stale_rows(c)))
    if c.status == "retried":
        return next(o.file for o in c.observations if o.outcome != "passed")
    if c.status in ("ambiguous", "incomplete") and c.observations:
        return ", ".join(dict.fromkeys(o.file for o in c.observations))
    return c.observations[-1].file if c.observations else "manifest.json"


def brief_report(packet: Packet) -> str:
    """One triage line per requirement, preserving non-clean history and domain warnings."""
    r = packet.review
    lines = [f"{r.status.upper()} · {r.revision}" + (f" · build {r.build[:12]}" if r.build else "")]
    for c in r.checks:
        req = c.required
        line = f"{req.case} / {req.identity.variant} · {c.status} · {decision_source(c)}"
        if c.status == "stale":
            targets = dict.fromkeys((o.revision, o.build) for o in _stale_rows(c))
            line += " · observed " + ", ".join(
                revision
                + (f" / different build {build[:12]}" if build and build != r.build else "")
                for revision, build in targets
            )
        elif c.status == "ambiguous":
            counts = Counter(o.attempt for o in c.observations)
            for attempt, count in sorted(counts.items()):
                if count > 1:
                    line += f" · {count} records at attempt {attempt}"
        if len(c.history) > 1:
            line += " · " + " → ".join(c.history)
        if c.claim:
            line += f" · claim {c.claim.status}"
            if c.claim.observed:
                line += " · " + c.claim.observed
        lines.append(line)
    if r.findings:
        lines.append("Findings · " + ", ".join(sorted({i.code for i in r.findings})))
    return "\n".join(lines)


def text_report(packet: Packet) -> str:
    r = packet.review
    clean = sum(c.status == "passed" for c in r.checks)
    lines = [
        f"{r.status.upper()}  ·  revision {r.revision}"
        + (f"  ·  build {r.build}" if r.build else ""),
        f"{clean}/{len(r.checks)} clean executions  ·  {len(r.findings)} additional findings",
    ]
    lines.extend(_context(packet))
    for f in r.findings:
        lines.append(f"! {f.code}  {f.detail}")
    for c in r.checks:
        lines += [
            "",
            f"{c.status.upper()}  {c.required.case}  {c.required.identity.label()}",
            f"  {ACTIONS[c.status]}",
        ]
        if c.required.slot:
            lines.extend([f"  {_slot(packet, c)}", f"  Execution · {c.execution}"])
        lines.extend(f"  {event}" for event in evidence(c))
        if c.claim:
            lines.append(f"  Claim · {c.claim.status}")
            lines.extend(f"    {item}" for item in _claim(c))
    lines += ["", "Evidence only. Release authorization stays with the owner."]
    return "\n".join(lines)


STYLE = """
:root{font-family:ui-sans-serif,system-ui,"Segoe UI",sans-serif;color:#182f3c;background:#f3f5f5;
--ink:#112e3e;--muted:#456070;--hair:#d2dddf;--good:#006b58;--warn:#8c4700;--bad:#a02934}
*{box-sizing:border-box}body{margin:0;font-size:16px;line-height:1.55}
main{max-width:1060px;margin:auto;padding:34px clamp(16px,4vw,48px) 60px}
header{background:var(--ink);color:white;border-radius:14px;padding:clamp(20px,4vw,40px)}
aside,h2,summary,.mast,.badges{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.mast{justify-content:space-between;margin-bottom:24px;font-size:.9rem;font-weight:650}
.mast b:before{content:'✓';display:inline-grid;place-items:center;width:24px;height:24px;
background:var(--good);color:white;border-radius:7px;margin-right:9px}
small,.eyebrow{font-weight:650;font-size:.76rem;letter-spacing:.08em;text-transform:uppercase}
header .eyebrow{color:#afd9d3}h1,h2,h3,p{margin:0}
h1{font-size:clamp(1.95rem,4vw,2.9rem);letter-spacing:-.035em;line-height:1.14;margin:8px 0 16px}
h2{font-size:1.12rem;letter-spacing:-.015em;margin:28px 0 12px}
h3{font-size:1rem}header p{color:#d3e3e9}main,code{overflow-wrap:anywhere}
.badges{margin-top:23px;gap:16px 32px} .badges strong{font-size:1.5rem;color:white;margin-right:5px}
article,details,.panel{background:white;border:1px solid var(--hair);border-radius:10px;margin:10px 0;padding:17px 20px}
summary{cursor:pointer}summary:after{content:'+';font-size:1.2rem;margin-left:auto}
details[open]>summary:after{content:'−'}
summary:focus-visible,button:focus-visible,a:focus-visible,select:focus-visible{outline:3px solid #3781bc;outline-offset:4px}
code,pre{font-family:ui-monospace,Consolas,monospace;font-size:.86rem}code{font-weight:500}
aside{border-left:4px solid #bc6e25;background:#fff4df;color:#663700;padding:12px 15px;margin:8px 0}
.pill{display:inline-block;padding:3px 10px;background:#fcebd4;color:var(--warn);font-weight:700;
border-radius:5px;font-size:.80rem;text-transform:uppercase;letter-spacing:.025em}
.passed{background:#d9f2eb;color:var(--good)}.failed,.ambiguous{background:#ffe8e6;color:var(--bad)}
.title{font-weight:700}.muted,footer{color:var(--muted);font-size:.92rem}
.detail{border-top:1px solid var(--hair);padding-top:14px;margin-top:14px}
.detail p{margin:8px 0}.event{padding:8px 12px;background:#f4f7f8;margin-top:5px;border-radius:6px}
.claim{border-left:3px solid #bc6e25;padding:5px 16px;margin-top:14px;background:#fff8ec}
.claim.supported{border-color:var(--good);background:#eff8f5}
.claim p,.claim h3{margin:.35em 0}.claim h3{font-size:.93rem}
.provenance{display:grid;gap:8px;margin-top:14px;padding:14px 18px}
.provenance code{font-size:.82rem}.meta{color:#456070;margin-top:.5em;font-size:.88rem}
.file{display:grid;grid-template-columns:1fr 3fr;gap:16px;padding:10px 0;border-bottom:1px solid var(--hair)}
.file:last-child{border-bottom:0}.file code{min-width:0}
summary .focus{font-size:.92rem;font-weight:600;color:var(--ink);margin-left:auto}
summary .focus + span{margin-left:0}details>summary:after{margin-left:0}summary .title{flex-grow:1}
footer{margin-top:28px}footer p{margin:.5em 0}
@media(max-width:620px){.mast{gap:4px} main{padding-top:18px}summary code{flex-basis:100%}
article,details{padding:14px}.badges{gap:10px}.file{grid-template-columns:1fr;gap:2px}
summary .focus{margin-left:0}}
@media print{body,header,main,header p,header .eyebrow,.badges strong{color:#172d37;background:white}
main,header{padding:0}summary:after{display:none}details,article{break-inside:avoid}details>*{display:block}}
"""


def html_report(packet: Packet) -> str:
    r = packet.review
    count = len(r.checks)
    clean = sum(c.status == "passed" for c in r.checks)
    headline = "Review required" if r.status == "review" else "Evidence complete"
    build = " · Build " + escape(r.build[:12]) if r.build else ""
    supported = sum(bool(c.claim and c.claim.status == "supported") for c in r.checks)
    claims = sum(c.claim is not None for c in r.checks)
    claim_count = f"<p><strong>{supported}/{claims}</strong> supported claims</p>" if claims else ""
    page = [
        f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>{headline} · {escape(r.revision)} · Regression evidence</title><style>{STYLE}</style>
</head><body><main><div class="mast"><b>Regression evidence</b><span>Offline review</span></div>
<header><div class="eyebrow">Revision {escape(r.revision)}{build}</div><h1>{headline}</h1>
<p>Each result is checked against the required identity and target. The release decision stays with its owner.</p>
<div class="badges"><p><strong>{clean}/{count}</strong> clean executions</p>
{claim_count}<p><strong>{count - clean}</strong> outstanding executions</p>
<p><strong>{len(r.findings)}</strong> additional findings</p></div></header>"""
    ]
    if packet.version == 2:
        page.append("<div class='panel provenance'>")
        page.extend(f"<code>{escape(line)}</code>" for line in _context(packet)[:1])
        page.append(f"<code>Build SHA-256 · {escape(r.build)}</code></div>")
        if claims:
            page.append(
                "<p class='meta'>Read each observed claim before acting. A successful detection test may confirm a defect.</p>"
            )
    if r.findings:
        page.append("<h2>Packet and behavioral findings</h2>")
        for item in r.findings:
            page.append(f"<aside><b>{escape(item.code)}</b> {escape(item.detail)}</aside>")
    for title, passed in [("Needs investigation", False), ("Supported checks", True)]:
        group = [
            c
            for c in r.checks
            if (c.status == "passed" and (c.claim is None or c.claim.status == "supported"))
            == passed
        ]
        if not group:
            continue
        page.append(f"<h2>{title} · {len(group)}</h2>")
        for c in group:
            req = c.required
            outcome = escape(c.claim.observed or "claim unresolved") if c.claim else ""
            page.append(f"""<details open><summary><span class="pill {escape(c.status)}">{escape(c.status)}</span>
<span class="title">{escape(req.case)} · {escape(req.identity.variant)}</span>
<code>{escape(req.identity.runner)}</code><span class="focus">{outcome}</span></summary><div class="detail">
<code>{escape(req.identity.label())}</code><p class="meta">{escape(_slot(packet, c))}</p>
<p>{escape(ACTIONS[c.status])} <span class="muted">Execution · {escape(c.execution)}</span></p>""")
            page.extend(
                f'<div class="event"><code>{escape(line)}</code></div>' for line in evidence(c)
            )
            if c.claim:
                page.append(
                    f"<div class='claim {escape(c.claim.status)}'><h3>Claim · {escape(c.claim.status)}</h3>"
                )
                page.extend(f"<p>{escape(line)}</p>" for line in _claim(c))
                page.append("</div>")
            page.append("</div></details>")
    page.append(
        "<h2>Reproduction record</h2><article><p class='muted'>SHA-256 of each referenced file</p>"
    )
    page.extend(
        f"<p class='event'><code>{escape(line)}</code></p>" for line in _context(packet)[1:]
    )
    if packet.version == 1:
        page.append(f"<p class='event'>Verifier {__version__} · policy spec-1</p>")
    for file, h in packet.details()["digests"].items():
        page.append(f"<div class='file'><b>{escape(file)}</b><code>{h}</code></div>")
    page.append(
        "</article><footer>Evidence only. Release authorization stays with the owner.</footer></main></body></html>"
    )
    return "".join(page)

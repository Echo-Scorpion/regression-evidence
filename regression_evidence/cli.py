"""Command line interface. Findings are data. Structural errors are command failures."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from . import __version__
from .bundle import from_bundle, write_bundle
from .comparison import history, prove
from .data import artifact_digest
from .model import EvidenceError
from .packet import Packet, inspect_packet
from .report import brief_report, html_report, text_report


def _json(data: dict) -> str:
    return json.dumps(
        data, ensure_ascii=True, separators=(",", ":"), sort_keys=True, allow_nan=False
    )


def render(packet: Packet, mode: str) -> str:
    if mode == "brief":
        return brief_report(packet)
    if mode == "html":
        return html_report(packet)
    if mode == "text":
        return text_report(packet)
    return _json(packet.details() if mode == "json" else packet.compact())


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(
        prog="regression-evidence",
        description="Inspect local test evidence. A bare packet directory returns compact JSON.",
    )
    top.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = top.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("check", "Compact JSON for a packet"),
        ("explain", "Inspect source locations, claims and decisions"),
        ("seal", "Write a new, self-contained local evidence file"),
        ("replay", "Re-evaluate a sealed packet in memory"),
        ("artifact", "Check a separately supplied local binary against a plan"),
    ):
        cmd = commands.add_parser(name, help=help_text)
        cmd.add_argument("source", metavar="bundle" if name == "replay" else "directory")
        cmd.add_argument(
            "--expect-plan", metavar="SHA256", help="Independently recorded plan digest"
        )
        if name in ("explain", "replay"):
            cmd.add_argument(
                "--format", choices=["text", "brief", "json", "html", "compact"], default="text"
            )
        else:
            cmd.set_defaults(format="compact")
        if name == "seal":
            cmd.add_argument("output", help="New path outside the input directory")
        if name == "artifact":
            cmd.add_argument("binary")
        if name == "replay":
            cmd.add_argument(
                "--expect", metavar="SHA256", help="Independently recorded file digest"
            )
    hist = commands.add_parser("history", help="Compare packet directories from oldest to newest")
    hist.add_argument("directories", nargs="+")
    proof = commands.add_parser(
        "prove", help="Compare a fault, correction and controlled reintroduction"
    )
    for step in ("before", "fixed", "relapse"):
        proof.add_argument(step)
    for field in ("case", "variant", "checkpoint", "defect"):
        proof.add_argument("--" + field, required=True)
    return top


def execute(args: argparse.Namespace) -> str:
    if args.command == "history":
        return _json(history([inspect_packet(d) for d in args.directories]))
    if args.command == "prove":
        return _json(
            prove(
                inspect_packet(args.before),
                inspect_packet(args.fixed),
                inspect_packet(args.relapse),
                case=args.case,
                variant=args.variant,
                checkpoint=args.checkpoint,
                defect=args.defect,
            )
        )
    if args.command == "seal":
        checksum = write_bundle(args.source, args.output, expected_plan=args.expect_plan)
        return _json({"sha256": checksum})
    packet = (
        from_bundle(args.source, expected=args.expect)
        if args.command == "replay"
        else inspect_packet(args.source)
    )
    packet.verify_plan(args.expect_plan)
    if args.command == "artifact":
        if packet.version != 2:
            raise EvidenceError("Artifact verification requires a version 2 packet")
        actual = artifact_digest(args.binary)
        return _json(
            {
                "status": "matched" if packet.review.build == actual else "mismatch",
                "expected": packet.review.build,
                "actual": actual,
                "packet": packet.review.status,
            }
        )
    return render(packet, args.format)


def main(argv: Sequence[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if (len(raw) == 1 and not raw[0].startswith("-")) or raw[:1] == ["--"]:
        raw.insert(0, "check")
    args = parser().parse_args(raw)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="strict")
    try:
        print(execute(args))
        return 0
    except (EvidenceError, OSError, RecursionError) as e:
        print(f"regression-evidence: {e}", file=sys.stderr)
        return 2

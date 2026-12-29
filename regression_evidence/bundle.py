"""Portable read-only replay. Checksums establish byte consistency, not authorship."""

from __future__ import annotations

import base64
from pathlib import Path

from . import __version__
from .data import (
    MAX_FILES,
    MAX_TOTAL,
    Files,
    canonical,
    decode,
    digest,
    filename,
    local_path,
    obj,
    regular_file,
)
from .model import EvidenceError, number
from .packet import Packet, inspect_packet, read
from .plan import sha256

MAX_BUNDLE = MAX_TOTAL * 4 // 3 + 4 * 1024 * 1024


def _check(packet: Packet) -> str:
    return digest(canonical(packet.details()))


def seal(packet: Packet, *, adapters=None) -> bytes:
    """Capture all and only the original referenced bytes, plus a reproducible decision."""
    snapshot = dict(packet.files.contents)
    verified = read(Files.memory(snapshot), adapters=adapters)
    decision = _check(verified)
    if _check(packet) != decision or verified.files.contents != snapshot:
        raise EvidenceError("Packet changed before sealing")
    payload = {
        "version": 1,
        "verifier": __version__,
        "policy": verified.details()["policy"],
        "files": {k: base64.b64encode(v).decode("ascii") for k, v in snapshot.items()},
        "decision_sha256": decision,
    }
    return canonical({"payload": payload, "sha256": digest(canonical(payload))}) + b"\n"


def replay(raw: bytes, *, expected: str | None = None, adapters=None) -> Packet:
    """Verify the optional independently retained SHA-256, then replay without extracting files."""
    if len(raw) > MAX_BUNDLE:
        raise EvidenceError("Bundle size limit exceeded")
    if expected is not None and digest(raw) != sha256(expected, "external digest"):
        raise EvidenceError("Bundle differs from external digest")
    wrapper = obj(decode(raw, "bundle"), "bundle", "payload sha256", "")
    payload = obj(
        wrapper["payload"], "payload", "version verifier policy files decision_sha256", ""
    )
    if sha256(wrapper["sha256"], "bundle sha256") != digest(canonical(payload)):
        raise EvidenceError("Bundle integrity check failed")
    if number(payload["version"], "bundle version") != 1 or payload["verifier"] != __version__:
        raise EvidenceError(
            f"Replay requires the original verifier version {payload['verifier']!r}"
        )
    files = obj(payload["files"], "files")
    if len(files) > MAX_FILES:
        raise EvidenceError("Bundle file limit exceeded")
    items = {}
    for name, value in files.items():
        filename(name)
        try:
            if not isinstance(value, str):
                raise ValueError()
            items[name] = base64.b64decode(value, validate=True)
        except ValueError as e:
            raise EvidenceError(f"{name}: invalid bundle encoding") from e
    packet = read(Files.memory(items), adapters=adapters)
    if set(items) != set(packet.files.contents):
        raise EvidenceError("Unreferenced files in bundle")
    if payload["policy"] != packet.details()["policy"] or sha256(
        payload["decision_sha256"], "decision digest"
    ) != _check(packet):
        raise EvidenceError("Decision or policy changed during replay")
    return packet


def from_bundle(path: Path | str, *, expected: str | None = None, adapters=None) -> Packet:
    return replay(regular_file(local_path(path), MAX_BUNDLE), expected=expected, adapters=adapters)


def write_bundle(
    source: Path | str, destination: Path | str, *, adapters=None, expected_plan: str | None = None
) -> str:
    path = local_path(destination)
    root = local_path(source)
    if path.resolve().is_relative_to(root.resolve()):
        raise EvidenceError("Choose an output outside the source packet")
    filename(path.name)
    packet = inspect_packet(source, adapters=adapters)
    packet.verify_plan(expected_plan)
    raw = seal(packet, adapters=adapters)
    with path.open("xb") as output:
        output.write(raw)
    return digest(raw)

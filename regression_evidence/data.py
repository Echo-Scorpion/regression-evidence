"""Strict data decoding and bounded, flat packet access."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import stat
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from .model import EvidenceError, token

MAX_FILE = 32 * 1024 * 1024
MAX_TOTAL = 96 * 1024 * 1024
MAX_FILES = 1024


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, allow_nan=False, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("ascii")


def _unique(items: list[tuple[str, Any]]) -> dict[str, Any]:
    found = {}
    for key, value in items:
        if key in found:
            raise EvidenceError(f"Duplicate JSON field {key!r}")
        found[key] = value
    return found


def _float(s: str) -> float:
    v = float(s)
    if not math.isfinite(v):
        raise EvidenceError("Non-finite JSON number")
    return v


def decode(raw: bytes, filename: str) -> Any:
    try:
        return json.loads(
            raw.decode("utf-8-sig"),
            object_pairs_hook=_unique,
            parse_constant=_float,
            parse_float=_float,
        )
    except (ValueError, RecursionError) as e:
        raise EvidenceError(f"{filename}: invalid UTF-8 JSON ({e})") from e


def obj(value: Any, label: str, required: str = "", optional: str | None = None) -> dict:
    if not isinstance(value, dict):
        raise EvidenceError(f"{label} must be an object")
    keys = set(required.split())
    if missing := keys.difference(value):
        raise EvidenceError(f"{label} needs {', '.join(sorted(missing))}")
    if optional is not None:
        if unknown := value.keys() - keys - set(optional.split()):
            raise EvidenceError(f"{label} contains unsupported fields {sorted(unknown)!r}")
    return value


def array(value: Any, label: str, *, nonempty: bool = False) -> list:
    if not isinstance(value, list) or (nonempty and not value):
        prefix = "a nonempty" if nonempty else "an"
        raise EvidenceError(f"{label} must be {prefix} array")
    return value


def filename(name: str) -> str:
    token(name, "filename")
    if (
        len(name) > 240
        or name in {".", ".."}
        or name.endswith((".", " "))
        or any(c in name for c in '\\/:*?"<>|')
        or getattr(os.path, "isreserved", lambda _: False)(name)
        or name.split(".")[0].upper()
        in {"CON", "PRN", "AUX", "NUL", *(f"{s}{n}" for s in ("COM", "LPT") for n in range(1, 10))}
    ):
        raise EvidenceError(f"Expected an ordinary local filename, got {name!r}")
    return name


def _linked(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def local_path(path: Path | str) -> Path:
    """Reject URL schemes, UNC names and device paths before querying the filesystem."""
    raw = os.fspath(path)
    if not isinstance(raw, str) or not raw or "\0" in raw:
        raise EvidenceError("Expected a nonempty local path")
    normalized = raw.replace("\\", "/")
    if normalized.startswith("//") or re.match(r"^[A-Za-z][A-Za-z0-9+.-]+:", normalized):
        raise EvidenceError("Only local paths are supported")
    return Path(path)


def artifact_digest(path: Path | str) -> str:
    """Stream a separately supplied local artifact without importing or opening it as code."""
    file = local_path(path)
    before = file.lstat()
    if _linked(before) or not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise EvidenceError("Expected an ordinary local artifact without links")
    with file.open("rb") as stream:
        start = os.fstat(stream.fileno())
        if not os.path.samestat(before, start):
            raise EvidenceError("Artifact changed before reading")
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
        after = os.fstat(stream.fileno())
    if before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
        raise EvidenceError("Artifact changed during reading")
    return actual


def regular_file(path: Path, limit: int = MAX_FILE) -> bytes:
    """Reject links and check the opened file still matches the inspected directory entry."""
    try:
        before = path.lstat()
        if _linked(before) or not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise EvidenceError(f"{path.name}: expected a regular file without links")
        if before.st_size > limit:
            raise EvidenceError(f"{path.name}: size limit exceeded")
        with path.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            if not os.path.samestat(before, opened) or before.st_mtime_ns != opened.st_mtime_ns:
                raise EvidenceError(f"{path.name}: file changed before reading")
            raw = stream.read(before.st_size + 1)
            after = os.fstat(stream.fileno())
        if (
            len(raw) > limit
            or len(raw) != before.st_size
            or after.st_mtime_ns != before.st_mtime_ns
        ):
            raise EvidenceError(f"{path.name}: file changed during reading")
        return raw
    except OSError as e:
        raise EvidenceError(f"{path.name}: unreadable local file ({e.strerror})") from e


class Files:
    """Read each input once. Only referenced bytes enter the captured packet."""

    def __init__(self, reader: Callable[[str], bytes]):
        self._read = reader
        self.contents: dict[str, bytes] = {}
        self._names: set[str] = set()
        self.total = 0

    @classmethod
    def directory(cls, directory: Path | str) -> Files:
        p = local_path(directory)
        try:
            info = p.lstat()
        except OSError as e:
            raise EvidenceError("Packet directory is unavailable") from e
        if _linked(info) or not stat.S_ISDIR(info.st_mode):
            raise EvidenceError("Expected a packet directory without links")
        return cls(lambda name: regular_file(p / name))

    @classmethod
    def memory(cls, items: Mapping[str, bytes]) -> Files:
        def read(name: str) -> bytes:
            if name not in items:
                raise EvidenceError(f"{name}: missing from packet")
            return items[name]

        return cls(read)

    def read(self, name: str) -> bytes:
        name = filename(name)
        if name not in self.contents:
            if name.casefold() in self._names:
                raise EvidenceError(f"Conflicting filenames for {name!r}")
            if len(self.contents) >= MAX_FILES:
                raise EvidenceError("Packet file count limit exceeded")
            raw = self._read(name)
            if (
                not isinstance(raw, bytes)
                or len(raw) > MAX_FILE
                or self.total + len(raw) > MAX_TOTAL
            ):
                raise EvidenceError(f"{name}: packet size or data type is invalid")
            self.contents[name] = raw
            self._names.add(name.casefold())
            self.total += len(raw)
        return self.contents[name]

    def json(self, name: str) -> Any:
        return decode(self.read(name), name)

"""The small JUnit profile described in SPEC.md. Unknown status encodings are unsafe."""

from __future__ import annotations

import re
from collections.abc import Iterator
from xml.etree import ElementTree as ET

from .model import EvidenceError, Identity, Observation


def junit(
    raw: bytes,
    *,
    runner: str,
    variant: str,
    revision: str,
    attempt: int,
    file: str,
    build: str = "",
    slot: str = "",
) -> Iterator[Observation]:
    try:
        text = raw.decode("utf-8-sig")
        if "\x00" in text or re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.I):
            raise EvidenceError(f"{file}: XML declarations of entities or DTDs are prohibited")
        root = ET.fromstring(text)
    except (UnicodeError, ET.ParseError) as e:
        raise EvidenceError(f"{file}: invalid UTF-8 XML ({e})") from e
    if root.tag not in ("testsuite", "testsuites"):
        raise EvidenceError(f"{file}: expected testsuite or testsuites")
    if (root.text or "").strip() or "status" in root.attrib:
        raise EvidenceError(f"{file}: unsupported suite text or state")
    suites = [root] if root.tag == "testsuite" else list(root)
    for i, suite in enumerate(suites, 1):
        if (suite.text or "").strip() or (suite.tail or "").strip() or "status" in suite.attrib:
            raise EvidenceError(f"{file}: unsupported suite text or state")
        if suite.tag != "testsuite" or not suite.get("name"):
            raise EvidenceError(f"{file}: expected a named direct testsuite")
        for j, row in enumerate(suite, 1):
            where = f"suite[{i}]/child[{j}]"
            if row.tag != "testcase" or not row.get("classname") or not row.get("name"):
                raise EvidenceError(f"{file} {where}: expected a named testcase with classname")
            if (
                set(row.attrib) - {"classname", "name", "time", "file", "line", "assertions"}
                or (row.text or "").strip()
                or (row.tail or "").strip()
                or any(
                    c.tag not in {"failure", "error", "skipped"} or len(c) or (c.tail or "").strip()
                    for c in row
                )
            ):
                raise EvidenceError(
                    f"{file} {where}: unsupported testcase data, select a matching producer"
                )
            outcome = (
                "failed"
                if row.find("failure") is not None or row.find("error") is not None
                else "skipped"
                if row.find("skipped") is not None
                else "passed"
            )
            yield Observation(
                Identity(
                    runner,
                    variant,
                    suite.attrib["name"],
                    row.attrib["classname"],
                    row.attrib["name"],
                ),
                revision,
                attempt,
                outcome,
                file,
                where,
                build,
                slot,
            )

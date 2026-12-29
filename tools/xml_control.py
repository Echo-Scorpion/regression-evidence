"""Compare the same fictional pytest session through XML and through event hooks."""

from __future__ import annotations

import argparse
from pathlib import Path
from xml.etree import ElementTree as ET

from . import runners as lab
from .capture import encoded, write_new


def collect():
    with lab.sandbox() as root:
        p = lab.prepare(root, lab.package("fixed"))
        events = lab.pytest_capture(p)
        wrapper = ET.parse(p / "service.xml").getroot()
        for suite in wrapper:
            for key in ("hostname", "timestamp", "time"):
                suite.attrib.pop(key, None)
            for row in suite:
                row.attrib.pop("time", None)
                for marker in row:
                    marker.text = None
                    marker.attrib.clear()
        ET.indent(wrapper)
        xml = ET.tostring(wrapper, encoding="utf-8") + b"\n"
        return {"pytest.xml": xml, "events.json": encoded(events)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    dest = parser.parse_args().destination
    if dest.exists():
        raise FileExistsError(dest)
    write_new(collect(), dest)
    print("Saved the paired pytest capture without log text, hostname or timings")

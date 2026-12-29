"""An actual expected-failure marker disappears in pytest's small XML result."""

import unittest
from pathlib import Path

from regression_evidence.adapters import Source, registry

HERE = Path(__file__).parent / "fixtures" / "paired"


class PairedPytest(unittest.TestCase):
    def test_xml_preserves_the_skip_but_cannot_identify_an_unexpected_success(self):
        labels = {}
        for profile, file in (("junit-1", "pytest.xml"), ("pytest-9.0.2-events-1", "events.json")):
            src = Source(file, "pytest", "packaged", "1/1", "python", "r9", "control")
            rows = registry()[profile].extract((HERE / file).read_bytes(), src).rows
            self.assertEqual(len(rows), 7)
            labels[profile] = {row.name.split("::")[-1]: row.outcome for row in rows}
        xml, events = labels.values()
        self.assertEqual(xml.keys(), events.keys())
        for name, status in (
            ("test_parameter[phone]", "skipped"),
            ("test_parameter[wide]", "passed"),
            ("test_expected", "skipped"),
        ):
            self.assertEqual((xml[name], events[name]), (status, status))
        self.assertEqual(xml["test_unexpected_success"], "passed")
        self.assertEqual(events["test_unexpected_success"], "incomplete")
        self.assertEqual(sum(xml[name] != events[name] for name in xml), 1)

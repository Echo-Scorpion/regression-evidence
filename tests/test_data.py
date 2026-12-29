"""Exercise only fictional inputs. File metadata is mocked where a path is intentionally invalid."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from regression_evidence import EvidenceError, inspect_packet
from regression_evidence.bundle import from_bundle, write_bundle
from regression_evidence.data import Files, artifact_digest, decode
from regression_evidence.packet import read
from tests.packets import Inputs


class OfflineBoundary(unittest.TestCase):
    def test_nonlocal_paths_rejected_before_any_io(self):
        with (
            patch.object(Path, "lstat", side_effect=AssertionError("unexpected access")),
            patch.object(Path, "resolve", side_effect=AssertionError("unexpected resolution")),
        ):
            for unsafe in (
                "//example.invalid/share/packet",
                r"\\example.invalid\share\packet",
                "https://example.invalid/reports",
                "file://example.invalid/sample",
            ):
                for fn in (inspect_packet, from_bundle, artifact_digest):
                    with (
                        self.subTest(path=unsafe, fn=fn.__name__),
                        self.assertRaises(EvidenceError),
                    ):
                        fn(unsafe)
                with self.assertRaises(EvidenceError):
                    write_bundle("source", unsafe)

    def test_unreferenced_files_ignored_and_input_limits_enforced(self):
        p = Inputs()
        p.add()
        data = p.contents()
        data["leftover.xml"] = b"not XML"
        self.assertNotIn("leftover.xml", read(Files.memory(data)).files.contents)
        for limit in ("MAX_FILE", "MAX_TOTAL", "MAX_FILES"):
            with patch("regression_evidence.data." + limit, 1), self.assertRaises(EvidenceError):
                read(Files.memory(data))
        with self.assertRaises(EvidenceError):
            Files.memory({"invalid": None}).read("invalid")

    def test_case_collisions_uncertain_encoding_and_nonlocal_references(self):
        source = Files.memory({"a.xml": b"x", "A.xml": b"y"})
        source.read("a.xml")
        with self.assertRaises(EvidenceError):
            source.read("A.xml")
        for name in (
            "..",
            "NUL.txt",
            "dir/file.xml",
            "file.xml ",
            "file.xml:alternate",
            "a*",
            "\\\\share",
        ):
            with self.assertRaises(EvidenceError):
                Files.memory({name: b"<testsuites/>"}).read(name)
        for invalid in (b"\xff", b'{"n":Infinity}', b'{"n":1,"n":2}', b"[NaN]"):
            with self.assertRaises(EvidenceError):
                decode(invalid, "example.json")

    def test_single_read_uses_captured_bytes(self):
        p = Inputs()
        p.add()
        files = p.contents()
        source = Files.memory(files)
        result = read(source)
        before = result.details()
        files["result-1.data"] = b"new"
        self.assertEqual(result.details(), before)
        self.assertEqual(source.read("result-1.data"), p.files["result-1.data"])

    def test_file_references_are_not_directories(self):
        with TemporaryDirectory() as directory:
            p = Path(directory)
            (p / "manifest.json").mkdir()
            with self.assertRaises(EvidenceError):
                inspect_packet(p)
            with self.assertRaises(EvidenceError):
                artifact_digest(p)

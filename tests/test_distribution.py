"""Packaging contracts that run from a checkout or an unpacked source archive."""

import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from regression_evidence import __version__
from tools import distribution, runners

ROOT = Path(__file__).resolve().parents[1]
CONFIG = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


class PublicDistribution(unittest.TestCase):
    def test_build_lock_matches_backend(self):
        lock = (ROOT / "ci/build-requirements.txt").read_text(encoding="ascii")
        entries = [line for line in lock.splitlines() if line and not line.startswith("#")]
        self.assertEqual(CONFIG["build-system"]["requires"], [x.split()[0] for x in entries])
        self.assertRegex(entries[0], r" --hash=sha256:[0-9a-f]{64}$")

    def test_runtime_and_package_agree(self):
        project = CONFIG["project"]
        self.assertEqual(project["version"], __version__)
        self.assertEqual(project["dependencies"], [])
        self.assertEqual(project["scripts"]["regression-evidence"], "regression_evidence.cli:main")

    def test_license_and_attribution_ship_with_source(self):
        project = CONFIG["project"]
        self.assertEqual(project["license"], "Apache-2.0")
        self.assertEqual(set(project["license-files"]), {"LICENSE", "NOTICE", "THIRD_PARTY.md"})
        paths = distribution.source_files()
        for name in project["license-files"]:
            self.assertIn(name, paths)
            self.assertTrue((ROOT / name).is_file())

    def test_manifest_accepts_only_literal_local_names(self):
        for entry in ("graft docs", "include *.md", "include ../outside", "include /outside"):
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                distribution.parse_manifest("global-exclude *\n" + entry)

    def test_automatic_discovery_or_duplicate_entries_are_rejected(self):
        for data in ("include a", "global-exclude *\ninclude a\ninclude a"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                distribution.parse_manifest(data)

    def test_zip_matches_original_even_with_unix_headers_by_default(self):
        original = runners.ZipInfo

        def unix_entry(name):
            entry = original(name)
            entry.create_system = 3
            return entry

        with patch.object(runners, "ZipInfo", side_effect=unix_entry):
            self.assertEqual(
                runners.package("fixed"), (ROOT / "demo/fixed/sample.zip").read_bytes()
            )

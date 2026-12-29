"""Keep runnable examples and internal links honest in a release source archive."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from regression_evidence.adapters import registry
from regression_evidence.data import digest
from tests.packets import Inputs, slot
from tools.walkthrough import pages

ROOT = Path(__file__).resolve().parents[1]


class ReaderDocumentation(unittest.TestCase):
    def test_readme_example_matches_the_cli(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        args = ["app.py", "explain", "examples/01-skipped-phone", "--format", "brief"]
        self.assertIn("python " + " ".join(args), readme)
        result = subprocess.run(
            [sys.executable, "-B", *args], cwd=ROOT, capture_output=True, timeout=30, check=True
        )
        self.assertEqual(result.stderr, b"")
        output = result.stdout.decode().replace("\r\n", "\n")
        self.assertIn("```text\n" + output + "```", readme)

    def test_walkthrough_links_resolve_locally(self):
        base = ROOT / "demo"
        links = re.findall(r'href="([^"]+)"', (base / "index.html").read_text(encoding="utf-8"))
        self.assertIn("disrupted.html", links)
        for href in links:
            self.assertTrue((base / href).resolve().is_relative_to(base))
            self.assertTrue((base / href).is_file(), href)

    def test_local_references_are_present(self):
        docs = [
            ROOT / "README.md",
            ROOT / "SPEC.md",
            ROOT / "CONTRIBUTING.md",
            ROOT / "SECURITY.md",
            ROOT / "CODE_OF_CONDUCT.md",
            ROOT / "THIRD_PARTY.md",
            *(ROOT / "docs").glob("*.md"),
        ]
        for doc in docs:
            text = doc.read_text(encoding="utf-8")
            for href in re.findall(r"\]\(([^)]+)\)", text):
                if href.startswith(("https://", "http://")):
                    continue
                item, _, heading = href.partition("#")
                linked = (doc.parent / item).resolve() if item else doc.resolve()
                with self.subTest(doc=doc.name, href=href):
                    self.assertTrue(linked.is_relative_to(ROOT))
                    self.assertTrue(linked.exists())
                    if heading:
                        titles = re.findall(r"^#+ (.+?)$", linked.read_text(encoding="utf-8"), re.M)
                        self.assertIn(heading, {t.lower().replace(" ", "-") for t in titles})

    def test_registered_profiles_are_documented(self):
        guide = (ROOT / "docs" / "profiles.md").read_text(encoding="utf-8")
        for name in registry():
            self.assertIn("\x60" + name + "\x60", guide)

    def test_saved_html_is_the_current_reader_output(self):
        for name, body in pages():
            actual = (ROOT / "demo" / name).read_text(encoding="utf-8")
            self.assertEqual(digest(body.encode()), digest(actual.encode()), name)

    def test_python_snippets_in_clean_directory(self):
        # Run only the Python snippets in the trusted, project-authored usage guide.
        text = (ROOT / "docs" / "usage.md").read_text(encoding="utf-8")
        snippets = re.findall(r"^\x60\x60\x60python\n(.*?)^\x60\x60\x60", text, re.M | re.S)
        self.assertEqual(len(snippets), 3)
        with TemporaryDirectory(prefix="reader guide ") as temp:
            p = Path(temp)
            shutil.copytree(ROOT / "demo" / "disrupted", p / "demo" / "disrupted")
            custom = Inputs(slot("lab", "meter", "meter-1"))
            custom.plan["required"][0].update(suite="meter", classname="reading", name="current")
            custom.add(b"ok")
            (p / "lab").mkdir()
            for name, raw in custom.contents().items():
                (p / "lab" / name).write_bytes(raw)
            code = "\n".join(snippets) + "\nassert read_packet('lab').review.status == 'complete'\n"
            result = subprocess.run(
                [sys.executable, "-B", "-c", code],
                cwd=p,
                capture_output=True,
                timeout=60,
                env={**os.environ, "PYTHONPATH": str(ROOT), "PYTHONOPTIMIZE": "0"},
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace")[:600])
            self.assertIn("missing-slot", (p / "review.html").read_text(encoding="utf-8"))

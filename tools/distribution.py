"""Stage an allow-listed source copy, build locally, then test without source imports."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tarfile
import zipfile
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from .ci import MATRIX, ROOT, command, interpreters

LICENSE_FILES = ("LICENSE", "NOTICE", "THIRD_PARTY.md")


def parse_manifest(text: str) -> set[str]:
    """Only accept a reset followed by explicit relative filenames."""
    rules = [s for s in text.splitlines() if s and not s.startswith("#")]
    if len(rules) < 2 or rules[0] != "global-exclude *":
        raise ValueError("Reset automatic discovery before listing source files")
    result = set()
    for rule in rules[1:]:
        match = re.fullmatch(r"include ([A-Za-z0-9_./-]+)", rule)
        if not match or {"", ".", ".."}.intersection(match[1].split("/")) or match[1] in result:
            raise ValueError(f"Expected one unique literal source path in {rule!r}")
        result.add(match[1])
    return result


def source_files() -> set[str]:
    return parse_manifest((ROOT / "MANIFEST.in").read_text(encoding="utf-8"))


def _stage(dest: Path) -> None:
    for name in sorted(source_files()):
        src = ROOT / name
        if not src.is_file() or src.resolve() != src:
            raise RuntimeError("Expected a file in this project's source tree")
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)


def _check_sdist(unpacked: Path, source: Path) -> None:
    expected = source_files()
    generated = {"PKG-INFO", "setup.cfg"} | {
        "regression_evidence.egg-info/" + name
        for name in (
            "PKG-INFO",
            "SOURCES.txt",
            "dependency_links.txt",
            "entry_points.txt",
            "top_level.txt",
        )
    }
    actual = {f.relative_to(unpacked).as_posix() for f in unpacked.rglob("*") if f.is_file()}
    if extra := actual - expected - generated:
        raise RuntimeError(f"Unexpected source archive files: {sorted(extra)}")
    for name in expected:
        if name not in actual or (unpacked / name).read_bytes() != (source / name).read_bytes():
            raise RuntimeError(f"Missing or changed source archive file: {name}")


def _build(folder: Path, output: Path, kind: str) -> Path:
    output.mkdir(exist_ok=True)
    code = (
        "from setuptools.build_meta import build_" + kind + " as build; "
        "import sys; print(build(sys.argv[1]))"
    )
    log = command([sys.executable, "-B", "-c", code, str(output)], cwd=folder)
    result = output / log.strip().splitlines()[-1]
    if not result.is_file() or result.parent != output:
        raise RuntimeError("Build did not produce the declared local file")
    return result


def _check_wheel(wheel: Path, source: Path) -> None:
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or archive.testzip():
            raise RuntimeError("Damaged or duplicate wheel entry")
        allowed = {
            f.relative_to(source).as_posix()
            for f in (source / "regression_evidence").rglob("*")
            if f.is_file() and f.suffix in (".py", ".typed")
        }
        code = {name for name in names if ".dist-info/" not in name}
        if code != allowed or any(archive.read(n) != (source / n).read_bytes() for n in code):
            raise RuntimeError("The wheel payload differs from the library")
        [info] = [s for s in names if s.endswith(".dist-info/METADATA")]
        metadata = archive.read(info)
        if b"Requires-Dist:" in metadata:
            raise RuntimeError("Unexpected runtime dependency")
        if b"License-Expression: Apache-2.0" not in metadata.splitlines():
            raise RuntimeError("Missing Apache-2.0 license expression")
        prefix = info.removesuffix("METADATA")
        allowed_meta = {"METADATA", "RECORD", "WHEEL", "entry_points.txt", "top_level.txt"}
        allowed_meta.update("licenses/" + name for name in LICENSE_FILES)
        if set(names) != code | {prefix + name for name in allowed_meta}:
            raise RuntimeError("Unexpected or missing wheel metadata")
        for name in LICENSE_FILES:
            if archive.read(prefix + "licenses/" + name) != (source / name).read_bytes():
                raise RuntimeError(f"Wheel changed {name}")


def _check_installed(
    interpreter: list[str], wheel: Path, source: Path, folder: Path, shared: Path
) -> None:
    command([*interpreter, "-I", "-B", "-m", "venv", str(folder)], cwd=folder.parent)
    windows = os.name == "nt"
    bin_dir = folder / ("Scripts" if windows else "bin")
    exe = bin_dir / ("python.exe" if windows else "python")
    entry = bin_dir / ("regression-evidence.exe" if windows else "regression-evidence")

    def invoke(*args):
        return command(list(args), cwd=folder.parent)

    invoke(
        exe,
        "-I",
        "-m",
        "pip",
        "--isolated",
        "--disable-pip-version-check",
        "install",
        "--no-index",
        "--no-deps",
        "--no-cache-dir",
        str(wheel),
    )
    invoke(exe, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check", "check")
    invoke(exe, "-I", "-B", source / "tools" / "installed_consumer.py", source)
    if not entry.is_file():
        raise RuntimeError("Missing installed CLI")
    info = invoke(entry, "--version").strip()
    reference = invoke(exe, "-I", "-B", source / "verify.py", "--run", entry)
    n = MATRIX["required_cases"]
    if f"{n}/{n} implementation cases matched" not in reference:
        raise RuntimeError(reference)
    packet = source / "demo" / "fixed"
    json_args = ("--format", "json")
    detailed = invoke(entry, "explain", packet, *json_args)
    if not shared.exists():
        record = json.loads(invoke(entry, "seal", packet, shared))
        if sha256(shared.read_bytes()).hexdigest() != record["sha256"]:
            raise RuntimeError("Bundle digest mismatch")
    replayed = invoke(
        exe,
        "-I",
        "-m",
        "regression_evidence",
        "replay",
        shared,
        "--expect",
        sha256(shared.read_bytes()).hexdigest(),
        *json_args,
    )
    if json.loads(detailed)["status"] != "complete" or detailed != replayed:
        raise RuntimeError("Cross-interpreter replay changed the decision or provenance")
    if "duplicate-slot" not in invoke(
        entry, "explain", source / "demo" / "disrupted", "--format", "html"
    ):
        raise RuntimeError("Missing HTML evidence")
    print(
        f"{info} installed in {folder.name} · {n} answers, API, CLI, HTML and replay verified",
        flush=True,
    )


def verify_distributions(output: Path | None = None) -> None:
    if output and output.exists():
        raise FileExistsError("Use a new directory to keep distribution files")
    versions = interpreters()
    with TemporaryDirectory(prefix="evidence package ") as tmp:
        p = Path(tmp).resolve()
        source = p / "source"
        _stage(source)
        files = p / "artifacts"
        archive = _build(source, files, "sdist")
        wheel = _build(source, files, "wheel")
        _check_wheel(wheel, source)
        print("Wheel contains only library files and package metadata", flush=True)
        with tarfile.open(archive, "r:gz") as reader:
            for member in reader.getmembers():
                if not (member.isreg() or member.isdir()):
                    raise RuntimeError("Unexpected entry type")
            reader.extractall(p / "unpacked", filter="data")
        [unpacked] = (p / "unpacked").iterdir()
        _check_sdist(unpacked, source)
        rebuilt = _build(unpacked, p / "rebuilt", "wheel")
        _check_wheel(rebuilt, unpacked)
        if rebuilt.read_bytes() != wheel.read_bytes():
            raise RuntimeError("Wheel rebuilt from the source archive differs from the original")
        print("Wheel reproduced byte for byte from source archive", flush=True)
        command([sys.executable, "-B", "-m", "tools.ci"], cwd=unpacked, echo=True, timeout=1200)
        for version, prefix in versions.items():
            _check_installed(
                prefix, rebuilt, unpacked, p / ("python-" + version), p / "shared bundle.json"
            )
        lines = [f"{sha256(f.read_bytes()).hexdigest()}  {f.name}" for f in (archive, wheel)]
        (files / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
        if output:
            shutil.copytree(files, output)
        print("\n".join(lines), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    verify_distributions(parser.parse_args().output)

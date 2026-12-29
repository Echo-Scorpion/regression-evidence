"""Execute only the included fictional fixtures, never a user-supplied packet.

Uses already installed, pinned tools. No package managers or downloads.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tools" / "fiction"
RUNNERS = {"playwright": "1.58.2", "vitest": "4.0.18"}
SOURCES = ("inventory.py", "screen.js", "contract.mjs")
TESTS = (
    "conftest.py",
    "check_service.py",
    "screen.spec.cjs",
    "playwright.config.cjs",
    "contract.test.mjs",
    "observer.mjs",
)


def find_module(name):
    expected = RUNNERS[name]
    candidates = [Path(p) / name for p in os.getenv("NODE_PATH", "").split(os.pathsep) if p]
    candidates.append(ROOT / "node_modules" / name)
    for path in candidates:
        manifest = path / "package.json"
        if manifest.is_file() and json.loads(manifest.read_bytes())["version"] == expected:
            return path.resolve()
    raise RuntimeError(f"Could not find an installed {name} {expected}. Set NODE_PATH.")


def source(f):
    return (FIXTURE / f).read_text(encoding="utf-8").encode("utf-8")


def _entry(name):
    # Preserve the original fixture's ZIP header on every host, including Unix.
    entry = ZipInfo(name)
    entry.create_system = 0
    return entry


def package(mode):
    if mode not in ("broken", "fixed", "relapse"):
        raise ValueError("Unknown fictional release")
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as z:
        for name in SOURCES:
            raw = source(name)
            if name == "screen.js" and mode != "fixed":
                old = b"if (incoming.revision <"
                assert old in raw
                raw = raw.replace(old, b"if (innerWidth >= 600 && incoming.revision <")
            z.writestr(_entry(name), raw)
        z.writestr(_entry("release.txt"), mode.encode())
    return buffer.getvalue()


def run(p, args, *, env=None, codes=(0,)):
    effective = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "PATH",
            "SYSTEMROOT",
            "TEMP",
            "TMP",
            "TMPDIR",
            "HOME",
            "USERPROFILE",
            "LOCALAPPDATA",
            "APPDATA",
            "COMSPEC",
            "PATHEXT",
            "WINDIR",
            "LANG",
            "LC_ALL",
            "PROGRAMFILES",
            "PROGRAMFILES(X86)",
            "PROGRAMDATA",
            "HOMEDRIVE",
            "HOMEPATH",
            "PLAYWRIGHT_BROWSERS_PATH",
        }
    }
    effective.update(
        CI="1",
        NO_COLOR="1",
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
    )
    effective.update(env or {})
    done = subprocess.run(
        args,
        cwd=p,
        env=effective,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=360,
    )
    if done.returncode not in codes:
        raise RuntimeError(
            f"{Path(args[0]).name} exit {done.returncode}. "
            + (done.stdout + done.stderr)
            .replace(str(p), "<fixture>")
            .replace(str(Path.home()), "<home>")[-1800:]
        )
    return done.returncode


def prepare(directory, artifact):
    p = Path(directory)
    # A runner's temp directory can be inside a project. Keep test IDs relative
    # to this job even when a parent specifies its own pytest configuration.
    with (p / "pytest.ini").open("x", encoding="ascii", newline="\n") as config:
        config.write("[pytest]\n")
    with ZipFile(io.BytesIO(artifact)) as package:
        for name in SOURCES:
            (p / name).write_bytes(package.read(name))
    for f in TESTS:
        (p / f).write_bytes(source(f))
    return p


def get_json(p, name):
    return json.loads((p / name).read_bytes())


def node():
    exe = shutil.which("node")
    if not exe:
        raise RuntimeError("An existing node installation is required")
    return exe


def pytest_capture(p, control=""):
    if version("pytest") != "9.0.2":
        raise RuntimeError("Requires an existing pytest 9.0.2 installation")
    sessions = []
    for phase in ["first", "second"] if control == "retry" else ["one"]:
        match = {"retry": "deliberate", "filter": "parameter and wide"}.get(control, "")
        args = [
            sys.executable,
            "-B",
            "-m",
            "pytest",
            "-c",
            "pytest.ini",
            "--confcutdir=.",
            "-p",
            "no:cacheprovider",
            "-q",
            "check_service.py",
            "--junitxml=service.xml",
        ]
        if match:
            args += ["-k", match]
        code = run(p, args, env={"RETRY_TRIAL": phase}, codes=(1,) if phase == "first" else (0,))
        data = get_json(p, "pytest-session.json")
        if data["exit"] != code:
            raise RuntimeError("pytest session did not finish normally")
        sessions.append(data)
    return {"format": "pytest-events-1", "sessions": sessions}


def vitest_capture(p, control=""):
    pkg = find_module("vitest")
    args = [
        node(),
        str(pkg / "vitest.mjs"),
        "run",
        "contract.test.mjs",
        "--globals",
        "--maxWorkers=1",
        "--no-file-parallelism",
        "--reporter=./observer.mjs",
        "--reporter=json",
        "--outputFile.json=vitest-standard.json",
    ]
    if control == "filter":
        args += ["-t", "candidate reads v1"]
    run(p, args, env={"NODE_PATH": str(pkg.parent), "FIXTURE_VITEST": RUNNERS["vitest"]})
    return get_json(p, "vitest.json")


def playwright_capture(p, variant="phone", control="", broken=False, *, shard=None):
    pkg = find_module("playwright")
    args = [
        node(),
        str(pkg / "cli.js"),
        "test",
        "-c",
        "playwright.config.cjs",
        "--project",
        variant,
    ]
    if shard is not None:
        args += ["--shard", shard, "--fully-parallel"]
    if control == "list":
        args += ["--list"]
    if control == "filter":
        args += ["--grep", "unrelated"]
    run(
        p,
        args,
        env={"NODE_PATH": str(pkg.parent), "CONTROL": control},
        codes=(1,) if broken and variant == "phone" else (0,),
    )
    return get_json(p, "playwright.json")


@contextmanager
def sandbox():
    temp = TemporaryDirectory(prefix="runner-control-")
    try:
        yield Path(temp.name)
    finally:
        # Worker processes can hold the current directory for a moment on Windows.
        for retry in range(20):
            try:
                temp.cleanup()
                break
            except PermissionError:
                if retry == 19:
                    raise
                time.sleep(0.4)


def probe():
    for runner in ("pytest", "vitest", "playwright"):
        with sandbox() as root:
            p = prepare(root, package("fixed"))
            print("Starting", runner, flush=True)
            if runner == "pytest":
                data = pytest_capture(p)
                print(data["sessions"][0]["selected"], flush=True)
            elif runner == "vitest":
                print(vitest_capture(p), flush=True)
            else:
                data = playwright_capture(p)
                print(data["config"]["version"], data["config"]["shard"], data["stats"], flush=True)
                print(str(data["suites"])[:1450].replace(str(p), "<fixture>"), flush=True)


if __name__ == "__main__":
    probe()

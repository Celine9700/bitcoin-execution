"""Regression tests for three defects found after release 1 was frozen.

Release 1 records hashes of its own code, so the fixes live in execution-next.patch.
These tests patch and build a temporary copy. The frozen files are only read.
Needs git, CMake and a C++20 compiler.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
PATCH = Path(__file__).with_name("execution-next.patch")
NEW_TESTS = "source_read_error or placebo_checks_previous or initial_cutoff_tied"


def run(*command, cwd, **options):
    return subprocess.run(list(map(str, command)), cwd=cwd, capture_output=True, text=True, timeout=300, **options)


def copy(folder, *only):
    """Copy release 1, apply the patch (or just the named parts of it) and build the engine."""
    shutil.copytree(ROOT / "execution", folder / "execution",
                    ignore=shutil.ignore_patterns("build*", "cache", "live", "release2", "__pycache__", ".pytest_cache"))
    for name in ("week1-protocol.json", "week1-sources.json"):
        shutil.copy(ROOT / name, folder)
    for path in folder.rglob("*"):  # checkouts differ in line endings, the patch uses LF
        if path.suffix in (".py", ".hpp", ".cpp", ".json", ".txt", ".sql"):
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
    clean = folder / "next.patch"
    clean.write_bytes(PATCH.read_bytes().replace(b"\r\n", b"\n"))
    # Without this, git apply finds a repository above the temporary folder and skips every file.
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(folder.parent)}
    applied = run("git", "apply", *(f"--include={x}" for x in only), clean, cwd=folder, env=env)
    assert applied.returncode == 0, applied.stderr
    project = folder / "execution"
    flags = ["-G", "Ninja", "-DCMAKE_CXX_COMPILER=g++"] if shutil.which("ninja") else []
    for step in (["-S", ".", "-B", "build", *flags], ["--build", "build", "--target", "engine"]):
        done = run("cmake", *step, cwd=project)
        assert done.returncode == 0, done.stdout + done.stderr
    return project


def new_tests(project, which):
    return run(sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-k", which, cwd=project)


def test_fixes_pass_in_a_patched_copy(tmp_path):
    project = copy(tmp_path)
    done = new_tests(project, NEW_TESTS)
    assert done.returncode == 0 and "3 passed" in done.stdout, done.stdout


def test_the_same_tests_catch_the_frozen_code(tmp_path):
    # The third new test is left out here because the frozen Python reference never returns on that input.
    project = copy(tmp_path, "execution/tests/*")
    done = new_tests(project, "source_read_error or placebo_checks_previous")
    assert "2 failed" in done.stdout, done.stdout


@pytest.mark.parametrize("study", ["execution", "execution/release2"])
def test_frozen_files_still_match_their_recorded_hashes(study):
    locked = json.loads((ROOT / study / "reports" / "frozen.json").read_text(encoding="utf-8"))["files"]
    places = {"week1-protocol.json": ROOT, "week1-sources.json": ROOT, "book.hpp": ROOT / "execution/cpp",
              "engine.cpp": ROOT / "execution/cpp", "release2.py": ROOT / "execution/release2",
              "protocol.json": ROOT / "execution/release2"}
    for name, expected in locked.items():
        path = ROOT / "execution" / name if name.startswith("release2/") else places.get(name, ROOT / "execution") / name
        assert hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == expected, name

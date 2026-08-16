"""Offline phase stress on the October 9 validation day.

Run with python -B -m research.phase_replay from the repository root.
Requires g++ and the original local raw archives and samples. Each archive
is streamed once. The four phases share events and are not independent days.
"""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

import numpy as np

from execution import data

DAY = "2026-10-09"
PHASES = (0, 250, 500, 750)
DELAY = 50
WAITS = (50, 1050)
DEST = data.ROOT / ".tmp-research" / "phase"


def build(directory):
    binary = Path(directory) / ("phase.exe" if os.name == "nt" else "phase")
    flags = ["-static"] if os.name == "nt" else []
    subprocess.run(["g++", "-std=c++20", "-O3", "-Wall", "-Wextra", *flags,
                    Path(__file__).with_name("phase_driver.cpp"), "-o", binary], check=True)
    return binary


def replay(binary, stream, market):
    order = data.ORDER if market == "SPOT" else 0

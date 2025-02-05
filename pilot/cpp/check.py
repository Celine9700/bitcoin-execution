"""Build a temporary C++ scorer and compare it with the saved pilot results."""
import json
import math
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import replay

QUALITY = "messages windows stale ties positive_signal negative_signal".split()
COUNTS = "delay_ms observations correct unchanged wrong".split()
MEANS = "signed_mid_bp crossed_bp net_at_1bp_per_side".split()


def run(exe, lines):
    stats = dict(messages=0, snapshots=0, max_intermessage_ms=0)
    with subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, encoding="ascii") as proc:
        with proc.stdin as pipe:
            for q in replay.quotes(lines, stats):

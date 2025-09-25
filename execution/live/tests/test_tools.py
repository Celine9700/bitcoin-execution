"""The command-line tools, end to end on an invented stream."""
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tests"))
from conftest import message

START = 1_000_000
LINES = [message("BTC-USDT", START + 100 * i, "snapshot" if i == 0 else "update",
                 [(999 - k, 1) for k in range(3)], [(1001 + k, 1) for k in range(3)]) for i in range(1200)]


def tool(name, *args, lines=LINES, fails=False):
    program = next(p for p in (HERE.parent / "build" / f"{name}.exe", HERE.parent / "build" / name) if p.exists())
    done = subprocess.run([program, *map(str, args)], input=b"".join(lines), capture_output=True)

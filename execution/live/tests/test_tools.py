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
    assert (done.returncode != 0) == fails, done.stderr.decode()
    return (done.stderr if fails else done.stdout).decode()


def summary(text):
    return {k: int(v) for line in text.splitlines() if line.startswith("#") for k, v in (x.split("=") for x in line[2:].split())}


def test_stream_with_every_fault_finishes_and_reconciles():
    at = lambda s: START + 1000 * s
    out = summary(tool("stream", "BTC-USDT", "sell", 300_000_000, at(5), "duration=60000", "slices=30", "opening_position=100000000",
                       "max_position=150000000", f"fault=drop:{at(10)}:0", f"fault=duplicate:{at(20)}:0",
                       f"fault=stall:{at(30)}:3000", f"fault=cut:{at(40)}:5000"))
    assert out["gaps"] == out["duplicates"] == 1 and out["recoveries"] == 2 and out["books_agree"] == 1
    assert out["halted_stale"] > 0 and out["halted_no_book"] > 0
    # From long 1 coin the limit of 1.5 short allows only 2.5 of the 3 coins.
    assert (out["position"], out["done"], out["missing"]) == (-150_000_000, 250_000_000, 50_000_000)
    assert out["cash"] == 250_000_000 * 999


def test_bad_input_stops_the_session():
    assert "layout" in tool("stream", "BTC-USDT", "buy", 1, START, lines=[LINES[0], b"garbage\n"], fails=True)
    assert "backwards" in tool("stream", "BTC-USDT", "buy", 1, START, lines=[LINES[0], LINES[5], LINES[2]], fails=True)


def test_latency_report_is_ordered_and_complete():
    out = json.loads(tool("latency", "each", "BTC-USDT", 5000))
    assert out["messages"] == len(LINES) and out["messages_per_second"] > 0
    for stage in out["ns"].values():
        middle = [stage[q][1] for q in ("p50", "p95", "p99", "p99.9", "max")]
        assert middle == sorted(middle) and all(a <= b <= c for a, b, c in stage.values())


def test_memory_run_counts_messages():
    out = json.loads(tool("latency", "memory", "BTC-USDT"))
    assert out["messages"] == len(LINES) and out["sample_rows"] > 0 and out["peak_mb"] > 1

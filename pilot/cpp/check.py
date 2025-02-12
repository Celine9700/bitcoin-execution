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
                pipe.write(f"{q.ts} {q.bid} {q.ask} {q.bid_size} {q.ask_size}\n")
        output = proc.stdout.read()
        if proc.wait():
            raise RuntimeError("C++ scorer rejected the quote stream")
    return output.splitlines()


def compare(output, expected):
    first, *rows = output
    if list(map(int, first.split())) != [expected["quality"][k] for k in QUALITY]:
        raise AssertionError(f"Window or signal counts disagree: {first}")
    max_error = 0.0
    for raw, ref in zip(rows, expected["results"], strict=True):
        fields = raw.split()
        if list(map(int, fields[:5])) != [ref[k] for k in COUNTS]:
            raise AssertionError(f"Counts disagree at {ref['delay_ms']} ms: {raw}")
        for k, value in zip(MEANS, map(float, fields[5:]), strict=True):
            if not math.isclose(value, ref[k], rel_tol=0, abs_tol=1e-7):
                raise AssertionError(f"{ref['delay_ms']} ms {k}: {value} vs {ref[k]}")
            max_error = max(max_error, abs(value - ref[k]))
    return max_error


def check_cutoffs(exe):
    # Off-grid start, duplicate timestamps, tie, stale window, short signal,
    # and a final window ending exactly at the last message.
    points = [(5, 99, 2), (2000, 99, 2), (2050, 101, 2), (2050, 100, 2),
              (3000, 101, 2), (4000, 101, 1), (5000, 101, 1), (6000, 101, 2),
              (8000, 102, 0.5), (9000, 101, 2), (10000, 103, 2), (12000, 103, 2)]
    lines = [json.dumps(dict(ts=t, instId="BTC-USDT", action="snapshot",
                             bids=[[bid, size]], asks=[[bid + 1, 1]]))
             for t, bid, size in points]
    compare(run(exe, lines), replay.experiment(lines))


def main():
    ref = json.loads((HERE.parent / "results.json").read_text(encoding="utf-8"))
    if ref["sha256"] != replay.SHA256:
        raise ValueError("Reference archive differs from the pilot")
    with tempfile.TemporaryDirectory() as folder:
        exe = Path(folder) / "score.exe"
        subprocess.run(["g++", "-std=c++20", "-O2", "-Wall", "-Wextra",
                        HERE / "score.cpp", "-o", exe], check=True, cwd=folder)
        check_cutoffs(exe)
        with tarfile.open(replay.archive(), "r:gz") as tar:
            with tar.extractfile(tar.next()) as lines:
                output = run(exe, lines)
        error = compare(output, ref)
        print(f"PASS: {ref['quality']['messages']:,} quotes, "
              f"{ref['results'][0]['observations']:,} samples at each of "
              f"{len(ref['results'])} delays, max absolute error {error:.3g} bp.")


if __name__ == "__main__":
    main()

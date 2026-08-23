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
    args = [binary, data.INSTRUMENTS[market], *map(str, (order, DELAY, *WAITS, *PHASES))]
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as err:
        copy_error = None
        with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=output, stderr=err) as proc:
            try:
                shutil.copyfileobj(stream, proc.stdin, 1 << 20)
                proc.stdin.close()
            except OSError as exc:
                copy_error = exc
        if proc.returncode:
            err.seek(0)
            raise RuntimeError(err.read().decode().strip()) from copy_error
        if copy_error is not None:
            raise copy_error
        output.seek(0)
        return data.parse(output.read().decode("ascii"))


class HashReader:
    def __init__(self, stream):
        self.stream = stream
        self.digest = hashlib.sha256()

    def read(self, size):
        chunk = self.stream.read(size)
        self.digest.update(chunk)
        return chunk


def read_archive(binary, market):
    entry = data.read_manifest()[f"{DAY} {market}"]
    url = data.source(DAY, market)["url"]
    path = data.RAW / url.split("/")[-1]
    if entry["url"] != url or path.stat().st_size != entry["bytes"]:
        raise ValueError(f"{market} archive metadata mismatch")
    with path.open("rb") as source:
        reader = HashReader(source)
        with tarfile.open(fileobj=reader, mode="r|gz", bufsize=1 << 20) as tar:
            member = tar.next()
            if not member or not member.isfile() or not member.name.endswith(".data"):
                raise ValueError("Unexpected archive structure")
            with tar.extractfile(member) as stream:
                signals, fills, quality = replay(binary, stream, market)
        while reader.read(1 << 20):  # include padding and any compressed trailer
            pass
    if reader.digest.hexdigest() != entry["sha256"]:
        raise ValueError(f"{market} digest mismatch")
    if quality != {k: entry[k] for k in data.QUALITY}:
        raise ValueError(f"{market} replay quality mismatch")
    print(market, quality["messages"], "messages, SHA-256 and replay quality verified", flush=True)
    return signals, fills, quality["last_ts"]


def extract(signals, fills, phase):
    """Return the standard tables, with t set to the actual shifted decision."""
    s = {k: v[signals["delay"] == DELAY - phase] for k, v in signals.items()}
    take = np.isin(fills["wait"], [w + phase for w in WAITS])
    x = {k: v[take] for k, v in fills.items()}
    s["t"] += phase
    s["delay"] += phase
    x["t"] += phase
    x["wait"] -= phase
    if np.any(s["source_ts"] > s["t"] - DELAY) or np.any(x["source_ts"] > x["t"] + x["wait"]):
        raise ValueError("Future source timestamp")
    return s, x


def verify_zero(market, s, x):
    signals, fills = data.load(DAY, market)

    def compare(expected, actual):
        for name, values in expected.items():
            if not np.array_equal(values, actual[name]):
                raise ValueError(f"{market} phase 0 differs in {name}")

    compare(signals[DELAY], s)
    for w, table in fills.items():
        compare(table, {k: a[x["wait"] == w] for k, a in x.items()})


def run(binary, market):
    signals, fills, last_ts = read_archive(binary, market)
    zero = extract(signals, fills, 0)
    verify_zero(market, *zero)
    print(market, "phase 0 matches all reference columns", flush=True)
    for phase in PHASES:
        s, x = extract(signals, fills, phase)
        # The final midnight observation can have a pre-midnight cutoff and
        # no fills. Match the original sampler's end-of-stream rule per clock.
        grid = zero[0]["t"] + phase
        if not np.array_equal(s["t"], grid[grid - DELAY < last_ts]):
            raise ValueError("Incomplete observation grid")
        if market == "SPOT":
            for w in WAITS:
                if not np.array_equal(x["t"][x["wait"] == w], grid[grid + w < last_ts]):
                    raise ValueError(f"Missing fills for {w} ms")
        directory = DEST / str(phase)
        directory.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(directory / f"{DAY}-{market}.npz", **{f"S_{k}": v for k, v in s.items()},
                            **{f"X_{k}": v for k, v in x.items()})
        print(market, phase, len(s["t"]), "signals,", len(x["t"]), "fills", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        driver = build(tmp)
        for name in ("SPOT", "SWAP"):
            run(driver, name)

"""Turn raw OKX depth archives into small daily sample files, through the C++ engine."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
from urllib.request import urlopen

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RAW = HERE / "cache" / "raw"
SAMPLES = HERE / "cache" / "samples"
MANIFEST = HERE / "manifest.json"
PROTOCOL = json.loads((ROOT / "week1-protocol.json").read_text(encoding="utf-8"))
CATALOG = json.loads((ROOT / "week1-sources.json").read_text(encoding="utf-8"))
INSTRUMENTS = {"SPOT": "BTC-USDT", "SWAP": "BTC-USDT-SWAP"}
FEED_DELAYS = [0, 50, 100, 250, 500]
T = PROTOCOL["timing_ms"]
WAITS = [T["calculation_and_transit"] + w for w in T["action_wait"]]
ORDER = round(PROTOCOL["orders"]["size_btc"] * 1e8)

SIGNAL = "t delay source_ts valid warm bid ask bid_qty ask_qty bid_depth ask_depth mid2 mid2_100ms mid2_1s vol_bp".split()
EXECUTION = ("t wait source_ts valid buy_filled buy_notional sell_filled sell_notional "
             "half_buy_filled half_buy_notional half_sell_filled half_sell_notional").split()
QUALITY = "messages snapshots first_ts last_ts max_gap invalid_books".split()


def engine():
    for name in ("engine.exe", "engine"):
        if (HERE / "build" / name).exists():
            return HERE / "build" / name
    raise FileNotFoundError("Build the engine first: cmake -S . -B build && cmake --build build")


def parse(text):
    """Split engine output into typed columns."""
    rows = {"S": [], "X": [], "Q": []}
    for line in text.splitlines():
        kind, *fields = line.split(",")
        rows[kind].append(fields)
    if len(rows["Q"]) != 1:
        raise ValueError("Engine output is incomplete")

    def columns(names, data):
        out = {}
        for i, name in enumerate(names):
            out[name] = np.array([r[i] for r in data], dtype=float if name == "vol_bp" else np.int64)
        return out
    return columns(SIGNAL, rows["S"]), columns(EXECUTION, rows["X"]), dict(zip(QUALITY, map(int, rows["Q"][0])))


def run_engine(stream, instrument, order=ORDER, delays=FEED_DELAYS, waits=WAITS, options=()):
    """Feed a binary stream to the engine and return its parsed output."""
    join = lambda xs: ",".join(map(str, xs))
    command = [engine(), "sample", instrument, str(order), join(delays), join(waits), *options]
    # Output goes to a file so that a full pipe can never stall the input side.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=out, stderr=err) as process:
            try:
                shutil.copyfileobj(stream, process.stdin, 1 << 20)
                process.stdin.close()
            except (BrokenPipeError, OSError):
                pass  # the engine stopped early and its own message says why
        if process.returncode:
            err.seek(0)
            raise RuntimeError(err.read().decode())
        out.seek(0)
        return parse(out.read().decode("ascii"))


def source(day, market):
    for group in CATALOG["archives"]:
        if group["market"] == market:
            for f in group["files"]:
                if f["file_date"] == day:
                    return f
    raise KeyError((day, market))


def read_manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}


def fetch(day, market):
    """Download once. The first digest is recorded and every later read must match it."""
    url = source(day, market)["url"]
    path = RAW / url.split("/")[-1]
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        part = path.with_suffix(".part")
        with urlopen(url, timeout=120) as response, part.open("wb") as f:
            shutil.copyfileobj(response, f, 1 << 20)
            expected = int(response.headers["Content-Length"])
        if part.stat().st_size != expected:
            raise ValueError(f"{url} was cut short")
        part.replace(path)
    with path.open("rb") as f:
        return path, hashlib.file_digest(f, "sha256").hexdigest()


def prepare(day, market, strict=False):
    """Download if needed, replay, check coverage, save samples. Returns the manifest entry."""
    path, digest = fetch(day, market)
    known = read_manifest().get(f"{day} {market}")
    if known and known["sha256"] != digest:
        raise ValueError(f"{path.name} changed since it was first used")
    with tarfile.open(path, "r|gz") as tar:
        member = tar.next()
        if not member or not member.isfile() or not member.name.endswith(".data"):
            raise ValueError("Unexpected archive structure")
        signals, fills, quality = run_engine(tar.extractfile(member), INSTRUMENTS[market],
                                             order=ORDER if market == "SPOT" else 0,
                                             options=["strict"] if strict else [])
    start = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp() * 1000)
    if not (start <= quality["first_ts"] < start + 60_000 and start + 86_340_000 < quality["last_ts"] < start + 86_400_000):
        raise ValueError(f"{path.name} does not cover the UTC day: {quality}")
    save_samples(day, market, strict, signals, fills)
    return {"url": source(day, market)["url"], "sha256": digest, "bytes": path.stat().st_size, **quality}


def sample_path(day, market, strict=False):
    return SAMPLES / f"{day}-{market}{'-strict' if strict else ''}.npz"


def save_samples(day, market, strict, signals, fills):
    SAMPLES.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(sample_path(day, market, strict), **{f"S_{k}": v for k, v in signals.items()},
                        **{f"X_{k}": v for k, v in fills.items()})


def load(day, market, strict=False):
    """Return ({delay: columns}, {wait: columns}) for one instrument-day."""
    with np.load(sample_path(day, market, strict)) as z:
        def split(prefix, key):
            table = {k[2:]: z[k] for k in z.files if k.startswith(prefix)}
            return {int(v): {k: x[table[key] == v] for k, x in table.items()} for v in np.unique(table[key])}
        return split("S_", "delay"), split("X_", "wait")

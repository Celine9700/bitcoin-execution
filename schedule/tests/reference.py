"""The simulator written again in plain Python: a full book, sorted when needed. Only the tests use it."""
import json

SLOT, DAY = 5000, 86_400_000


def books(lines):
    """Every (time, bids, asks, changed prices) state, bids and asks as {price: size} in integer units."""
    bids, asks, out = {}, {}, []
    for line in lines:
        m = json.loads(line)
        whole = m["action"] == "snapshot"
        if whole:
            bids, asks = {}, {}
        changed = {}
        for name, side in (("bids", bids), ("asks", asks)):

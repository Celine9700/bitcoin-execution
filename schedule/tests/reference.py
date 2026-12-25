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
            rows = {round(float(p) * 10): round(float(q) * 10**8) for p, q, _ in m[name]}
            changed[name] = None if whole else set(rows)  # None means every price is new
            side.update(rows)
            for p in [p for p, q in side.items() if q == 0]:
                del side[p]
        out.append((int(m["ts"]), dict(bids), dict(asks), changed))
    return out


def order(states, start, policy, buy, size, delay, limit, waits):
    """One parent order, start to finish. Returns the simulator's columns after `side` and `start`."""
    def at(t):
        return max((i for i, s in enumerate(states) if s[0] <= t), default=None)
    ok = lambda s: bool(s[1] and s[2]) and max(s[1]) < min(s[2])
    first = states[at(start - 50)]
    if not ok(first) or start - 50 - first[0] > 1000:
        return None
    mid2 = max(first[1]) + min(first[2])
    filled = notional = children = partial = halted = limited = last_fill = 0
    used, when = {}, {}  # size used at a price, and the state in which it was used last
    for n in range(60):
        t = start + n * SLOT
        done = 30 if policy == "immediate" else n // 2 + 1
        if policy == "signal" and n % 2 == 0 and waits.get(t, (0, 0))[0 if buy else 1]:
            done -= 1
        want = (size if done == 30 else size // 30 * done) - filled
        if want <= 0:
            continue
        seen = states[at(t - 50)]
        if not ok(seen) or t - 50 - seen[0] > 1000:
            halted += 1
            continue
        if want > limit - filled:
            want, limited = limit - filled, limited + 1
        if want <= 0:
            continue
        children += 1
        touch = min(seen[2]) if buy else max(seen[1])
        room = touch * (10 if n == 59 else 1) // 10000
        worst = touch + room if buy else touch - room
        now = at(t + delay)
        _, bids, asks, _ = states[now]
        got = 0
        if ok(states[now]):
            for p in sorted(asks) if buy else sorted(bids, reverse=True):
                if (p > worst if buy else p < worst) or got == want:
                    break
                since = states[when.get(p, now) + 1:now + 1]
                key = "asks" if buy else "bids"
                if any(s[3][key] is None or p in s[3][key] for s in since):
                    used[p] = 0
                x = min(max((asks if buy else bids)[p] - used.get(p, 0), 0), want - got)
                used[p], when[p] = used.get(p, 0) + x, now
                got, notional = got + x, notional + x * p
        partial += 0 < got < want
        if got:
            last_fill = t + delay - start
        filled += got
    return size, mid2, filled, notional, children, partial, halted, limited, last_fill

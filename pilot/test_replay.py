"""Offline unit tests for the small research pilot."""
import json
import unittest

from replay import Quote, Side, experiment, score, windows


def event(t, kind="update", bids=None, asks=None):
    return json.dumps(dict(ts=str(t), instId="BTC-USDT", action=kind,
                           bids=bids or [], asks=asks or []))


def snapshot(t=0, bid="9.9", ask="10.1"):
    return event(t, "snapshot", [[bid, "3"]], [[ask, "1"]])


class ReplayTest(unittest.TestCase):
    def test_replace_and_delete(self):
        book = Side()
        book.update([["10.1", "2"], ["10", "1"], ["10", "8"]])
        self.assertEqual(book.levels, [100, 101])
        self.assertEqual(book.qty[100], 8)
        book.update([["10", "0"], ["10", "0"]])
        self.assertEqual(book.levels, [101])

    def test_invalid_book(self):
        for case in ([event(0)], [snapshot(20), event(19)], [snapshot(0, "11")],
                     [snapshot(), event(20, bids=[["9.9", "0"]])],
                     [snapshot(0, "9.95")]):
            with self.subTest(case=case), self.assertRaises(ValueError):
                experiment(case)

    def test_as_of_matches_last_at_cutoff_and_excludes_future(self):
        times = [0, 50, 50, 51, 2000, 2100]
        stream = (Quote(t, 80 + i, 100, 1, 1) for i, t in enumerate(times))
        [(t, row)] = list(windows(stream))
        self.assertEqual((t, row[0].bid, row[50].bid, row[100].bid), (0, 80, 82, 83))
        self.assertEqual(row[2000].ts, 2000)

    def test_sign_and_spread(self):
        before = Quote(0, 99, 101, 3, 1)
        after = Quote(1000, 102, 104, 3, 1)
        self.assertEqual(score(1, before, after), (300, 100))
        self.assertEqual(score(-1, before, after), (-300, -500))
        self.assertEqual(score(-1, before, before), (0, -200))

    def test_snapshot_reset_and_fee_arithmetic(self):
        out = experiment([snapshot(), snapshot(1000, "10.2", "10.4"), event(2001)])
        first, last = out["results"][0], out["results"][-1]
        self.assertEqual(first["crossed_bp"], 100)
        self.assertEqual(first["net_at_1bp_per_side"], 98)
        self.assertEqual(last["unchanged"], 1)
        self.assertEqual(out["quality"]["snapshots"], 2)

    def test_stale_window_is_excluded_for_all_delays(self):
        out = experiment([snapshot(), event(2000), event(3000), event(4001)])
        self.assertEqual(out["quality"]["stale"], 1)
        self.assertTrue(all(r["observations"] == 1 for r in out["results"]))


if __name__ == "__main__":
    unittest.main()

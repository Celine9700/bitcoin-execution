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

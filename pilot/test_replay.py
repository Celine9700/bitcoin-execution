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

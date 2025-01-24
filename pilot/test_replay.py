"""Offline unit tests for the small research pilot."""
import json
import unittest

from replay import Quote, Side, experiment, score, windows


def event(t, kind="update", bids=None, asks=None):
    return json.dumps(dict(ts=str(t), instId="BTC-USDT", action=kind,
                           bids=bids or [], asks=asks or []))


def snapshot(t=0, bid="9.9", ask="10.1"):

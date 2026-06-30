"""Search curated paper summaries locally. No downloads, API calls or generated claims.

    python -m research.evidence "perp lead-lag latency" --topic execution --limit 3
    python -m research.evidence "expected shortfall" --topic methods --json

Each passage distinguishes the paper's evidence from our application to this
project. BM25 scores rank lexical matches within this set only.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re


SOURCES = Path(__file__).with_name("sources.json")
TOPICS = ("execution", "methods")
STOP = set("a an and are as at be by can do does for from how in is it of on or the to what with".split())
ALIASES = {"perp": "perpetual", "perps": "perpetual", "btc": "bitcoin",
           "costs": "cost", "fees": "fee", "bounds": "bound", "markouts": "markout"}


def tokens(text):
    words = re.findall(r"\w+", text.casefold().replace("re-entry", "reentry"))
    return [ALIASES.get(word, word) for word in words if word not in STOP]


def search(query, *, topic=None, limit=5):
    """Return matching sources in descending BM25 order, breaking ties by citation ID."""
    if topic is not None and topic not in TOPICS:
        raise ValueError("unknown topic")
    if limit < 1:
        raise ValueError("limit must be positive")
    terms = sorted(set(tokens(query)))
    if not terms:
        return []

    papers = json.loads(SOURCES.read_text(encoding="utf-8"))
    fields = ("id", "title", "authors", "year", "venue", "evidence", "application", "limitation")
    docs = []
    for paper in papers:

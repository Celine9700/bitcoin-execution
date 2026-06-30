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

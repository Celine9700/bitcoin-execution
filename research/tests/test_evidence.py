"""Offline checks on the citation index and retrieval interface."""
from contextlib import redirect_stdout
import io
import json
import math
import unittest
from unittest.mock import patch

from research import evidence


class EvidenceTests(unittest.TestCase):
    def test_citations_are_unique_and_complete(self):
        papers = json.loads(evidence.SOURCES.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(papers), 6)
        for field in ("id", "url"):
            self.assertEqual(len(papers), len({p[field] for p in papers}))
        for p in papers:
            with self.subTest(paper=p["id"]):
                self.assertTrue(p["url"].startswith("https://"))
                self.assertIsInstance(p["year"], int)
                self.assertTrue(p["topics"] and set(p["topics"]) <= set(evidence.TOPICS))
                for field in ("title", "authors", "venue", "location", "evidence", "limitation", "application"):
                    self.assertTrue(p[field].strip())

    def test_domain_queries(self):
        for query, topic, top in [
            ("BTC latency slippage", "execution", "albers-latency"),

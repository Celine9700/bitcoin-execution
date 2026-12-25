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
            ("Uniswap gas reset costs", "liquidity", "fan-reset"),
            ("passive active markouts", "liquidity", "sadeghi-markouts"),
            ("BTC latency slippage", "execution", "albers-latency"),
            ("expected shortfall ties CVaR", "methods", "rockafellar-cvar"),
            ("perfect foresight bounds", "methods", "brown-bounds"),
        ]:
            with self.subTest(query=query):
                hits = evidence.search(query, topic=topic, limit=2)
                self.assertEqual(hits[0]["id"], top)
                self.assertLessEqual(len(hits), 2)
                self.assertTrue(all(topic in hit["topics"] and hit["score"] > 0 for hit in hits))

    def test_order_case_repetition_and_aliases(self):
        a = evidence.search("BTC perp, lead-lag PERP")
        b = evidence.search("perpetual lag bitcoin lead")
        self.assertEqual(a, b)
        self.assertEqual(a[:1], evidence.search("BTC perp lead lag", limit=1))
        self.assertEqual(evidence.search("re-entry"), evidence.search("reentry"))

    def test_bm25_frequency_and_ties(self):
        # Three equally long passages give identical length normalization.
        papers = json.loads(evidence.SOURCES.read_text(encoding="utf-8"))
        rows = [{**papers[0], "id": key, "title": title} for key, title in
                [("zz", "xyz xyz"), ("bb", "xyz abc"), ("aa", "xyz abc")]]
        with patch.object(evidence, "SOURCES") as source:
            source.read_text.return_value = json.dumps(rows)
            hits = evidence.search("xyz")
        self.assertEqual([h["id"] for h in hits], ["zz", "aa", "bb"])
        self.assertAlmostEqual(hits[0]["score"], math.log(4 / 3.5) * 2 * 2.2 / 3.2)

    def test_abstains_and_validates_filters(self):
        for query in ("", "   ", "what is the?", "xyzzy"):
            self.assertEqual(evidence.search(query), [])
        self.assertEqual(evidence.search("Uniswap", topic="execution"), [])
        with self.assertRaises(ValueError):
            evidence.search("fees", topic="unknown")
        with self.assertRaises(ValueError):
            evidence.search("fees", limit=0)

    def test_cli_returns_citations_and_handles_no_matches(self):
        for query in ("slippage", "xyzzy"):
            with redirect_stdout(io.StringIO()) as output:
                evidence.main([query, "--limit", "1", "--json"])
            self.assertEqual(json.loads(output.getvalue()), evidence.search(query, limit=1))
        with redirect_stdout(io.StringIO()) as output:
            evidence.main(["hindsight", "--limit", "1"])
        self.assertIn("https://doi.org/10.1287/opre.1090.0796", output.getvalue())


if __name__ == "__main__":
    unittest.main()

"""Search curated paper summaries locally. No downloads, API calls or generated claims.

    python -m research.evidence "perp lead-lag latency" --topic execution --limit 3
    python -m research.evidence "exit and re-entry" --topic liquidity --json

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
TOPICS = ("execution", "liquidity", "methods")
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
        parts = [str(paper[key]) for key in fields] + paper["topics"]
        docs.append(Counter(tokens(" ".join(parts))))
    # Estimate document frequencies across all papers so filtering keeps scores comparable.
    df = Counter(term for doc in docs for term in doc)
    n = len(docs)
    average = sum(doc.total() for doc in docs) / n
    k1, b = 1.2, 0.75
    hits = []
    for paper, doc in zip(papers, docs):
        if topic and topic not in paper["topics"]:
            continue
        norm = k1 * (1 - b + b * doc.total() / average)
        score = sum(math.log1p((n - df[t] + 0.5) / (df[t] + 0.5))
                    * doc[t] * (k1 + 1) / (doc[t] + norm) for t in terms if t in doc)
        if score:
            hits.append({**paper, "score": score})
    return sorted(hits, key=lambda p: (-p["score"], p["id"]))[:limit]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("query")
    parser.add_argument("--topic", choices=TOPICS)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--json", action="store_true", help="Return ranked citation records as JSON")
    args = parser.parse_args(argv)
    if args.limit < 1:
        parser.error("--limit must be positive")
    hits = search(args.query, topic=args.topic, limit=args.limit)
    if args.json:
        print(json.dumps(hits, indent=2))
    elif not hits:
        print("No matching passages in the local collection.")
    else:
        for p in hits:
            print(f"[{p['id']}] {p['title']}  (BM25 {p['score']:.3f})")
            print(f"{p['authors']} ({p['year']}). {p['venue']}. {p['location']}.")
            print(p["url"])
            print(f"  Evidence     {p['evidence']}")
            print(f"  Limitation   {p['limitation']}")
            print(f"  Application  {p['application']}\n")


if __name__ == "__main__":
    main()

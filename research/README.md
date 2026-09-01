# Can I limit the bad outcomes?

An exploratory study on market data from October 2026. Can a desk lower the cost of a required Bitcoin order while limiting the average cost of the worst 5% of orders?

[Mathematical methods and research plan](methods.md) · [Saved results](results/orders.json) · [Prior work](sources.json)

![Extra saving from the futures feed at different clocks](results/comparison.png)

## A required BTC spot order

We replayed a 0.01 BTC order on OKX every five seconds, simulating a buy and a sell separately. Each order can trade immediately, split in half, or wait one second. The experiment reuses October 5–6 for fitting, October 7–8 for calibration and **October 9 only** for inspection. It leaves both original study test windows alone.

The desk allows a 0.025 basis point increase in expected shortfall (ES), the average cost in the worst 5% of orders. Each policy has its own worst 5%. The limit and a 0.005 bp surcharge on delayed size are illustrative research choices. One basis point is 0.01% of notional.

| Policy at 50 ms feed delays | Mean cost, bp | Worst 5% mean, bp | Saving vs immediate, bp |
|---|---:|---:|---:|
| Immediate | 1.01032 | 1.28797 | 0 |
| Always split when possible | 1.01052 | 1.79898 | −0.00019 |
| Always wait when possible | 1.01524 | 2.43456 | −0.00492 |
| Spot ridge, no tail limit | 0.96825 | 1.64903 | +0.04207 |
| Spot ridge, tail limit | 1.00198 | 1.30159 | +0.00834 |
| Spot plus futures, tail limit | 1.00145 | 1.30016 | +0.00887 |

**The risk limit changed the decision.** Without it, the spot model delayed about 48% of orders and raised ES by 0.36106 bp. With it, the policy took immediate execution on 93.86%, split 1.66% and waited on 4.48% in expectation. ES rose by 0.01362 bp. The mean saving corresponds to about **8.3 cents per $100,000** at unchanged unit costs. This is a unit conversion. The replay uses the small order size only.

The baseline includes 17,267 decision times and 34,534 side-specific orders. Four orders fell back to immediate execution. Ten had a stale arrival book under the 1-second flag, and all actions filled in the replay. A spot-only model uses spot features but shares the same data-quality checks, including availability of futures quotes, as its competitor.

Across four matched offsets within the second, the futures feed changed the saving by −0.00007 to +0.00063 bp. With spot at 50 ms and futures at 500 ms the difference was −0.00094 bp. These are overlapping replays of one day. They offer weak evidence for paying for the extra feed.

## Reproduction

Run these from the repository root. The offline tests need a C++20 compiler named `g++`. Versions are in [requirements.txt](requirements.txt).

```powershell
python -B -m pytest -q -p no:cacheprovider research/tests
python -B -m research.phase_replay
python -B -m research.order_study --phase
python -B -m research.validate
python -B -m research.figure
```

* The order study needs the original frozen code and regular and strict SPOT and SWAP sample files for October 5–9. The phase replay also requires both October 9 raw archives. It verifies their recorded digests, replays 10,898,767 messages and compares every shared zero-offset column. It writes four pairs of files under the ignored `.tmp-research/phase` directory. The 250, 500 and 750 ms grids each lose one extra warm row when matched to the zero-offset grid.
* The scripts use cached public data. No keys, order placement or network calls are required. The JSON report contains model choices and local file hashes. Binary and archive hashes can differ after a rebuild. Run validation before replacing outputs to check an existing run, and archive old outputs before a replication.
* Without the large caches, the synthetic tests, evidence search, saved results and figure script still work. The original data collection steps live under [execution](../execution/README.md). This study never calls a holdout stage.

## Find evidence for a claim

The [offline index](sources.json) holds 7 source records with author, venue, locator, summary, limitation and relevance to the experiment. [BM25 retrieval](evidence.py) ranks lexical matches. It searches the curated records, including some abstract-only summaries. It cannot establish priority or exhaustive coverage. The methods note links each important comparison back to a source. No paper text enters the trading features.

```powershell
python -B -X utf8 -m research.evidence "latency lead-lag CVaR" --topic execution --limit 3
```

## Scope

I had already seen these dates. The study doesn't establish a live advantage or a basis for deploying capital.

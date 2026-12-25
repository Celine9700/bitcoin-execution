# When is it worth waiting?

Two exploratory studies on market data from 2026. One tests whether a liquidity provider can reduce losses while remaining available. The other tests whether a desk can lower the cost of a required Bitcoin order within a limit on bad outcomes.

**What can better forecasts actually fix?** On September 25 even a provider with perfect foresight could not break even while remaining posted for at least 80% of blocks at every point in the day. Under the same accounting, removing that requirement let a perfect-foresight strategy earn $174.15. On the other three days, identifiable schedules could have made money with foresight. The BTC experiment asks the related question of how much waiting can save while limiting the average cost of the worst 5% of orders.

[Mathematical methods and research plan](methods.md) · [Pool results](results/liquidity.json) · [Order results](results/orders.json) · [Prior work](sources.json) · [Engineering audit](../audit/findings.md)

![Daily pool results at an 80 percent minimum and incremental value of futures at different clocks](results/comparison.png)

## 1. Uniswap v3 liquidity provision

Consider a hypothetical $1 million ETH/USDC position on Ethereum, centered daily with a ±5% range. Decisions use information available four seconds after a block and become effective two blocks later. The outcome measures the position's share of historical swap flows at a 12-second reference price, including fees and subtracting switching costs. It omits inventory revaluation, borrowing, hedging and the position's own effect on future trades.

The replay processed **95,355 swaps over 12 days**. We fit a fixed ridge regression on September 15–22 and compared policies on September 23–26. All four comparison days belong to the development period. The negative numbers below are short-horizon flow markouts, not total investment returns.

| Policy | Blocks active | Switches per day | Net USD per day |
|---|---:|---:|---:|
| Always active | 100.00% | 0 | −607.75 |
| Leave at first opportunity | 0.03% | 1 | −1.08 |
| Pause at high volatility | 95.13% | 15.5 | −362.00 |
| Ridge, unrestricted | 62.87% | 97 | −209.10 |
| Calendar, 80% minimum | 80.07% | 114 | −701.31 |
| Ridge, 80% minimum | 83.65% | 93.5 | −532.17 |

The unrestricted model improved on staying in by $398.65 per day but trailed immediate exit by $208.02. Its daily gross markout was −$49.95. Gas consumed $116.83 and rebalancing cost $42.32. Even removing gas from those same trades left −$92.27 per day. Starting outside gives zero under this accounting and has a different opening condition.

**What if the provider must remain active?** After examining the initial results, we added an illustrative 80% minimum at every point during the day. The model improved on the calendar by $169.14 per day on average and beat it on all four days. It improved on staying in by $75.58 on average, beating it on three days. It still lost on all four. The policies differed in total active time and switch counts. The comparison does not isolate forecasting skill.

An exact calculation with advance knowledge of every trade gave +$22.37 per day with one permanent exit, +$116.40 with one closed pause, and +$474.72 with unrestricted switching. Those are hindsight benchmarks for a position that starts active, without the 80% constraint. They say how much perfect information could buy on these paths. No implementable policy here earned those amounts.

### Could a better forecast have reached break-even?

The [dynamic program and column generation calculation](methods.md#pricing-the-cost-of-the-commitment) bracket the best possible net flow markout under the 80% mandate. The lower endpoint comes from a feasible schedule using hindsight. The upper endpoint comes from pricing participation shortfalls. Both allow pauses of any length. These are optimization bounds on the recorded paths, not confidence intervals.

| September 2026 | Ridge with mandate | Feasible hindsight | Upper bound with mandate | Best without mandate |
|---|---:|---:|---:|---:|
| 23 | −$789.97 | +$316.89 | +$327.99 | +$503.65 |
| 24 | −$442.70 | +$826.63 | +$830.80 | +$1,070.33 |
| **25** | **−$824.44** | **−$18.63** | **−$14.42** | **+$174.15** |
| 26 | −$71.56 | +$135.52 | +$138.46 | +$150.76 |

September 25 is a useful counterexample within this simulation. Even switching with perfect information, every feasible path lost at least about $14.42. The other dates do not imply that any trader could have identified the profitable switches in time. The calculation assumes the same recorded trades regardless of the simulated provider's decisions. Changing inclusion, gas, the range or the flow model may change the conclusion.

## 2. A required BTC spot order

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

Run these commands from the repository root in the existing Python environment. The offline tests need a C++20 compiler named `g++`. Versions used are in [requirements.txt](requirements.txt). The research code runs the two studies in separate processes because the older projects both use a module called `model`.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider research/tests
.\.venv\Scripts\python.exe -B -m research.lp_study
.\.venv\Scripts\python.exe -B -m research.phase_replay
.\.venv\Scripts\python.exe -B -m research.order_study --phase
.\.venv\Scripts\python.exe -B -m research.validate
.\.venv\Scripts\python.exe -B -m research.figure
```

* The LP run requires the existing compiled replay in `liquidity/build`, cached main-pool development opening state, daily events and Binance bars for September 15–26. The first hour of the first day is excluded for warmup. Each day's clock, continuity, fee assumption and response to a future price shock are checked. The separate [full development replay](../liquidity/reports/replay-main-dev.json) recorded zero discrepancies against the chain snapshot over 40 days.
* The order study needs the original frozen code and regular and strict SPOT and SWAP sample files for October 5–9. The phase replay also requires both October 9 raw archives. It verifies their recorded digests, replays 10,898,767 messages and compares every shared zero-offset column. It writes four pairs of files under the ignored `.tmp-research/phase` directory. The 250, 500 and 750 ms grids each lose one extra warm row when matched to the zero-offset grid.
* The scripts use cached public data. No keys, order placement, external LLM or network calls are required. The JSON reports contain model choices and local file hashes. Binary and archive hashes can differ after a rebuild. Run validation before replacing outputs to check an existing run, and archive old outputs before a replication.
* Without the large caches, the synthetic tests, evidence search, saved results and figure script still work. The original data collection steps live under [execution](../execution/README.md) and [liquidity](../liquidity/collect.py). The two studies here never call a holdout stage.

## Find evidence for a claim

The [offline index](sources.json) holds 12 source records with author, venue, locator, summary, limitation and relevance to the experiments. [BM25 retrieval](evidence.py) ranks lexical matches. It searches the curated records, including some abstract-only summaries. It cannot establish priority or exhaustive coverage. The methods note links each important comparison back to a source. Papers and language model output never enter the trading features.

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m research.evidence "exit re-entry gas markout" --topic liquidity --limit 3
.\.venv\Scripts\python.exe -B -X utf8 -m research.evidence "latency lead-lag CVaR" --topic execution --limit 4 --json
```

## Scope

The exploratory dates have been seen. Neither experiment establishes a live advantage, a publication claim or a basis for deploying capital.

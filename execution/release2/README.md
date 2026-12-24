# Six more weeks: is futures data worth having for a spot order?

**Answer: the benefit is real and far too small to matter.** Across 42 locked days, futures data saved 0.0031 bp per bitcoin order, or about $0.31 per million dollars traded. The level that would have counted as useful, fixed beforehand, was 0.02 bp.

| 1 November to 12 December 2026 | BTC | ETH, same models |
|---|---:|---:|
| Orders priced | 1.45 million | 1.45 million |
| Cost of trading at once, bp | 1.0313 | 1.0784 |
| Cost with the spot-only model, bp | 0.9779 | 1.0248 |
| Cost with spot and futures, bp | 0.9749 | 1.0219 |
| **Saved by futures data, bp** | **0.0031** | **0.0029** |
| 95% interval | 0.0018 to 0.0046 | 0.0017 to 0.0043 |
| Days it helped | 36 of 42 | 35 of 42 |

One basis point (bp) is 0.01%. Costs include an assumed 1 bp fee.

**The spot order book is the useful part.** Choosing when to wait from spot data alone saved 0.053 bp on both coins, about $5 per million dollars, on all 42 days. The models were trained on BTC and never saw ETH. The price is a worse bad case: the most expensive 5% of BTC orders cost 3.43 bp on average, against 2.16 bp when trading at once.

## The advantage depends on speed

Futures saving on BTC in bp, with the models refitted for each pair of feed delays:

| Spot data is this old | Futures 0 ms | 50 ms | 100 ms | 250 ms | 500 ms |
|---|---:|---:|---:|---:|---:|
| 0 ms | 0.0029 | 0.0013 | 0.0001 | −0.0006 | 0.0002 |
| 50 ms | 0.0054 | **0.0031** | 0.0002 | −0.0008 | 0.0001 |
| 100 ms | 0.0082 | 0.0052 | 0.0020 | −0.0001 | 0.0002 |
| 250 ms | 0.0131 | 0.0093 | 0.0065 | 0.0026 | 0.0007 |
| 500 ms | 0.0170 | 0.0121 | 0.0096 | 0.0049 | 0.0006 |

In every tested case where futures data was at least 50 ms older than spot data, the saving could not be told apart from zero. It grows when spot data is the slower of the two. The archive does not record when anyone received a message, so a result like this can come from which feed is assumed to be faster.

Two more checks. With the previous day's futures data the saving is −0.0001 bp, as it should be. And most of the benefit comes in volatile minutes: 0.0041 bp on BTC, against 0.0006 bp in calm ones.

## What I predicted, and where I was wrong

The [prediction](reports/prediction.md) was committed before any test day was downloaded.

| Prediction | Result |
|---|---|
| Futures data judged "not useful" on BTC | Right |
| BTC futures saving within 0.002 bp of zero | **Wrong**, it was 0.0031 |
| ETH futures saving within 0.005 bp of zero | Right |
| Spot model saves 0.02 to 0.06 bp on BTC, with a worse tail | Right |
| Spot model saves a smaller share of the cost on ETH than on BTC | Right, narrowly: 5.0% against 5.2% |

[Release 1](../README.md) found nothing in two weekend days. Six weeks were enough to measure an effect this small, and to show that it stays small.

## Design

Training used 1 to 30 September 2026 and model choice used 12 to 25 October. The 5 to 11 October days from release 1 were left out. The [protocol](protocol.json) was committed before any download. Code, data and models were then [locked](reports/frozen.json), and the test ran once. Timing, order rules and features are those of release 1, whose files are unchanged.

ETH orders have the same dollar size as 0.01 BTC on 25 October, and ETH depth is measured in orders. The BTC models then apply without any change.

## Run it

Release 1's [requirements](../requirements.txt) apply. The full run downloads 86 GB, replays each file as it arrives and stores only small samples.

~~~powershell
cmake -S . -B build -DCMAKE_CXX_COMPILER=g++ -G Ninja
cmake --build build
python -m pytest -q
python release2.py prepare dev
~~~

Then `develop`, `freeze`, `prepare test`, `test` and `secondary`, in that order. To repeat the study from the start, first move `reports` and `manifest.json` elsewhere, because a finished test refuses to run again.

## Limits

- One exchange and one six-week period. BTC and ETH move together, so ETH is not fully independent evidence.
- Intervals resample blocks of 3 days. Blocks of 1 and 7 days give the same conclusion. The first and last days are drawn less often than the others.
- The delay table, volatility split and previous-day check are descriptive. They were read after the main result.
- Orders are small and simulated against displayed size, with no reaction from other traders.

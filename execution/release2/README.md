# Did futures data help over six weeks?

Futures data saved about **31 cents per $1 million** of bitcoin traded. Before the test, I set the bar at $2 per million. Even the high end of the 95% interval came to just 46 cents.

| 1 November to 12 December 2026 | BTC | ETH, same models |
|---|---:|---:|
| Orders priced | 1.45 million | 1.45 million |
| Cost of trading at once, bp | 1.0313 | 1.0784 |
| Cost with the spot-only model, bp | 0.9779 | 1.0248 |
| Cost with spot and futures, bp | 0.9749 | 1.0219 |
| **Saved by futures data, bp** | **0.0031** | **0.0029** |
| 95% interval | 0.0018 to 0.0046 | 0.0017 to 0.0043 |
| Days it helped | 36 of 42 | 35 of 42 |

One basis point (bp) is 0.01%, or $100 per million. The simulation includes a 1 bp trading fee.

On all 42 days, the spot model beat trading immediately on average for both coins. Across the full test it saved about 0.053 bp, or $5 per million. I trained the models on BTC and used them unchanged on ETH.

Waiting could still be expensive. The most costly 5% of BTC orders averaged 3.43 bp with the spot model and 2.16 bp when trading right away.

## The advantage depends on speed

I refitted the models for each pair of delays. Each cell shows how much futures data saved on BTC orders, in basis points. A negative number means it cost more.

| Spot data is this old | Futures 0 ms | 50 ms | 100 ms | 250 ms | 500 ms |
|---|---:|---:|---:|---:|---:|
| 0 ms | 0.0029 | 0.0013 | 0.0001 | −0.0006 | 0.0002 |
| 50 ms | 0.0054 | **0.0031** | 0.0002 | −0.0008 | 0.0001 |
| 100 ms | 0.0082 | 0.0052 | 0.0020 | −0.0001 | 0.0002 |
| 250 ms | 0.0131 | 0.0093 | 0.0065 | 0.0026 | 0.0007 |
| 500 ms | 0.0170 | 0.0121 | 0.0096 | 0.0049 | 0.0006 |

Read across the 50 ms row. When both feeds were 50 ms old, futures data saved 0.0031 bp. When the futures feed was 100 ms old, that fell to 0.0002 bp. Whenever futures data lagged spot by at least 50 ms, the interval included zero.

The archive gives each update a timestamp, but it can't tell us when a trader received it. That's why the assumed delays matter.

I also tried using yesterday's futures data. The saving fell to −0.0001 bp. With same-day data, the saving was bigger in volatile minutes (0.0041 bp) than in calm ones (0.0006 bp).

## What I predicted, and where I was wrong

The [prediction](reports/prediction.md) was committed before any test day was downloaded.

| Prediction | Result |
|---|---|
| Futures data judged "not useful" on BTC | Right |
| BTC futures saving within 0.002 bp of zero | **Wrong**, it was 0.0031 |
| ETH futures saving within 0.005 bp of zero | Right |
| Spot model saves 0.02 to 0.06 bp on BTC, with a worse tail | Right |
| Spot model saves a smaller share of the cost on ETH than on BTC | Right, narrowly: 5.0% against 5.2% |

The [first test](../README.md) covered one weekend. With six weeks of data, I could measure a small saving, but it still fell short of the threshold I set.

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

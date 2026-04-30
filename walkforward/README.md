# Does a bigger model choose the moment better?

No. I refitted ridge regression, boosted trees and a small neural network every week for eight weeks. Neither larger model beat ridge.

| 56 test days | Average cost, bp | Average of each day's costliest 5%, bp |
|---|---:|---:|
| Trade now | 1.0270 | 1.823 |
| Wait one second | 1.0274 | 3.670 |
| Half now, half later | 1.0215 | 2.503 |
| Ridge regression | 0.9741 | 2.737 |
| Boosted trees | 0.9752 | 2.737 |
| Neural network (PyTorch) | 0.9745 | 2.682 |

One basis point (bp) is $1 per $10,000. Every cost includes an assumed 1 bp fee.

| Saving compared with ridge | bp | 95% interval | Days better |
|---|---:|---:|---:|
| Boosted trees | −0.0010 | −0.0025 to 0.0002 | 28 of 56 |
| Neural network | −0.0004 | −0.0016 to 0.0004 | 28 of 56 |

I had set 0.02 bp as the smallest saving worth having. Both intervals are far below it.

All three beat trading now by about 0.05 bp, on all 56 days. The cost of that is in the last column of the first table: a bad order gets worse when it waits.

**This is a second look at old data.** The execution study had already used every one of these dates. Its [first test](../execution/README.md) and [six-week test](../execution/release2/README.md) stay locked and unchanged. I wrote [this protocol](protocol.json) before fitting anything here, but it isn't a new test on unseen dates.

## What happens when the model is slow

The same fitted models, shown prices that are older than they expected:

| Extra age of the prices | Ridge | Boosted trees | Neural network |
|---|---:|---:|---:|
| None | 0.0528 | 0.0518 | 0.0524 |
| 50 ms | 0.0471 | 0.0471 | 0.0475 |
| 200 ms | 0.0390 | 0.0395 | 0.0394 |
| 450 ms | 0.0310 | 0.0306 | 0.0306 |

Those are savings over trading now, in bp. One decision on my laptop took 5 µs with ridge, 206 µs with the network and 1,239 µs with the trees (medians of 3,000 calls from Python). None of that matters next to a 50 ms feed.

## How the weeks roll

Each fold trains on 28 days, picks settings on the next 7 and is scored on the 7 after that. Then everything moves forward a week. The last test week ends on 12 December 2026. Days are counted over the dates I have, so some windows skip a gap.

[The tests](tests/test_walk.py) check that training, validation and test days never overlap, that scaling uses training days only, and that changing a later day can't change an earlier input.

## The data

[pipeline.py](pipeline.py) writes the replayed order book samples to Parquet and builds 17 inputs per order with Polars. DuckDB then checks 14 rules, such as no price from after the decision. For 93 days and 3.2 million orders it took 25 seconds and 856 MB on my machine. All 14 rules passed.

## Run it

The tests are offline and take about 20 seconds. They need the [execution engine](../execution/README.md#run-it) built first. From this folder:

~~~powershell
python -m pip install -r requirements.txt --extra-index-url https://download.pytorch.org/whl/cpu
python -m pytest -q
~~~

The full comparison also needs the samples that `study.py prepare` in `execution` and the six-week study save on disk. They aren't in the repository. The fits took about six minutes.

~~~powershell
python pipeline.py
python walk.py run
python walk.py report
~~~

## Limits

- One coin, one exchange, orders of 0.01 BTC.
- The search was small: three settings per model. A larger search might find something, and would need new dates to prove it.
- 56 days in blocks of three is a modest sample.
- The simulated order doesn't change what anyone else does.

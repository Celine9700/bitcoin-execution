# Five minutes to buy one bitcoin

Trade it all now, cut it into 30 equal slices, or let a model time the slices? I ran all three on the same 4,004 simulated orders from 5 to 11 October 2026.

| 1 BTC orders | Average cost, bp | Costliest 5%, bp | Costliest 1%, bp |
|---|---:|---:|---:|
| Trade now | 1.203 | 2.57 | 3.84 |
| Equal slices | 1.021 | 13.37 | 22.31 |
| Slices timed by the model | 0.935 | 13.41 | 22.45 |

**Slicing is cheaper on average and much worse on a bad day.** It saves the cost of eating through the book, 0.18 bp. In exchange I hold an unfinished order for five minutes while the price moves. For the worst 5% of orders the cost goes up fivefold.

**Timing helps a little.** The model saved another 0.086 bp over equal slices, with a 95% interval of 0.063 to 0.106 and a gain on all seven days. It did nothing for the bad outcomes.

One basis point (bp) is $1 per $10,000. Costs include a 1 bp fee and are measured from the middle price at the start.

## Slower orders, larger orders, a position limit

| | Trade now | Equal slices | Model | Model over slices, 95% interval |
|---|---:|---:|---:|---:|
| 1 BTC, 50 ms to arrive | 1.203 | 1.021 | 0.935 | 0.063 to 0.106 |
| 1 BTC, 100 ms | 1.207 | 1.022 | 0.938 | 0.062 to 0.103 |
| 1 BTC, 250 ms | 1.205 | 1.023 | 0.946 | 0.058 to 0.094 |
| 10 BTC, 50 ms | 1.440 | 1.074 | 1.005 | 0.052 to 0.088 |
| 1 BTC, position capped at 80% | 2.932 | 2.817 | 2.747 | 0.051 to 0.086 |

At 10 BTC, "trade now" stops being one trade. It was partly filled 6 times per order on average and took 31 seconds to finish.

With the cap, the last 20% never trades. The missing part is charged 10 bp, which is my assumption, so compare that row only across policies.

## What the simulator does

- It rebuilds the order book from OKX's archive with the [first study's reader](../execution/cpp/book.hpp).
- Orders leave after seeing a book that is 50 ms old and arrive later. They take what is shown within 1 bp of the best price. The rest is cancelled and tried again.
- What I take stays gone until the recording changes that price.
- No order goes out when prices are over a second old or the book is broken.
- The final attempt may pay up to 10 bp. Anything still missing is charged 10 bp.

A [second version in Python](tests/reference.py), written separately, gives exactly the same fills on three deliberately messy markets.

**This is a simulation, on dates I had already used** for a [different question](../execution/README.md). That study's locked results are unchanged. I wrote [the protocol](protocol.json) before running this one. The model learned from September only.

## Run it

The tests are offline. They need the [execution engine](../execution/README.md#run-it) built first. From this folder:

~~~powershell
python -m pip install -r requirements.txt --extra-index-url https://download.pytorch.org/whl/cpu
cmake -S . -B build -DCMAKE_CXX_COMPILER=g++ -G Ninja
cmake --build build
python -m pytest -q
~~~

The full run also needs the [Parquet inputs](../walkforward/README.md#run-it) and the seven raw archives from OKX, which aren't in the repository.

~~~powershell
python study.py run
python study.py report
~~~

## Limits

- Seven days. The interval rests on few independent stretches, so treat it as a rough guide.
- Nobody reacts to my orders. That flatters the 10 BTC case most.
- Every slice takes the price on offer. I didn't test resting orders, which can't be judged without knowing the queue.

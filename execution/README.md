# Does the futures market help time a spot bitcoin order?

**Answer: no.** On two locked days, adding futures data changed 8 to 9% of the decisions and saved 0.0001 bp per order. An order costs about 1 bp, so this is nothing.

| Held-out days, 10 and 11 October 2026, 34,534 decisions | Mean cost, bp | Mean of the worst 5%, bp |
|---|---:|---:|
| Trade now | 1.0094 | 1.1188 |
| Always wait one second | 1.0093 | 1.5908 |
| Half now, half later | 1.0077 | 1.3214 |
| Model using spot only | 0.9964 | 1.2260 |
| Model using spot and futures | 0.9963 | 1.2243 |

One basis point (bp) is 0.01%. Costs include an assumed 1 bp fee. The two days disagree on the sign: futures saved 0.0008 bp on the first and lost 0.0007 bp on the second.

The spot order book did help. Choosing when to wait from spot data alone was 0.013 bp cheaper than trading at once, about $0.13 per $100,000. The price is a worse bad case: the most expensive 5% of orders cost about 0.11 bp more.

![Saving from futures information at 25 pairs of feed delays](reports/delay.png)

The [prediction](reports/prediction.md) was committed before the two days were downloaded: a futures saving within 0.002 bp of zero, and a spot model that is cheaper on average with a worse tail. Both held. The [two-page note](reports/note.md) has the method, the checks and what I would do next.

A desk must trade 0.01 BTC on OKX spot, now or one second from now. One model decides from the spot order book alone. A second also sees the BTC perpetual futures book. The question is whether the second one pays less on the same orders. The rules were fixed beforehand in [week1-protocol.json](../week1-protocol.json).

## Later work

- [Release 2](release2/README.md) repeats the test on six later weeks and carries the same models to ETH. It finds a futures saving that is real, very small, and gone when futures data arrives 50 ms later than spot data.
- [Live session](live/README.md) works an order through a feed that drops, stalls and disconnects, under risk limits. It also has the speed measurements and the Linux results.

## How it works

| Part | Role |
|---|---|
| [cpp/book.hpp](cpp/book.hpp) | C++20 order book and sampler. Integer prices and sizes, strict parsing, explicit rule for events at the same millisecond |
| [reference.py](reference.py) | Slow, separately written version that must agree with the C++ exactly |
| [data.py](data.py) | Downloads, checks and replays each day |
| [audit.sql](audit.sql) | Rules the samples must pass, such as no data from after a decision |
| [model.py](model.py) | Features, ridge regression, five policies and paired costs |
| [study.py](study.py) | Runs the stages and locks the final test days |
| [plot.py](plot.py) | Draws the figure |

## Run it

From this folder, with Python 3.13, CMake and a C++20 compiler:

~~~powershell
python -m pip install -r requirements.txt
cmake -S . -B build -DCMAKE_CXX_COMPILER=g++ -G Ninja
cmake --build build
python -m pytest -q
~~~

Then the study, in order:

~~~powershell
python study.py prepare dev
python audit.py 2026-10-05 2026-10-06 2026-10-07 2026-10-08 2026-10-09
python study.py develop
python study.py freeze
python study.py prepare holdout
python study.py holdout
python study.py secondary
python plot.py
~~~

`freeze` records a digest of the code, protocol and models. `holdout` refuses to run if any of them changed, and refuses to run twice.

## Choices the protocol left open

- Directional features, such as book imbalance and recent returns, enter only multiplied by the order side. Buying and selling are therefore treated as mirror images.
- Depth is described as the side the order takes from and the side it would join, both in logs.
- If either feed is over one second old, every policy trades immediately, including the ones that ignore futures. All policies then face the same orders.
- Features need 60 seconds of history, so the first minute of each day is dropped.
- For the delay grid, models are refitted at each pair of delays.

## Limits

- The final test is one weekend. It can describe those two days and nothing more.
- Delays are assumptions. The archive does not say when anyone received a message.
- The study was run on Windows. The code and its tests also pass on Ubuntu 24.04, on every push.
- Orders are simulated against displayed size, with no reaction from other traders.

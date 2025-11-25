# Can futures prices tell us when to trade bitcoin?

Suppose you need to buy or sell 0.01 BTC on OKX. You can trade now or wait one second. Does it help to watch the futures market as well as the prices people are offering for bitcoin itself?

**It made almost no difference over the weekend I tested.** Adding futures data changed the timing of 8 to 9% of orders. It saved 0.0008 basis points per order on 10 October 2026 and cost an extra 0.0007 on 11 October. The average saving was just 0.0001 basis points.

## What each approach cost

I compared five approaches at 34,534 decision times. Each time I simulated both a buy and a sell. One basis point (bp) is 0.01%, or $1 per $10,000 traded. All costs include an assumed 1 bp fee.

| When to trade | Average cost (bp) | Average for the costliest 5% (bp) |
|---|---:|---:|
| Trade now | 1.0094 | 1.1188 |
| Wait one second | 1.0093 | 1.5908 |
| Half now, half later | 1.0077 | 1.3214 |
| Model using spot only | 0.9964 | 1.2260 |
| Model using spot and futures | 0.9963 | 1.2243 |

The spot order book lists how much bitcoin people want to buy or sell at each price. Using that information to decide when to wait saved 0.013 bp on average compared with trading immediately, or about $0.13 per $100,000 traded. But when prices moved against the order, waiting could get expensive. For the costliest 5% of orders, the spot model paid about 0.11 bp more on average.

## What I checked

I set the [rules](../week1-protocol.json) in advance. On 24 December 2026, before downloading the two test days, I recorded [my prediction](reports/prediction.md). I expected the saving from futures to be within 0.002 bp of zero. I also expected the spot model to lower average costs but raise costs for the most expensive orders. Both predictions held for this weekend.

I then varied the delay on each price feed. Each dot shows the saving from adding futures data for one pair of delays. All 25 results fell within the predicted range.

![Saving from futures information at 25 pairs of feed delays](reports/delay.png)

The [study note](reports/note.md) explains how the models made each decision, what else I checked and what I would try next.

## Later work

- [The six-week study](release2/README.md) repeated the test on later dates and tried the same models on ETH. The small saving from futures was hard to distinguish from zero when the futures feed lagged the spot feed by 50 ms.
- [The trading session simulator](live/README.md) tests how the program handles missing prices and lost connections while staying within its trading limits. It includes speed measurements on Windows and Linux.

## How it works

| Part | Role |
|---|---|
| [cpp/book.hpp](cpp/book.hpp) | Rebuilds the order book in C++20. Checks each message, stores prices and sizes as integers, and handles updates that share a timestamp |
| [reference.py](reference.py) | Repeats the calculation in Python so the tests can check the C++ results exactly |
| [data.py](data.py) | Downloads, checks and replays each day |
| [audit.sql](audit.sql) | Checks the samples for errors such as using a price that arrived after the decision |
| [model.py](model.py) | Builds the inputs, fits the two models and compares all five approaches on the same orders |
| [study.py](study.py) | Runs each stage and keeps the test days separate from training |
| [plot.py](plot.py) | Draws the figure |

## Run it

I ran the study on Windows. GitHub Actions runs the tests on Ubuntu 24.04 when the study files change.

Run these commands from `execution/` with Python 3.13 and CMake. The example uses Ninja and a C++20 compiler (`g++`).

~~~powershell
python -m pip install -r requirements.txt
cmake -S . -B build -DCMAKE_CXX_COMPILER=g++ -G Ninja
cmake --build build
python -m pytest -q
~~~

The repository includes the [saved results](reports/holdout.json). For a full rerun, work in a separate copy and move its `reports/` folder and `manifest.json` aside first. The study stops if it finds an existing lock or test result. Run the stages in order.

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

`freeze` saves the fitted models and records checksums for the study code, rules and development data. Before running the final test, `holdout` checks the code and rules against those checksums. It uses the saved models and refuses to overwrite an existing test result.

## Choices the protocol left open

- A rising price makes waiting more expensive for a buyer and cheaper for a seller. The model reverses the sign of recent price moves and order book imbalances for sells.
- For a buy, the model measures how much is available to sell and how much other buyers want. For a sell, it reverses those roles. It uses the logarithm of each quantity.
- If either feed is more than one second out of date, all five approaches trade immediately. This keeps the comparison on the same orders.
- Each day starts with a minute of data to calculate the inputs. The first decision comes after that minute.
- I refitted both models for each pair of feed delays.

## Limits

- The test covers one weekend. Results could differ on weekdays or in a faster market.
- The archive does not say when a trader received each update. I had to assume a delay for each feed.
- The simulation fills orders at the available prices and quantities. It leaves out how other traders might react.

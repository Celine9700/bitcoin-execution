# Does the futures market help time a spot bitcoin order?

**Status: built and tested, no result yet.** The study has not been run on its real data. Every test so far uses invented markets or a single day from the earlier [pilot](../pilot/).

A desk must trade 0.01 BTC on OKX spot, now or one second from now. One model decides from the spot order book alone. A second also sees the BTC perpetual futures book. The question is whether the second one pays less on the same orders. The rules were fixed beforehand in [week1-protocol.json](../week1-protocol.json).

## How it works

| Part | Role |
|---|---|
| [cpp/book.hpp](cpp/book.hpp) | C++20 order book and sampler. Integer prices and sizes, strict parsing, explicit rule for events at the same millisecond |
| [reference.py](reference.py) | Slow, separately written version that must agree with the C++ exactly |
| [data.py](data.py) | Downloads, checks and replays each day |
| [audit.sql](audit.sql) | Rules the samples must pass, such as no data from after a decision |
| [model.py](model.py) | Features, ridge regression, five policies and paired costs |
| [study.py](study.py) | Runs the stages and locks the final test days |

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
- Orders are simulated against displayed size, with no reaction from other traders.

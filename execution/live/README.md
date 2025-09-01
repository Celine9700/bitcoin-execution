# Trading through a feed that breaks

This works one large order through a recorded bitcoin order book while the data feed drops messages, repeats them, stalls or disconnects. The client has to notice, stop, recover and carry on without breaking its limits. Everything runs on the recording's own clock, so the same input always gives the same orders. No order goes to an exchange.

## What it protects against

| Problem | Response |
|---|---|
| A message is missing | Each update names the one before it. On a mismatch the client stops, asks for a new snapshot and rebuilds |
| The snapshot is lost too | It asks again after a second |
| A message arrives twice | Ignored |
| Data is late | No new order when the latest data is over one second old, even if the connection looks healthy |
| The connection drops | Anything still in flight on it is discarded, including old snapshots |
| An order's outcome is unknown | Nothing else is sent until the report arrives |
| The position limit is near | The order is cut to the room left, or not sent |
| Part of an order fills | The rest is cancelled, and a later order picks it up |
| Time runs out | The last five seconds accept a slightly worse price. Whatever is missing is reported |

At the end, the client's position and cash must equal the exchange's own record, and its book must match the exchange's level by level.

## Speed

Time for every single message, over the first million of 8 October 2026, a busy day. Middle of five runs on an Intel i7-1370P laptop:

| Nanoseconds per message | p50 | p95 | p99 | Messages per second |
|---|---:|---:|---:|---:|
| Spot, Windows | 415 | 1,987 | 5,076 | 1.40 million |
| Spot, Linux | 429 | 1,982 | 5,128 | 1.35 million |
| Perpetual, Windows | 528 | 3,137 | 8,676 | 0.96 million |
| Perpetual, Linux | 513 | 3,077 | 8,699 | 0.97 million |

This covers reading the text, updating the book and computing what a decision needs. That last step takes about 24 ns. The other two share the rest about evenly at the median, and slow messages are slow because they carry many price changes.

A whole day of 4.0 million spot messages replays in 8.6 seconds with a **peak memory of 4.1 MB**. That time includes unpacking the archive. Linux ran inside Windows (WSL2) and gave the same checksum of book contents.

These are the times to process a message already in memory. They leave out the network, so they are not exchange latency. The slowest single message took between 0.2 and 4 ms, which is the operating system interrupting the program.

## Run it

~~~powershell
cmake -S . -B build -DCMAKE_CXX_COMPILER=g++ -G Ninja
cmake --build build
ctest --test-dir build
python -m pytest -q
~~~

The tools read the exchange's raw lines from standard input:

~~~text
stream BTC-USDT buy <size> <start ms> max_position=... fault=cut:<at ms>:<length ms>
latency each BTC-USDT 1000000
latency memory BTC-USDT
~~~

## How it is checked

- Hand-worked cases for each row of the first table.
- 300 random sessions with up to eight faults each, about 13,000 orders. Every order must have used a correct book, respected both limits and waited for the previous report.
- 20 bugs planted on purpose, one at a time. The tests caught all of them.
- A separate reviewer's tests found five bugs that mine had missed: an overflow when no position limit is set, a lost first snapshot, an old snapshot arriving during an outage, a refusal arriving during a second outage, and negative delays being accepted. Each is now a test.
- Running on real data exposed one more: the replay used the same displayed size twice. Size the session takes now stays gone until the recording next reports that price.

## Limits

- Only orders that trade at once are simulated. Resting orders need the queue position, which this data does not have.
- Other traders do not react. For large orders, real costs would be higher.
- Sequence numbers are added during replay, because the archive does not include them.
- When a price is reported again, all its size counts as new. That can still be too generous.

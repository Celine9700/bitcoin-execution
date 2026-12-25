# How fast is it?

Measured in December 2026 on my laptop, an Intel i7-1370P with Windows 11, g++ and Python 3.13. These are processing times. None of them includes a network, so they are not trading latency.

| Program | What is timed | Median |
|---|---|---:|
| [Order book](execution/live/README.md#speed) | One spot message: read it, update the book, compute the inputs | 415 ns |
| | One perpetual futures message | 528 ns |
| [Decision, ridge](walkforward/README.md) | One prediction, called from Python | 5 µs |
| Decision, neural network | | 206 µs |
| Decision, boosted trees | | 1,239 µs |

Slow cases matter too. One spot message in a hundred takes over 5 µs and one tree prediction in a hundred over 4 ms.

| Whole job | Time |
|---|---:|
| Replay a day of 4.0 million spot messages | 8.6 s |
| Turn 93 days of samples into Parquet, check them with DuckDB and build the inputs | 25 s |
| Fit and score three models over eight folds, 1.9 million test orders | 6 min |

## Repeat them

~~~powershell
cd walkforward
python walk.py report
~~~

The [live simulator](execution/live/README.md#speed) explains what the order book timing covers. The decision times come from the command above, which needs [local data](walkforward/README.md#run-it).

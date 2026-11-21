# How fast is it?

Measured in December 2026 on my laptop, an Intel i7-1370P with Windows 11, g++ and Python 3.13. These are processing times. None of them includes a network, so they are not trading latency.

| Program | What is timed | Median |
|---|---|---:|
| [Order book](execution/live/README.md#speed) | One spot message: read it, update the book, compute the inputs | 415 ns |
| | One perpetual futures message | 528 ns |
| [Decision, ridge](walkforward/README.md) | One prediction, called from Python | 5 µs |
| Decision, neural network | | 206 µs |
| Decision, boosted trees | | 1,239 µs |

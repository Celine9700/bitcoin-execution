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
| 1 BTC, 100 ms | 1.207 | 1.022 | 0.938 | 0.062 to 0.102 |
| 1 BTC, 250 ms | 1.205 | 1.023 | 0.946 | 0.058 to 0.094 |
| 10 BTC, 50 ms | 1.440 | 1.074 | 1.005 | 0.052 to 0.088 |
| 1 BTC, position capped at 80% | 2.932 | 2.817 | 2.747 | 0.051 to 0.086 |

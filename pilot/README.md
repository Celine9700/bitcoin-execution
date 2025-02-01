# One day of Bitcoin order-book replay

**Question.** If more BTC is displayed at the best bid than at the best ask, does the next second's price change favor a buy? How much remains after crossing the spread and charging a hypothetical fee?

**Finding.** At 100 ms of assumed delay, 36,878 of 43,198 windows had no midpoint change. Of the 6,320 that moved, 5,526 moved in the predicted direction. Reporting only the 87.4% conditional figure would hide the 85.4% of all windows that were flat. The average simulated spread-crossing result was only +0.04015 basis points before fees. Its break-even fee was approximately 0.02008 bp per side, under optimistic price-only assumptions.

## Data and method

The input was the [OKX BTC-USDT spot 400-level archive for August 31, 2025 UTC](https://static.okx.com/cdn/okx/match/orderbook/L2/400lv/daily/20250831/BTC-USDT-L2orderbook-400lv-2025-08-31.tar.gz) from the [historical data service](https://www.okx.com/historical-data). A single accessible day was chosen to test the pipeline. The local copy is about 110 MiB compressed. The pinned SHA-256 records the bytes used in this run.

1. Replay snapshots and incremental changes in file order. Replace displayed quantities, delete zero sizes and clear both sides on each new snapshot. Use integer prices in tenths of a USDT for this specific input. Reject nonpositive prices, crossed or empty books and time reversals.
2. Every two seconds take the last quote at or before the grid point. A larger best bid size gives a positive signal, a larger ask gives a negative one. Drop equal sizes. Do not change the signal while waiting.
3. At each simulated delay, compute the signed change from the entry midpoint to the midpoint one second later. To cross the spread, buy at the entry ask and sell at the exit bid for a positive signal. Reverse the sides for a negative signal. Divide by the entry midpoint and multiply by 10,000. One basis point is 0.01%.
4. Compare the same windows at all delays. Exclude a window if any sampled quote is more than one second old. The implementation waits for a later message to confirm that each cutoff is complete. A flat charge of 1 bp of entry notional at each leg subtracts 2 bp in total. This is a hypothetical sensitivity assumption. Actual fees depend on the venue and account.

| Delay | Signed midpoint change, bp | After crossing, bp | After 1 bp per side, bp |
|---:|---:|---:|---:|
| 0 ms | +0.05212 | +0.04288 | −1.95712 |
| 50 ms | +0.05080 | +0.04152 | −1.95848 |
| 100 ms | +0.04942 | +0.04015 | −1.95985 |
| 250 ms | +0.04656 | +0.03731 | −1.96269 |
| 500 ms | +0.04383 | +0.03460 | −1.96540 |
| 1,000 ms | +0.03824 | +0.02900 | −1.97100 |

The 3,898,892 messages included 1,440 snapshots. The longest observed gap was 900 ms. No complete window failed the staleness or tie filters. The script emits [results rounded to eight decimal places](results.json).

## Reproduce from the repository root

Python 3.11 or newer uses only the standard library. The last command also requires a C++20-capable g++ on PATH. No trading account, exchange credentials or order routing are involved.

~~~powershell
python -m unittest discover -s pilot -v
python pilot/replay.py
python -B pilot/cpp/check.py
~~~

The first replay downloads the archive if absent, verifies the pinned digest, streams the contents and writes results.json. Allow several minutes per full pass. Six Python unit tests cover book replacement and deletion, bad data, cutoff ordering, side signs, the spread, fees and staleness. The [C++20 verifier](cpp/README.md) independently samples and scores the same Python-generated best quotes. On the full day, counts matched across all six delays. The maximum absolute difference from the rounded Python report was 4.53 × 10⁻⁹ bp.

## Limits

This is a descriptive exercise with no training or held-out test. It assumes infinitesimal fills at displayed prices, enough inventory to sell and no market impact, borrowing, outages, partial executions or reaction to our own order. The archive does not establish local receive times, unique queue positions or sequence continuity. Execution delays are hypothetical. A single Sunday offers no reliable inference about another regime. No trade was placed.

The proposed follow-up asks whether a required spot order can be timed better with information from perpetual futures. That is a separate question from whether an extra round trip is profitable.

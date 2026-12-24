# Futures data and the timing of a spot bitcoin order

Celine Sana, December 2026

## Question

A desk has to trade 0.01 BTC on the OKX spot market. It can trade now or one second from now. Bitcoin perpetual futures are often said to move first. Does watching the futures order book lower the cost of the spot order, compared with watching the spot book alone?

## Answer

No. On two days that were locked until the study was frozen, futures data saved 0.0001 bp per order, against an average cost of 1.0 bp. It helped slightly on one day (0.0008 bp) and hurt slightly on the other (-0.0007 bp).

Spot data was useful by itself. The spot model paid 0.9964 bp, against 1.0094 bp for trading at once. Its bad cases were worse, because it waits about half of the time and the price sometimes moves away while it does.

## Method

**Data.** Full order-book messages for OKX BTC-USDT spot and BTC-USDT perpetual futures. Training used 5 to 8 October 2026, model choice used 9 October, and the final test used 10 and 11 October.

**Decisions.** Every five seconds the study prices both a buy and a sell, by rules fixed in [week1-protocol.json](../../week1-protocol.json). Each decision sees only messages at least 50 ms old, and the order reaches the market 50 ms later. Orders walk the displayed depth and pay an assumed 1 bp fee.

**Models.** Ridge regression predicts how much cheaper the order becomes after one second. It waits when the predicted change is favourable. The two models are identical except for the futures inputs, and are scored on the same orders.

**Engine.** The books are rebuilt in C++20 with integer prices and sizes. A one-day file of 3.9 million messages takes 7 seconds. A slower Python version, written separately, has to agree with it exactly.

## A likely reason

Futures did carry information. They raised the share of the price move the model explained by 0.2 to 0.35 percentage points in the training data. That small gain changed the choice for 8 to 9% of the orders, and those changes cancelled out in cost. One explanation is that the spot book already reflects most of what futures show. This study does not test that explanation.

## Checks

| Check | Result on held-out days |
|---|---|
| 25 pairs of feed delays, 0 to 500 ms, refitted each time | Saving between -0.0009 and 0.0007 bp |
| Futures data replaced with the previous day's, so that it cannot help | -0.00003 bp |
| Stricter rule for messages stamped at the same millisecond | 0.0001 bp |
| Fees of 0, 2 and 5 bp | Same saving, since fees cancel in the comparison |
| Six errors planted in the code on purpose | All caught by the tests |

## What this does not show

- Two weekend days cannot say much about other periods, above all about sharp moves on a working day.
- Delays are assumed. The archive does not record when a trader would have received each message.
- Nothing here includes the effect of the order on other traders. At 0.01 BTC that is small, and for larger orders it is not.
- Waiting longer than one second, or for orders that take many seconds to fill, is a different question.

## Next

Repeat the test on days chosen in advance for high futures volume, with larger orders that use several price levels. That is where futures have the best chance of leading by enough to matter.

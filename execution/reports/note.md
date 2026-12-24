# Should I wait a second to trade bitcoin?

Celine Sana, December 2026

## What I wanted to know

If futures prices move first, could they help me decide whether to trade bitcoin now or wait one second? I compared two models on simulated orders to buy or sell 0.01 BTC on OKX. Both saw the bids and offers for bitcoin on the spot market. Only one also saw bids and offers for bitcoin perpetual futures.

## What happened

**The extra information barely changed the average cost.** One basis point (bp) is 0.01% of the order value. On 10 October, the model with futures data saved 0.0008 bp per order. On 11 October, it paid 0.0007 bp more. The average saving was 0.0001 bp on an order that cost about 1.0 bp.

The bigger difference was between trading immediately and letting the spot model decide. The model waited about half the time. It paid 0.9964 bp on average, compared with 1.0094 bp for trading immediately. Sometimes the price moved the wrong way during that second. For the most expensive 5% of orders, the model paid 1.2260 bp on average, compared with 1.1188 bp for trading immediately.

## How I tested it

I trained both models on OKX order book updates for BTC-USDT spot and perpetual futures from 5–8 October 2026. I used the 9 October data to choose the settings. Before downloading the final two days of data, 10 and 11 October, I saved the settings and [wrote down my prediction](prediction.md).

Every five seconds I simulated a buy and a sell under the same [rules](../../week1-protocol.json). Each model saw only updates at least 50 milliseconds old. After the model chose to trade, the order took another 50 milliseconds to reach the exchange. The simulation filled the order at the best available price, moving to the next price if needed, and added a 1 bp fee.

Both models used ridge regression to estimate how much waiting one second would change the cost. They waited only when they expected to pay less. I compared their costs on the same orders and gave each test day equal weight.

The C++20 program rebuilds each order book using integers for prices and quantities. It took 7 seconds to replay one day with 3.9 million messages. The tests check its output against a slower, independently written Python version.

## Why the saving might be so small

In training, futures data raised the share of price movements the model could explain by 0.2 to 0.35 percentage points. On the test weekend, the models disagreed about when to trade on 8 to 9% of orders. The savings on some orders nearly cancelled out the extra costs on others.

The spot market may already have reflected most of the information in futures prices. This test cannot tell us whether that was the reason.

## Checks

| What I changed | What happened on the test weekend |
|---|---|
| Refit both models for 25 pairs of feed delays from 0 to 500 ms | Savings ranged from -0.0009 to 0.0007 bp |
| Used the previous day's futures data | Saving of -0.00003 bp |
| Applied a stricter rule to updates with the same timestamp | Saving of 0.0001 bp |
| Tried fees of 0, 2 and 5 bp | Savings stayed the same because both models paid the same fee |
| Deliberately introduced six errors in the code | The tests caught all six |

## What this does not show

- The results cover one weekend. They tell us little about a weekday with sharp price moves.
- The archive does not record when a trader received each message, so I had to assume the delays.
- The simulation ignores how other traders might react to an order. That could matter more for larger orders.
- I only tested a one-second wait. Larger orders that take several seconds to fill would need a separate test.

## Next

I would choose days with heavy futures trading in advance and try larger orders that need several price levels to fill. Would an early move in futures prices make a bigger difference then?

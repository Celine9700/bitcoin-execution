> **Git practice** · This branch uses fictional dates from January 2025 through December 2026. The work was recorded on December 24 and 25, 2026. [See the actual project history](https://github.com/Celine9700/bitcoin-execution/commits/main/).

# When is it worth waiting to trade bitcoin?

If I need to buy 0.01 BTC, is it worth waiting a second for a better price?

I replayed six weeks of order book updates from OKX to find out. Waiting a second on every order cost almost exactly the same as trading right away.

The spot order book shows how much bitcoin people want to buy or sell at each price. Using that information to decide *when* to wait saved **$5.33 per million dollars traded** compared with trading right away.

The spot model cut the average cost every day for 42 days. For the most expensive 5% of bitcoin orders, though, the average cost rose from $216 to $343 per million.

**Average execution cost per $1 million traded**

| Execution strategy | All BTC orders | All ETH orders | Costliest 5% of BTC orders |
|---|---:|---:|---:|
| Right away | $103.13 | $107.84 | $216 |
| One second later | $103.16 | $107.90 | $452 |
| Half now, the rest one second later | $102.52 | $106.28 | $300 |
| Spot model | $97.79 | $102.48 | $343 |
| Spot model with futures data | $97.49 | $102.19 | $341 |

Every five seconds I simulated a buy and a sell separately. I measured each trade against the midpoint between the best bid and offer at the time of the decision. On bitcoin, the spot model beat that midpoint by $2.21 per million on average. Subtracting that from the assumed $100 fee gives the $97.79 in the table.

I trained the models on September 2026 bitcoin data and picked the settings in October. The test ran from November 1 to December 12 and covered 1.45 million orders per coin. I used the same models for ether, with each order set to 0.344052 ETH to match the value of 0.01 BTC at the October 25 close.

These were small orders on one exchange. The replay can't tell me how other traders would have reacted to them.

## The four studies

All dollar amounts below are per $1 million traded. Each study uses its own sample of simulated orders.

| Study | Main finding | Sample |

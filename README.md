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
|---|---|---|
| [Adding futures prices](#was-the-futures-feed-worth-it) | Futures data saved an extra **$0.31** over the spot model, below my $2 target. | 1.45 million BTC orders over 42 days set aside for testing |
| [Comparing three models](#would-a-bigger-model-do-better) | Ridge regression cost **$97.41** on average, the neural network $97.45 and boosted trees $97.52. | 8 weekly tests on 56 days used in earlier studies |
| [Splitting a large order](#what-if-the-order-is-bigger) | Equal slices saved **$18** on average. The worst 5% of orders cost $1,337 on average, up from $257. | 4,004 orders of 1 BTC each over 7 previously studied days |
| [Setting a risk limit](#can-i-limit-the-bad-outcomes) | The average cost of the worst 5% fell from **$164.90 to $130.16**. Average savings across all orders fell from $4.21 to $0.83. | 34,534 orders of 0.01 BTC each on October 9, 2026 |

I placed no live orders for any of this.

## Was the futures feed worth it?

In the [first weekend test](execution/README.md), watching bitcoin perpetual futures saved less than a cent per million. Before downloading the six weeks of data, I [wrote down my guess](execution/release2/reports/prediction.md) that the saving would be within 20 cents of zero.

I underestimated it. The extra feed saved 31 cents per million, with a 95% interval of 18 to 46 cents. I'd set $2 as the minimum that would make it worth using.

The archive timestamps each update, but it can't tell me when I'd have received it. Those 31 cents assume both feeds took 50 milliseconds to reach me. When I gave the futures feed an extra 50 milliseconds of delay and refitted the models, the saving fell to about 2 cents.

The [six-week study](execution/release2/README.md) has the full delay table and the [daily results](execution/release2/reports/test.json).

## Would a bigger model do better?

The six-week test used ridge regression, which adds up the inputs with a weight on each one. It can't learn that two signals matter only when they appear together. Boosted trees and neural networks can, so I tried both.

I refitted all three every week for eight weeks. Each time, a model trained on 28 days, picked its settings on the next 7 and was scored on the 7 after that. It never saw a test week while it was learning.

| Cost per $1 million traded, 56 test days | Average | Costliest 5% of each day |
|---|---:|---:|
| Right away | $102.70 | $182 |
| One second later | $102.74 | $367 |
| Half now, the rest one second later | $102.15 | $250 |
| Ridge regression | $97.41 | $274 |
| Boosted trees | $97.52 | $274 |
| Neural network (PyTorch) | $97.45 | $268 |

**Ridge had the lowest average cost.** Compared with it, the trees cost 10 cents more per million and the network 4 cents more. Both 95% intervals include zero. The trees beat ridge on 28 of the 56 days. So did the network. I'd set $2 as the smallest difference worth caring about.

**Slow data hurt more than a simple model did.** I gave the same fitted models prices that were older than they expected:

| Extra delay | Ridge saves | Trees save | Network saves |
|---|---:|---:|---:|
| None | $5.28 | $5.18 | $5.24 |
| 50 ms | $4.71 | $4.71 | $4.75 |
| 200 ms | $3.90 | $3.95 | $3.94 |
| 450 ms | $3.10 | $3.06 | $3.06 |

The [data pipeline](walkforward/pipeline.py) behind this stores 93 days of samples as Parquet files and builds 17 inputs per order with Polars. DuckDB then checks 14 rules, such as no price from after the decision.

These dates aren't new. My earlier tests had already used all of them, so I treat this as exploration. I also tried only three settings per model. The [full comparison](walkforward/README.md) has the method, tests and commands.

## What if the order is bigger?

An order for 0.01 BTC barely touches the market. One for 1 BTC can use up everything on offer at the best price. The usual answer is to cut it into pieces.

I simulated 4,004 orders to buy or sell 1 BTC between October 5 and 11, 2026. Each had five minutes to finish, and I handled it in three ways:

- **All at once.** Trade the whole amount, then keep trying for anything that's missing.
- **Equal slices.** Trade one thirtieth every ten seconds.
- **Timed slices.** Do the same, but let a model trained on September data hold a slice back for five seconds.

| Cost per $1 million traded | Average | Costliest 5% | Costliest 1% |
|---|---:|---:|---:|
| All at once | $120 | $257 | $384 |
| Equal slices | $102 | $1,337 | $2,231 |
| Timed slices | $93 | $1,341 | $2,245 |

**Slicing saved $18 on average and made the bad orders five times as expensive.** It avoids using up the best prices, but the order stays open for five minutes while the market moves. The model saved about another $9, with a 95% interval of $6 to $11. It didn't help with the bad orders.

I repeated the test with slower and larger orders:

| Average cost per $1 million | All at once | Equal slices | Timed slices |
|---|---:|---:|---:|
| 1 BTC, order takes 50 ms to arrive | $120 | $102 | $93 |
| 1 BTC, 250 ms | $120 | $102 | $95 |
| 10 BTC, 50 ms | $144 | $107 | $100 |

At 10 BTC, "all at once" took 31 seconds on average because the book kept running out.

Each piece acts on prices that are 50 milliseconds old and takes only what's on display close to the best price. The rest is cancelled and tried again. Nothing is sent when the prices are over a second old. I also ran a version that could never hold more than 80% of the order. The [study](schedule/README.md) has that result and every rule.

This is one week of data that I'd already used for another question, and nobody in the simulation reacts to my orders.

## Can I limit the bad outcomes?

Waiting for a better price saved money on average, but it made the most expensive orders cost more. How much of the saving could I keep if I put a limit on that extra cost?

I trained the spot model on October 5–6 and used October 7–8 to set the trading rules. For each order, the model could trade immediately, split the order in half or wait one second. I compared those choices on **34,534 simulated orders of 0.01 BTC each on October 9, 2026**.

**Results per $1 million traded**

| Strategy | Average savings vs. trading immediately | Average cost of the most expensive 5% of orders |
|---|---:|---:|
| Trade immediately | $0.00 | $128.80 |
| Spot model without a risk limit | $4.21 | $164.90 |
| Spot model with a risk limit | $0.83 | $130.16 |

**The risk limit kept about 20% of the average savings.** It reduced the average cost of the worst 5% by $34.74 per million, bringing it within $1.36 of immediate execution.

The last column measures **expected shortfall**. I ranked each strategy's orders by cost and averaged the most expensive 5%. During calibration, I used a [linear program](research/methods.md#conservative-linear-program-and-certificate) to keep that average within $2.50 per million of immediate execution. Individual orders could still cost more.

With the limit in place, the model traded immediately about 94% of the time. [The comparison](research/README.md#a-required-btc-spot-order) covers one day, so it leaves open how well the rule would work in other market conditions.

## A bug I ran into

The [order simulator](execution/live/README.md) once let me buy the same coins twice. My first order took everything on offer at a price, but the recording still showed those coins for sale. The simulator now keeps track of how much it has used until the next update at that price.

## Mistakes I found on a second look

I found three problems in the first weekend study. A read error could make a partial file look complete. A check that used yesterday's futures prices could pair them with a stale spot price. When the day's first update landed exactly on the cutoff, one timing check counted it too early.

I kept the original code unchanged so anyone can verify what I ran. The [separate patch](audit/execution-next.patch) fixes all three problems. The [audit](audit/findings.md) explains how I tested the fixes.

## Run the order book tests

These commands build the [C++ order book](execution/cpp/book.hpp) and check it against a [Python implementation](execution/reference.py). I used Python 3.13, CMake, Ninja and g++ with C++20 support.

~~~powershell
python -m pip install -r execution/requirements.txt
cd execution
cmake -S . -B build -DCMAKE_CXX_COMPILER=g++ -G Ninja
cmake --build build
ctest --test-dir build --output-on-failure
python -m pytest -q
~~~

The tests run offline. If the pilot archive is missing, pytest skips the two tests that use it. Repeating the full six-week study streams 86 GB.

| Folder | What's inside |
|---|---|
| [execution](execution/README.md) | The first weekend test, the [six-week test](execution/release2/README.md) and the [live simulator](execution/live/README.md) |
| [walkforward](walkforward/README.md) | Polars, Parquet and DuckDB pipeline, and three models compared week by week |
| [schedule](schedule/README.md) | Five-minute orders in C++, checked against a second version in Python |
| [research](research/README.md) | Orders with a cap on bad outcomes |
| [pilot](pilot/README.md) | The first one-day experiment |
| [audit](audit/findings.md) | Mistakes found on a second look, with tests |

[Speed measurements](BENCHMARKS.md) are on their own page.

## License

Copyright 2026 Celine Sana. The original source code, tests and build files are licensed under the [Apache License 2.0](LICENSE), subject to the scope below. See [NOTICE](NOTICE).

The license excludes the research optimizer in `research/tail_policy.py`, manuscripts and their supporting files, documentation, data, reports, figures and third-party material. The author reserves rights in her excluded work. Third-party materials retain their own terms.

## Related projects

- [Can liquidity providers on Uniswap make money?](https://github.com/Celine9700/uniswap-liquidity-risk)
- [Option prices and a bitcoin volatility surface](https://github.com/Celine9700/bitcoin-volatility-surface)
- [Why did the simpler crypto portfolio lose less?](https://github.com/Celine9700/crypto-portfolio-rebalancing)

The code history includes a Git practice exercise with simulated dates. The project was originally recorded on December 24 and 25, 2026.

Celine Sana

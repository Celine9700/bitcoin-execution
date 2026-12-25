# Measuring the value of a delayed decision

## Research position

The two experiments share a testable question. How much improvement over a simple feasible policy survives delayed information, costly action and an operational constraint? The assets, outcomes and clocks differ. Estimate each improvement separately. Pooling their returns would have no economic interpretation.

The [exploratory results](README.md) favor developing the liquidity study first. The difference between an unconstrained exit and an availability commitment changes the research question. The order study provides a useful test of whether apparently informative data actually change a decision enough to matter.

## Liquidity under a participation requirement

[Fan et al.](https://doi.org/10.4230/LIPIcs.AFT.2023.25) already model costly dynamic allocation. [Agarwal and Gobet](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5422975) analyze optimal exit under a stochastic model. [Sadeghi et al.](https://arxiv.org/abs/2609.37963v2) report an active–passive gap across concentrated liquidity pools. [Likassi](https://doi.org/10.2139/ssrn.6748740) studies toxicity features and tail performance at hourly frequency. These precedents make a generic claim about predicting adverse flow insufficient. The candidate contribution is to measure the remaining value of **timing** when an operator owes liquidity, faces inclusion delays and must cover the inventory difference on return.

### Accounting and information

Let $x_i$ equal one if the position is active during block $i$. Let $r_i$ be the signed USD value of a share of that block's swap flows, including fees net of the protocol share, marked 12 seconds after each trade. The position's own liquidity dilutes its share. Let $q_i$ be the ETH quantity corresponding to the range immediately before block $i$, $p_i$ the prior block's available ETH price, and $g_i$ the estimated gas cost at the effective block. With paired exit and return blocks $(j,i)$, the daily score is

$$
R(x)=\sum_i x_i r_i-\sum_{i>0}g_i|x_i-x_{i-1}|-
10^{-4}\sum_{(j,i)}p_i|q_i-q_j|.
$$

A terminal exit has no re-entry charge. Each new day resets the position, so cross-day financing and re-entry costs are absent. This flow score differs from terminal wealth and from the continuous-time loss-versus-rebalancing benchmark in [Milionis et al.](https://arxiv.org/abs/2208.06046v6). A serious capital-allocation study would reconcile token balances, external hedges, fees, hedge slippage, funding and liquidation cash flows against an explicit alternative portfolio.

At block $t$ a ridge model predicts the sum over $t+2,\ldots,t+26$. The fixed penalty is 0.01. Training uses only complete labels whose last mark is strictly before the UTC day boundary. The model sees exchange bars ending by the estimated block time plus four seconds, gas, price discrepancies, volume and fully matured historical markouts. The clock propagates forward conservatively across blocks without events. The ledger charges actual simulated switching costs when the decision takes effect. The unrestricted signal compares the forecast with positive and negative **current** gas. Inside that band it retains its prior target.

### A causal service constraint

For an illustrative minimum $u=0.8$, require $\sum_{i=0}^{k-1}x_i\ge uk$ for every prefix of length $k$. The controller tracks $C_k=5\sum_{i<k}x_i-4k$. Active blocks add one credit. Inactive blocks consume four. Two opening blocks are already committed. A 25-block pause requires 100 credits before the first inactive block and at least one active block since the previous pause.

**Feasibility.** By induction, credit cannot become negative. Each pause starts with enough credit for its entire duration, while all remaining blocks add credit. Day-end truncation preserves the prefix property. This construction needs no advance knowledge of the day's block count. The calendar pauses whenever eligible. The forecast policy additionally requires a predicted loss exceeding twice currently estimated gas. Its decision threshold omits future inventory cost, which is charged in evaluation.

Active here means the position is posted. The range can move out of the money. A real liquidity commitment should measure in-range depth and executable size at specified distances from the reference price. The 80% example was added after viewing the initial replay. It is a hypothesis generator.

### Hindsight bounds

For zero-based blocks, $B_i$ is the best accumulated score through block $i-1$ ending active. Before the delay $d$, set $B_i=\sum_{k<i}r_k$. For $i\ge d$ an exit banks $E_i=B_i-g_i$. An active state during block $i$ can continue or return from an earlier exit. Thus

$$
B_{i+1}=r_i+\max\left(B_i,\ \max_{d\le j<i}\{E_j-g_i-10^{-4}p_i|q_i-q_j|\}\right).
$$

The final value is $\max(B_n,\max_{d\le j<n} E_j)$. The empty maximum is $-\infty$. Every feasible path ending active has one of these predecessors. Conversely each predecessor constructs a valid path. This proves exactness under the stated reset, cost and delay conventions, in $O(n^2)$ time and $O(n)$ space. The [tests](tests/test_lp_study.py) compare the reconstructed path against exhaustive enumeration on short streams.

This is a perfect-information relaxation in the sense of [Brown, Smith and Sun](https://doi.org/10.1287/opre.1090.0796). The unrestricted oracle also relaxes the participation requirement. Its distance from ridge includes unpredictable future variation and, for quota policies, the cost of the relaxed constraint. The always-out policy begins in a different state.

### Pricing the cost of the commitment

We also bound the best hindsight path that meets the 80% requirement. This bound allows arbitrary pause lengths, making it valid for any qualifying 25-block rule. Let $A_k(x)=\sum_{i<k}x_i$ and $h_k=\lceil 4k/5\rceil$. For *any* nonnegative prices $\lambda_k$, the following inequality holds for every feasible path $y$.

$$
R(y)\le \max_x\left\{R(x)+\sum_{k=1}^n\lambda_k[A_k(x)-h_k]\right\}=U(\lambda).
$$

The slack term for $y$ is nonnegative. The maximum considers every possible path with the original opening delay, including $y$. To compute it, add the suffix sum $\sum_{k>i}\lambda_k$ to each active reward and subtract $\sum_k\lambda_k h_k$ from the dynamic program's value. The gas and inventory charges stay unchanged.

The [implementation](lp_study.py) uses column generation. Start with the always-active path. At each iteration, solve a small linear program over probabilities on paths already found, maximizing expected reward subject to $\mathbb{E} A_k\ge h_k$. Take its nonnegative dual prices and solve the unrestricted dynamic program with the adjusted rewards. Insert that path and keep the smallest upper bound, stopping at a mixture gap below $10^{-6}$ USD, a repeated path or 32 rounds. The bound remains valid if stopped early. The restricted mixture can combine paths that fail different prefixes, so its objective alone does not certify the best single path.

For a **lower bound on constrained hindsight**, shorten each absence from the start until cumulative inactive blocks at its end $k$ are at most $\lfloor k/5\rfloor$. This suffices because the end of an absence has the least participation credit. Recompute gas and inventory on the resulting single path and retain the best. It can see the future. The [enumeration tests](tests/test_participation.py) check both bounds against every possible schedule on short paths. Neither bound is an estimate of expected future earnings.

## Required spot execution under a tail budget

[Albers et al.](https://arxiv.org/abs/2108.09750) connect subsecond cross-market prediction with trading costs. Their [live execution study](https://doi.org/10.1080/14697688.2025.2515933) motivates a separate stress for adverse slippage. [Min et al.](https://arxiv.org/abs/2201.11962) optimize liquidation under conditional value at risk. [Shynkevich](https://doi.org/10.1016/j.econlet.2026.113026) motivates varying the clock within a second. The candidate question is whether a perpetual feed adds reliable value at an equal tail budget for a required order when time alignment and availability are uncertain.

### Decision experiment

A parent is one side of one origin. The 0.01 BTC order walks the displayed opposite book 50 ms after the decision or 1,050 ms after it. A split uses half at each arrival. Costs are signed basis points relative to the observed midpoint with a 1 bp fee on filled size and 10 bp cost on residual size. We add up to 0.005 bp per unit fraction scheduled late, even if that attempt fails. Monotonicity of both mean cost and upper-tail loss makes the maximum surcharge the adverse case. This stress does not model changes in displayed quantities or impact.

Fit two standardized ridge scores at a fixed penalty of 0.01. Each estimates waiting cost minus immediate cost. Cross six training-score bins with two volatility bins divided at the training 75th percentile. The model can choose an action distribution $p_{ca}$ for each cell $c$. Treat every randomized action as a possible realization on the order. Averaging the three costs first would understate the tail. Broken or stale required inputs force immediate execution. Unsupported cells with fewer than 50 eligible orders in any calibration panel also use immediate execution.

### Conservative linear program and certificate

For calibration day and feed scenario $s$, let $L_{ia}$ be order cost and $z_s$ the empirical 95th percentile of immediate cost. Use tail mass $m=0.05$. The [Rockafellar–Uryasev representation](https://doi.org/10.1016/S0378-4266(02)00271-6) gives

$$
\mathrm{ES}(L)=\min_z \left[z+\frac{1}{m}\mathbb E(L-z)_+\right].
$$

Holding $z_s$ fixed gives an upper bound for the policy and equality for immediate execution. Let $G_{sca}$ be the panel sum of $L_{i0}-L_{ia}$ in cell $c$ divided by the panel size. Let $H_{sca}$ be the similarly normalized sum of $[(L_{ia}-z_s)_+-(L_{i0}-z_s)_+]/m$. Forced orders have zero differences. Maximize $v$ subject to

$$
v\le G_s\cdot p,\quad H_s\cdot p\le b \quad \text{for every }s,\qquad p_c\in\Delta(A_c).
$$

Immediate execution gives a feasible solution for every nonnegative budget. The saved probabilities include the 0, 0.025, 0.05 and 0.10 bp budgets. Four scenarios per calibration day cover spot and perpetual delays of (50, 50), (50, 500) and (250, 250) ms with inclusive timestamps, plus (50, 50) ms excluding ties. The shifted decision clocks were reserved for sensitivity analysis.

For any scenario weights $\lambda\ge0$ with $\sum_s\lambda_s=1$ and tail prices $\mu\ge0$, a computable upper bound on **this program** is

$$
b\sum_s\mu_s+\sum_c\max_{a\in A_c}\sum_s(\lambda_s G_{sca}-\mu_s H_{sca}).
$$

Multiply the gain constraints by $\lambda_s$, add nonnegative budget slack priced by $\mu_s$, then maximize over each action simplex. The code recomputes this bound from solver multipliers and rejects a gap exceeding $10^{-8}$ bp. At $b=0.025$, the spot calibration optimum was 0.007312 bp and the augmented optimum was 0.007493 bp. These values describe the worst calibration panels.

**Limits of the certificate.** A fixed anchor can reject policies that satisfy the exact ES constraint. For example, with tail mass one half, immediate costs $(0,0,10,10)$ and delayed costs $(-20,8,8,8)$, waiting improves mean cost by four and ES by two. The anchor at zero assigns an extra charge of two. The [counterexample test](tests/test_tail_policy.py) prevents a claim of exact ES optimality. Bounds apply separately to each calibration panel. They do not automatically extend to a pooled distribution or a future day. Inspection recomputes each policy's exact empirical tail with fractional mass at ties. The metric is $\mathrm{ES}(L_p)-\mathrm{ES}(L_0)$, which differs from $\mathrm{ES}(L_p-L_0)$.

## What would warrant a submission?

1. **Choose one main claim before accessing new data.** For liquidity, test whether a delayed controller improves net marked flow over an exposure- and turnover-matched schedule subject to executable depth. For execution, test the incremental benefit of the futures feed after its actual incremental cost, under a common tail budget. The other experiment can serve as a separate study.
2. **Lock a fresh sample.** Exclude all pilot, development and inspected dates and any overlapping evaluations. Fix the universe, outages, denominator, protocol version, minimum useful effect, exact fees, terminal policy and number of trials. Estimate required calendar days from development-day variability and dependence, then fix the horizon. One inspection day cannot supply that variance estimate.
3. **Identify mechanisms.** For LP, match switch count and active depth with training-calibrated randomized schedules, simulate failed inclusion, charge cross-day costs and replay a second fee tier. For BTC, measure actual feed receipt and order latency in read-only shadow collection, vary phase and size, include a previous-day placebo, and test frozen transfer on another asset. Historical replay alone cannot measure actual fills.
4. **Quantify uncertainty at the correct level.** Pair by day. Average the multiple clocks within the same day before inference. Resample contiguous days jointly across policies, recomputing tail statistics within each draw. Report sensitivity to block length, simultaneous intervals for secondary comparisons and all excluded days. Require both a practically useful lower bound on savings and an upper bound on additional tail risk within the fixed budget.
5. **Falsify the proposed contribution.** If a schedule with the same participation and turnover closes the LP gap, attribute the improvement to lower exposure or fewer actions. If feed value changes sign under realistic delay or falls below its cost, report the measured boundary. Publishable novelty would require a broader prior-art search, a tight and useful bound or a generalizable empirical mechanism, and independent replication. The pilot establishes none of these on its own.

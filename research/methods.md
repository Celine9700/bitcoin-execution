# Measuring the value of a delayed decision

How much improvement over a simple feasible policy survives delayed information, costly action and an operational constraint? The [exploratory results](README.md) apply that question to a required Bitcoin order.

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

1. **Choose one main claim before accessing new data.** Test the incremental benefit of the futures feed after its actual incremental cost, under a common tail budget.
2. **Lock a fresh sample.** Exclude all pilot, development and inspected dates and any overlapping evaluations. Fix the universe, outages, denominator, minimum useful effect, exact fees, terminal policy and number of trials. Estimate required calendar days from development-day variability and dependence, then fix the horizon. One inspection day cannot supply that variance estimate.
3. **Identify mechanisms.** Measure actual feed receipt and order latency in read-only shadow collection, vary phase and size, include a previous-day placebo, and test frozen transfer on another asset. Historical replay alone cannot measure actual fills.
4. **Quantify uncertainty at the correct level.** Pair by day. Average the multiple clocks within the same day before inference. Resample contiguous days jointly across policies, recomputing tail statistics within each draw. Report sensitivity to block length, simultaneous intervals for secondary comparisons and all excluded days. Require both a practically useful lower bound on savings and an upper bound on additional tail risk within the fixed budget.
5. **Falsify the proposed contribution.** If feed value changes sign under realistic delay or falls below its cost, report the measured boundary. Publishable novelty would require a broader prior-art search, a tight and useful bound or a generalizable empirical mechanism, and independent replication. The pilot establishes none of these on its own.

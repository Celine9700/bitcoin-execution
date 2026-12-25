"""Rebuild the two-panel development figure from saved numeric results."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

RESULTS = Path(__file__).resolve().parent / "results"


def main():
    lp = json.loads((RESULTS / "liquidity.json").read_text())["daily_usd"]
    btc = json.loads((RESULTS / "orders.json").read_text())["results"]
    ink, teal, copper, gray = "#162E42", "#006E70", "#AB490D", "#607485"
    plt.rcParams.update({"font.size": 10, "text.color": ink, "axes.labelcolor": ink,
                         "ytick.color": ink, "xtick.color": ink, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.spines.left": False, "axes.edgecolor": "#CAD3D7"})
    fig, (a, b) = plt.subplots(1, 2, figsize=(12.8, 5.3))
    fig.subplots_adjust(left=.08, right=.975, bottom=.23, top=.75, wspace=.26)
    for ax in (a, b):
        ax.tick_params(length=0, pad=7)
        ax.grid(axis="y", lw=.7, color="#E2E7EB")
        ax.set_axisbelow(True)
        ax.axhline(0, color=gray, lw=.9)
    titles = [(a, "A    Can selective pauses cut losses?", "Net flow markout, USD per day   /   80% minimum participation"),
              (b, "B    What does a futures feed add?", "Extra mean saving with futures, bp   /   0.025 bp tail budget")]
    for ax, title, caption in titles:
        ax.text(0, 1.32, title, transform=ax.transAxes, fontsize=14, fontweight="bold")
        ax.text(0, 1.21, caption, transform=ax.transAxes, fontsize=10, color=gray)
    days = np.arange(len(lp))
    for i, (key, label, color) in enumerate([("always_in", "Always in", gray),
                                            ("quota_calendar", "Calendar", copper),
                                            ("quota_ridge", "Ridge", teal)]):
        a.bar(days + (i - 1) * .24, [r[key]["net"] for r in lp.values()], .22,
              color=color, label=label, zorder=2)
    a.set_ylim(-1120, 100)
    a.set_xticks(days, [f"Sep {s[-2:]}" for s in lp])
    a.set_yticks(np.arange(-1000, 1, 250))
    a.legend(frameon=False, ncol=3, loc="lower left", bbox_to_anchor=(-.025, 1.00), handlelength=1.2)
    keys = ["phase_0", "phase_250", "phase_500", "phase_750", "scenario_1"]
    def gain(score, key):
        r = btc[score]["inspection"]["2026-10-09/" + key]
        return r["policies"]["budget_0.025"]["saving_bp"]
    add = [gain("spot_swap_ridge", k) - gain("spot_ridge", k) for k in keys]
    b.text(0, 1.055, "Positive favors the model with futures", transform=b.transAxes, color=gray)
    b.bar(range(5), add, width=.58, color=[teal if x >= 0 else copper for x in add])
    b.axvline(3.5, ls="--", lw=.9, c="#B0BEC5")
    for i, v in enumerate(add):
        b.text(i, v + np.sign(v)*.00005, f"{v:+.5f}", ha="center", va="bottom" if v > 0 else "top",
               fontsize=9, color=teal if v > 0 else copper)
    b.set_ylim(-.00125, .00087)
    b.set_yticks(np.arange(-.001, .00051, .0005), ["−0.0010", "−0.0005", "0", "+0.0005"])
    b.set_xticks(range(5), ["0 ms", "250 ms", "500 ms", "750 ms", "Slow feed"])
    a.set_xlabel("September 2026  ·  $1 million starting position", labelpad=12)
    b.set_xlabel("Clock offset on October 9, 2026  ·  50 ms feeds except last bar", labelpad=12)
    fig.text(.08, .045, "Development replay only. The final bar uses a 500 ms futures delay at zero offset. "
             "The five bars on the right reuse one day.", color=gray, fontsize=10)
    fig.savefig(RESULTS / "comparison.png", dpi=165)
    plt.close(fig)


if __name__ == "__main__":
    main()

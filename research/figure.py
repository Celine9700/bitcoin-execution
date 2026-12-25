"""Rebuild the development figure from saved numeric results."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

RESULTS = Path(__file__).resolve().parent / "results"


def main():
    btc = json.loads((RESULTS / "orders.json").read_text())["results"]
    ink, teal, copper, gray = "#162E42", "#006E70", "#AB490D", "#607485"
    plt.rcParams.update({"font.size": 10, "text.color": ink, "axes.labelcolor": ink,
                         "ytick.color": ink, "xtick.color": ink, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.spines.left": False, "axes.edgecolor": "#CAD3D7"})
    fig, b = plt.subplots(figsize=(7.6, 5.3))
    fig.subplots_adjust(left=.12, right=.96, bottom=.23, top=.75)
    b.tick_params(length=0, pad=7)
    b.grid(axis="y", lw=.7, color="#E2E7EB")
    b.set_axisbelow(True)
    b.axhline(0, color=gray, lw=.9)
    b.text(0, 1.32, "What does a futures feed add?", transform=b.transAxes, fontsize=14, fontweight="bold")
    b.text(0, 1.21, "Extra mean saving with futures, bp   /   0.025 bp tail budget", transform=b.transAxes, fontsize=10, color=gray)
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
    b.set_xlabel("Clock offset on October 9, 2026  ·  50 ms feeds except last bar", labelpad=12)
    fig.text(.12, .045, "Development replay of one day. The final bar uses a 500 ms futures delay.", color=gray, fontsize=10)
    fig.savefig(RESULTS / "comparison.png", dpi=165)
    plt.close(fig)


if __name__ == "__main__":
    main()

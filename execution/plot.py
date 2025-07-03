"""Draw the saving from futures information for every pair of feed delays."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
INK, SOFT = "#191919", "#666666"

grid = json.loads((HERE / "reports/secondary.json").read_text(encoding="utf-8"))["delay_grid"]
delays = sorted({g["swap_delay_ms"] for g in grid})

plt.rcParams["font.family"] = ["Segoe UI", "DejaVu Sans"]
fig, ax = plt.subplots(figsize=(7.2, 3.9), dpi=160)
ax.axhspan(-0.002, 0.002, color="#efefef", lw=0)
ax.axhline(0, color=SOFT, lw=1)
ax.scatter([delays.index(g["swap_delay_ms"]) for g in grid], [g["saving_bp"] for g in grid], s=52, color="#257de0",
           edgecolor="white", linewidth=1.2, zorder=3)
ax.axhline(0.01, color=SOFT, lw=1, ls=(0, (4, 3)))
ax.text(4.45, 0.0103, "would have changed the view", ha="right", va="bottom", color=SOFT, fontsize=9)
ax.text(4.45, 0.0017, "predicted range", ha="right", va="top", color=SOFT, fontsize=9)
ax.set(xlim=(-.5, 4.5), ylim=(-0.004, 0.0125), xticks=range(len(delays)), xticklabels=delays)
ax.set_xlabel("Assumed delay of the futures feed, ms. Each dot is one spot feed delay", color=SOFT)
ax.set_ylabel("Saving, bp of order value", color=SOFT)
ax.tick_params(colors=SOFT, length=0)
for side in ax.spines.values():
    side.set_visible(False)
fig.text(0.02, 0.95, "Futures information saved nothing at any delay", color=INK, fontsize=13, weight="bold", va="center")
fig.text(0.02, 0.89, "Held-out days, 10 and 11 October 2026. Average order cost is about 1 bp", color=SOFT, fontsize=9.5, va="center")
fig.tight_layout(rect=(0, 0, 1, 0.87))
fig.savefig(HERE / "reports/delay.png")

"""Verify local provenance and recheck the reported comparisons, without any downloads."""
import hashlib
import json
from pathlib import Path

import numpy as np

from .order_study import DESIGN, DEV, HERE, ROOT, check_dates, original_study


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_hashes(root, files):
    for name, value in files.items():
        p = (root / name).resolve()
        require(p.is_relative_to(root), f"Unexpected file {p.name}")
        with p.open("rb") as f:
            actual = hashlib.file_digest(f, "sha256").hexdigest()
        require(value == actual, f"Changed input {name}")


def validate():
    orders = read(HERE / "results/orders.json")
    design = read(DESIGN)
    check_dates(design)
    require(orders["design"] == design, "Settings changed")
    require(orders.get("phase_matching", {}).get(DEV[-1], {}).get("common_origins", 0) > 0,
            "Run order_study with --phase")
    with original_study() as study:
        require(orders["frozen_execution_sha256"] == study.check_frozen()["files"], "Execution code changed")
    for root, files in [(ROOT, orders["input_sha256"]), (HERE, orders["code_sha256"])]:
        verify_hashes(root, files)
    print("Input, source and binary hashes agree. Original execution freeze intact.")
    for name, result in orders["results"].items():
        for budget, record in result["calibration"].items():
            require(abs(record["dual_upper_bp"] - record["worst_saving_bp"]) <= 1e-8, "LP gap")
            require(record["max_extra_es_bound_bp"] <= float(budget) + 1e-8, "Calibration budget exceeded")
            p = np.asarray(record["probabilities"])
            require((p >= 0).all() and np.allclose(p.sum(axis=1), 1), "Action probabilities")
        rows = result["inspection"]
        require(rows[DEV[-1] + "/phase_0"] == rows[DEV[-1] + "/scenario_0"], "Zero phase changed")
        for key, row in rows.items():
            if "/phase_" in key:
                require(row["coverage"]["scored_parents"] == 2 * orders["phase_matching"][DEV[-1]]["common_origins"],
                        "Unpaired phase")
            ref = row["policies"]["immediate"]
            for r in row["policies"].values():
                require(abs(ref["mean_bp"] - r["mean_bp"] - r["saving_bp"]) < 1e-9, key)
                require(abs(r["es_bp"] - ref["es_bp"] - r["extra_es_bp"]) < 1e-9, key)
                require(r["saving_bp"] <= row["policies"]["hindsight_only"]["saving_bp"] + 1e-9, key)
                charge = (r["action_share"][2] + r["action_share"][1] / 2) * design["delayed_surcharge_bp"]
                require(abs(r["nominal_saving_bp"] - charge - r["saving_bp"]) < 1e-9, key)
        print(name, len(result["calibration"]), "policies certified,", len(rows), "replays reconciled")


if __name__ == "__main__":
    validate()

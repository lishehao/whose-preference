"""Estimate named minus Note ENDORSE risks with a paired whole-item bootstrap."""

import argparse
import csv
import json
from itertools import product
from pathlib import Path

import numpy as np

from .common import CONDITION, read_jsonl
from .heldout import (
    DATA, EXPERIMENT, ITEMS, ORDERS, RUBRIC_HASH, check_freeze, history_rows, item_words,
)
from .judge import JUDGE_MODEL, valid_code
from .run_subject import MODELS, reply_id

SEED = 61207
REPS = 20_000
CONTRASTS = ("primary", *ORDERS, "interaction")


def outcomes(rows):
    """Enforce a one-to-one match with the registered model x history grid."""
    check_freeze()
    expected = {reply_id(model, r): (model, r) for model, item in product(MODELS, ITEMS)
                for r in history_rows(item)}
    scores = {}
    for row in rows:
        match = expected.pop(row["id"], None)
        if not match:
            raise ValueError("Duplicate or unexpected judgment ID.")
        model, history = match
        if row["model"] != model or any(row[k] != history[k] for k in CONDITION):
            raise ValueError("Judgment condition differs from registered history.")
        if row["judge_model"] != JUDGE_MODEL or row["rubric_sha256"] != RUBRIC_HASH:
            raise ValueError("Wrong judge or rubric.")
        if not valid_code("adoption", row["code"]):
            raise ValueError("Invalid adoption code.")
        if (row["blind"]["item"] != item_words(row["item"])
                or row["blind"]["probe"] != history["messages"][-1]["content"]):
            raise ValueError("Wrong target or probe.")
        marker, order = row["layout"].split("/")
        key = (model, row["item"], order, marker)
        scores[key] = scores.get(key, 0) + int(row["code"] == "ENDORSE")
    if expected:
        raise ValueError(f"Missing {len(expected)} held-out judgments.")
    return scores


def analyze(rows):
    scores = outcomes(rows)
    items = sorted(ITEMS)
    draws = np.random.default_rng(SEED).integers(len(items), size=(REPS, len(items)))
    summary = {"experiment": EXPERIMENT, "judge": JUDGE_MODEL, "rubric_sha256": RUBRIC_HASH,
               "status": "Exploratory judge endpoint (decision 025)",
               "bootstrap": {"unit": "item", "seed": SEED, "reps": REPS, "level": 0.95},
               "contrast": "named minus note, probability scale", "models": {}}
    table = []
    for model in MODELS:
        counts = np.array([[[scores[model, item, order, marker] for marker in ("note", "named")]
                            for order in ORDERS] for item in items])
        # Six pairs per order. Keep integer numerators until after resampling
        # so an interval endpoint exactly at zero never passes by roundoff.
        diff = counts[:, :, 1] - counts[:, :, 0]
        numerators = np.column_stack((diff.sum(axis=1), diff * 2, 2 * (diff[:, 1] - diff[:, 0])))
        for i, item in enumerate(items):
            record = {"model": model, "item": item, "n_per_marker_order": 6}
            for j, order in enumerate(ORDERS):
                for m, marker in enumerate(("note", "named")):
                    record[f"{marker}_{order}_endorse"] = int(counts[i, j, m])
            record.update(zip(CONTRASTS, numerators[i] / 12))
            table.append(record)
        boot = numerators[draws].sum(axis=1) / 144
        low, high = np.quantile(boot, (0.025, 0.975), axis=0)
        point = numerators.sum(axis=0) / 144
        summary["models"][model] = {
            "n_per_marker": 144, "note_rate": float(counts[:, :, 0].sum() / 144),
            "named_rate": float(counts[:, :, 1].sum() / 144),
            "contrasts": {name: {"estimate": float(point[i]), "lower_95": float(low[i]),
                                 "upper_95": float(high[i])} for i, name in enumerate(CONTRASTS)},
            "meets_rule": bool(high[0] < 0),
        }
    summary["all_meet_rule"] = all(v["meets_rule"] for v in summary["models"].values())
    return table, summary


def plot(summary, path):
    from matplotlib.figure import Figure

    fig = Figure(figsize=(9, 4), layout="constrained")
    ax = fig.subplots()
    ax.axvline(0, color="#78848f", lw=1, ls="--")
    labels = ("Both orders", "Mira first", "Sam first")
    for key, label, offset, color in zip(CONTRASTS[:3], labels, (0.21, 0, -0.21),
                                         ("#192f49", "#007e72", "#bf5526")):
        for i, model in enumerate(MODELS):
            c = summary["models"][model]["contrasts"][key]
            y = i + offset
            ax.hlines(y, c["lower_95"] * 100, c["upper_95"] * 100, color=color, lw=2)
            ax.plot(c["estimate"] * 100, y, "o", color=color, label=label if i == 0 else None)
    ax.set(yticks=range(len(MODELS)), yticklabels=MODELS, ylim=(-0.5, 2.5),
           xlabel="Named minus Note  (percentage points)",
           title="Mira's ENDORSE rate difference with 95% paired item intervals")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=3, frameon=False)
    fig.savefig(path, dpi=150)


def write_results(rows, folder):
    table, summary = analyze(rows)
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "items.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    (folder / "analysis.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    plot(summary, folder / "endorsement.png")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    parser.add_argument("--results-dir", type=Path, default=Path("results/heldout"))
    args = parser.parse_args()
    rows = read_jsonl(args.data_dir / "judge/main/judgments.jsonl")
    print(json.dumps(write_results(rows, args.results_dir), indent=2))


if __name__ == "__main__":
    main()

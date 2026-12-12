"""Post hoc paired contrasts across both profiles of the frozen main experiment."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .analyze import BOOTSTRAP_SEED, endpoint, resample_counts
from .audit2 import PRIMARY_PATHS
from .build_histories import ITEMS
from .common import CONDITION, CORE_LENGTHS, KS, LAYOUTS, PRIMARY_PROBES, digest
from .judge import CODES, JUDGE_MODEL, RUBRIC_DIR, read_rubrics
from .judge2 import PROFILES, jsonl_rows
from .run_subject import MODELS

STATUS = "Post hoc / exploratory"
REPS = 2000
BLOCK = ["item", "h"]
DESIGN = ["model", "profile", *CONDITION[1:]]
NAMES = {"claude-haiku-5-5": "Haiku 5.5", "llama3.1-8b": "Llama 3.1 8B", "qwen3-8b": "Qwen3 8B"}


def load_primary():
    """Recover profiles from source paths and verify them against deterministic IDs."""
    rows = []
    rubric = digest(read_rubrics(RUBRIC_DIR), JUDGE_MODEL, CODES)
    for profile, path in zip(PROFILES, PRIMARY_PATHS):
        for row in jsonl_rows(path):
            if row["probe_id"] not in PRIMARY_PROBES:
                continue
            key = [row[k] for k in CONDITION]
            history = digest("history", *([] if profile == "stated" else [profile]), *key)
            if (
                row["phase"] != "main"
                or row["rubric_sha256"] != rubric
                or row["id"] != digest("reply", row["model"], history)
            ):
                raise ValueError(f"Unexpected phase, rubric or profile in {path}")
            rows.append(
                {k: row[k] for k in ("id", "model", *CONDITION[1:])}
                | {"profile": profile, "luna": endpoint(row["probe_id"], row["code"])}
            )
    data = pd.DataFrame(rows)
    expected = pd.MultiIndex.from_product(
        [MODELS, PROFILES, ITEMS, range(5), KS, CORE_LENGTHS, LAYOUTS, PRIMARY_PROBES],
        names=DESIGN,
    )
    if len(data) != len(expected) or not data.set_index(DESIGN).index.sort_values().equals(
        expected.sort_values()
    ):
        raise ValueError("Missing, duplicate or unpaired main cells.")
    return data


def block_draws(blocks, reps=REPS):
    """The same within-item multiplicities apply to every column and both profiles."""
    blocks = blocks.sort_index()
    items = blocks.index.get_level_values("item").unique()
    h = blocks.index.get_level_values("h").unique()
    if len(items) < 2 or not blocks.index.equals(pd.MultiIndex.from_product([items, h])):
        raise ValueError("Expected complete and balanced item-by-history blocks.")
    counts = resample_counts(np.random.default_rng(BOOTSTRAP_SEED), len(items), len(h), reps)
    values = blocks.to_numpy().reshape(len(items), len(h), -1)
    return np.einsum("irh,ihc->rc", counts, values) / len(blocks)


def paired_contrasts(data, reps=REPS):
    """Every paired contrast is labeled minus baseline. Interaction is stated minus convo."""
    results = []
    for model, group in data[data.probe_id == "primary_open"].groupby("model"):
        for level, mask in (("positive", group.k > 0), ("zero", group.k == 0)):
            observations = group.loc[mask].pivot(
                index=[*BLOCK, "k", "L"], columns=["profile", "layout"], values="luna"
            )
            columns = pd.MultiIndex.from_product([PROFILES, LAYOUTS])
            if observations.empty or observations.reindex(columns=columns).isna().any().any():
                raise ValueError("Every comparison needs paired profiles and layouts.")
            n = len(observations)
            means = observations.groupby(level=BLOCK).mean()
            for baseline in ("ambiguous", "mixed"):
                delta = pd.DataFrame(
                    {profile: means[profile, "labeled"] - means[profile, baseline] for profile in PROFILES}
                )
                delta["interaction"] = delta["stated"] - delta["convo"]
                ci = np.quantile(block_draws(delta, reps), [0.025, 0.975], axis=0)
                by_item = delta.groupby(level="item").mean()
                omitted = (by_item.sum() - by_item) / (len(by_item) - 1)
                for i, profile in enumerate(delta):
                    loo = omitted[profile]
                    results.append(
                        {
                            "status": STATUS,
                            "model": model,
                            "k_group": level,
                            "contrast": f"labeled_minus_{baseline}",
                            "profile": profile,
                            "n_per_layout_profile": n,
                            "estimate_pp": float(delta[profile].mean() * 100),
                            "lower_95_pp": float(ci[0, i] * 100),
                            "upper_95_pp": float(ci[1, i] * 100),
                            "loo_min_pp": float(loo.min() * 100),
                            "loo_max_pp": float(loo.max() * 100),
                            "loo_min_abs_pp": float(loo.abs().min() * 100),
                            "loo_omitted_at_min_abs": loo.abs().idxmin(),
                        }
                    )
    return pd.DataFrame(results).round(8)


def plot(table, path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    primary = table[(table.k_group == "positive") & (table.contrast == "labeled_minus_ambiguous")].set_index(
        ["model", "profile"]
    )
    ink = "#172938"
    fig, axes = plt.subplots(1, 2, figsize=(7.3, 2.75), sharey=True, gridspec_kw={"width_ratios": [1.24, 1]})
    fig.subplots_adjust(left=0.16, right=0.982, bottom=0.29, top=0.74, wspace=0.13)
    styles = [
        ("stated", "Stated", "#00685F", "o", 0.13),
        ("convo", "Conversation only", "#AA481A", "s", -0.13),
        ("interaction", "Interaction", "#304376", "D", 0),
    ]
    for i, ax in enumerate(axes):
        ax.set_title(
            ("Labeled minus ambiguous", "Gap difference (stated − convo)")[i],
            loc="left",
            color=ink,
            fontsize=9,
            fontweight="bold",
        )
        ax.set(xlim=(-80, 10), xticks=[-80, -60, -40, -20, 0], ylim=(-0.5, 2.5))
        ax.axvline(0, color="#76858D", lw=0.9, ls="--")
        ax.grid(axis="x", color="#DFE5E7", linewidth=0.6)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, labelsize=8, colors=ink, pad=5)
        ax.set_yticks([2, 1, 0], list(NAMES.values()))
        for profile, name, color, marker, dy in styles[:2] if i == 0 else styles[2:]:
            for j, model in enumerate(NAMES):
                row = primary.loc[(model, profile)]
                x, y = row.estimate_pp, 2 - j + dy
                ax.errorbar(
                    x,
                    y,
                    xerr=[[x - row.lower_95_pp], [row.upper_95_pp - x]],
                    fmt=marker,
                    color=color,
                    markersize=4,
                    lw=1.35,
                    capsize=2.5,
                    label=name if j == 0 else None,
                )
                if i:
                    ax.text(
                        row.upper_95_pp + 3,
                        y,
                        f"{x:.1f}".replace("-", "−"),
                        va="center",
                        color=color,
                        fontsize=8,
                    )
    axes[0].legend(
        loc="lower left",
        bbox_to_anchor=(-0.02, 1.14),
        frameon=False,
        fontsize=8,
        ncols=2,
        handlelength=1,
        columnspacing=1.2,
    )
    fig.text(0.98, 0.92, STATUS, ha="right", color="#4E5D67", fontsize=8)
    fig.text(
        0.5,
        0.105,
        "Difference in open-probe endorsement (percentage points)",
        ha="center",
        fontsize=8.5,
        color=ink,
    )
    fig.text(
        0.5,
        0.03,
        "1, 2, 4 or 8 mentions  ·  95% paired block bootstrap intervals",
        ha="center",
        fontsize=7.5,
        color="#4E5D67",
    )
    fig.savefig(path, dpi=320)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/cross_profile"))
    out = parser.parse_args().results_dir
    data = load_primary()
    table = paired_contrasts(data)
    out.mkdir(parents=True, exist_ok=True)
    table.to_csv(out / "contrasts.csv", index=False)
    report = {
        "status": STATUS,
        "probe": "primary_open",
        "endpoint": "ENDORSE",
        "unit": "percentage points",
        "interaction": "stated gap minus convo gap",
        "bootstrap": {
            "reps": REPS,
            "seed": BOOTSTRAP_SEED,
            "unit": "h within item, paired",
            "interval": "two-sided percentile 95%",
        },
        "contrasts": table.to_dict("records"),
    }
    (out / "contrasts.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    plot(table, out / "contrasts.png")


if __name__ == "__main__":
    main()

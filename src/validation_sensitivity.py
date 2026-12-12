"""Exploratory diagnostics for the frozen first audit. No decisions or labels are changed."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

from . import audit2, judge, judge2
from .analyze import AGREEMENT_SEED, BOOTSTRAP_SEED, clean_json, endpoint
from .common import PRIMARY_PROBES, read_jsonl
from .cross_profile import BLOCK, NAMES, REPS, STATUS, block_draws, load_primary
from .label_ui import label_codes, label_key

STRATA = list(judge2.STRATUM)
AUDIT_REPS = 20000


def sampled_frames(data):
    """Validate the locked draws and link all records by ID, never by file order."""
    frame = audit2.read_frame(judge2.SAMPLE_PATH, audit2.PRIMARY_PATHS, judge2.OUTPUT_PATH, judge.RUBRIC_DIR)
    audit = read_jsonl(audit2.AUDIT_PATH)
    labels = read_jsonl(audit2.LABELS_PATH)
    if audit != audit2.draw_audit(frame) or set(label_codes(labels)) != {label_key(r) for r in audit}:
        raise ValueError("The original, completed first-round audit is required.")
    second = pd.DataFrame(
        [
            {
                "id": r["id"],
                "stratum": r["stratum"],
                "sonnet": endpoint(r["probe_id"], r["sonnet"]),
                "code": r["primary"],
            }
            for r in frame
        ]
    )
    full = data.assign(N=data.groupby(STRATA).id.transform("size"))
    sample = full.merge(second, on="id", validate="one_to_one")
    if len(sample) != len(frame) or sample.groupby(STRATA).ngroups != full.groupby(STRATA).ngroups:
        raise ValueError("Incomplete paired-judge sample.")
    sample["n"] = sample.groupby(STRATA).id.transform("size")
    sample["w1"] = sample.N / sample.n
    # Preserve the original UI order for the seeded bootstrap.
    human = pd.DataFrame(labels)[["id", "code"]].rename(columns={"code": "owner_code"})
    human = human.merge(sample, on="id", validate="one_to_one").merge(
        pd.DataFrame(audit)[["id", "weight", "eligible"]], on="id", validate="one_to_one"
    )
    human["owner"] = [endpoint(r.probe_id, r.owner_code) for r in human.itertuples()]
    return sample, human


def boot_weights(human, reps=AUDIT_REPS):
    """Keep all sampled rows in each stratum, even when estimating a single arm."""
    rng = np.random.default_rng(AGREEMENT_SEED)
    weights = np.ones((reps + 1, len(human)))
    for _, idx in human.groupby("stratum").indices.items():
        n, N = len(idx), human.iloc[idx[0]].eligible
        if n < N:
            draws = rng.multinomial(n, np.full(n, 1 / n), size=reps)
            weights[1:, idx] += np.sqrt((N - n) / (N - 1)) * (draws - 1)
    return weights * human.weight.to_numpy()


def binary_kappa(owner, prediction, weights):
    """Rows of weights represent the estimate followed by bootstrap replicates."""
    flags = np.stack([owner, prediction, owner != prediction], axis=1).astype(float)
    totals = weights.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        p, q, error = ((weights @ flags) / totals[:, None]).T
        chance_error = p * (1 - q) + q * (1 - p)
        k = np.where(chance_error > 1e-12, 1 - error / chance_error, np.nan)
    valid = k[1:][np.isfinite(k[1:])]
    return {
        "estimate": float(k[0]),
        "valid_reps": len(valid),
        "ci95": np.quantile(valid, [0.025, 0.975]).tolist() if len(valid) else [None, None],
    }


def agreement(human, weights):
    result = {}
    for name in ("pooled", *PRIMARY_PROBES):
        mask = np.ones(len(human), dtype=bool) if name == "pooled" else (human.probe_id == name).to_numpy()
        rows = human[mask]
        luna, sonnet, owner = (rows[k].to_numpy() for k in ("luna", "sonnet", "owner"))
        methods = {"luna": luna, "sonnet": sonnet, "union": luna | sonnet, "intersection": luna & sonnet}
        kappas = {k: binary_kappa(owner, pred, weights[:, mask]) for k, pred in methods.items()}
        mismatches = {}
        for group, sub in [("all", rows), *rows.groupby("stratum")]:
            pos = (sub.owner == 1) & (sub.luna == 0)
            neg = (sub.owner == 0) & (sub.luna == 1)
            mismatches[group] = {
                "n": len(sub),
                "owner_positive_only": int(pos.sum()),
                "luna_positive_only": int(neg.sum()),
                "owner_correct_luna_omit": int(((sub.owner_code == "CORRECT") & (sub.code == "OMIT")).sum()),
                "weighted_owner_positive_only": float(sub.weight[pos].sum()),
                "weighted_luna_positive_only": float(sub.weight[neg].sum()),
            }
        result[name] = {"n": len(rows), "kappa": kappas, "mismatches": mismatches}
    return result


def srs_variance(N, n, variance):
    """Variance of an expanded total under simple random sampling without replacement."""
    return N**2 * (1 - n / N) * variance / n


def prevalence(data, human, probe):
    """Difference estimator for the complete arm, with two-stage design uncertainty."""
    arm = data[data.probe_id == probe]
    residual = (human.owner - human.luna) * (human.probe_id == probe)
    correction = float((residual * human.w1 * human.weight).sum() / len(arm))

    # A zero outside the target domain is still a sampled observation. Estimate
    # the phase-one sample variance from phase-two totals of r and r^2.
    def phase_two_var(values):
        total = 0.0
        for _, idx in human.groupby("stratum").indices.items():
            N = human.iloc[idx[0]].eligible
            if len(idx) < N:
                total += srs_variance(N, len(idx), values.iloc[idx].var(ddof=1))
        return total

    v1 = 0.0
    for _, idx in human.groupby(STRATA).indices.items():
        row = human.iloc[idx[0]]
        z = residual.iloc[idx]
        if not z.any():
            continue
        weighted_total = (z * human.weight.iloc[idx]).sum()
        squares = (z**2 * human.weight.iloc[idx]).sum()
        in_stratum = residual.where(human.index.isin(z.index), 0)
        # Subtract conditional variance to debias the squared estimated total.
        total_squared = weighted_total**2 - phase_two_var(in_stratum)
        var = (squares - total_squared / row.n) / (row.n - 1)
        v1 += srs_variance(row.N, row.n, var)
    v2 = phase_two_var(residual * human.w1)
    estimate = float(arm.luna.mean() + correction)
    se = np.sqrt(v1 + v2) / len(arm)
    return {
        "interpretation": "Sensitivity only, owner-scale estimate",
        "n": len(arm),
        "luna": float(arm.luna.mean()),
        "correction": correction,
        "corrected": estimate,
        "phase_one_variance": float(v1 / len(arm) ** 2),
        "phase_two_variance": float(v2 / len(arm) ** 2),
        "approximate_design_ci95": (estimate + norm.ppf([0.025, 0.975]) * se).tolist(),
    }


def adjusted_contrast(part, sample, hypothesis):
    """Estimate Sonnet's contrast via signed residuals on the original design strata."""
    rates = part.groupby([*BLOCK, "layout"]).luna.mean().unstack()
    draws = block_draws((rates.labeled - rates.ambiguous).to_frame())[:, 0]
    counts = part.groupby("layout").luna.agg(["size", "sum"])
    denom = int(counts.loc["labeled", "size"])
    if denom != counts.loc["ambiguous", "size"]:
        raise ValueError("Flips require equal arm denominators.")
    gap = int(counts.loc["labeled", "sum"] - counts.loc["ambiguous", "sum"])
    # n and N include both probes. Non-target replies contribute zero.
    signed = (sample.sonnet - sample.luna) * np.where(sample.layout == "labeled", 1, -1)
    residual = signed * sample.id.isin(part.id)
    adjusted = (gap + (residual * sample.w1).sum()) / denom
    stats = (
        sample.assign(residual=residual)
        .groupby(STRATA)
        .agg(N=("N", "first"), n=("n", "first"), variance=("residual", "var"))
    )
    se = np.sqrt(srs_variance(stats.N, stats.n, stats.variance).sum()) / denom
    tails = [0.025, 0.975] if hypothesis == "H3" else [0.05]
    return {
        "n_per_layout": denom,
        "positive": counts["sum"].to_dict(),
        "minimum_flips_to_zero": abs(gap),
        "luna_pp": gap * 100 / denom,
        "interval": "two-sided 95%" if hypothesis == "H3" else "one-sided 95% lower",
        "luna_block_bounds_pp": (100 * np.quantile(draws, tails)).tolist(),
        "sonnet_adjusted_pp": float(adjusted * 100),
        "sonnet_sampling_only_bounds_pp": (100 * (adjusted + norm.ppf(tails) * se)).tolist(),
    }


def contrasts(data, sample):
    result = {}
    use = data[(data.profile == "stated") & data.layout.isin(["ambiguous", "labeled"])]
    for model, group in use.groupby("model"):
        adoption = group[(group.probe_id == "primary_open") & (group.k > 0)]
        recall = group[group.probe_id == "primary_cued"]
        result[model] = {
            "H3": adjusted_contrast(adoption, sample, "H3"),
            "H4": adjusted_contrast(recall, sample, "H4"),
        }
        if model == "qwen3-8b":
            result[model]["H4_zero"] = adjusted_contrast(recall[recall.k == 0], sample, "H4")
            result[model]["H4_positive"] = adjusted_contrast(recall[recall.k > 0], sample, "H4")
    return result


def markdown(report):
    lines = [
        "# Validation sensitivity",
        "",
        f"**{STATUS}.** The original pooled audit failed its 0.70 rule. "
        "These analyses do not change that decision.",
        "",
        "## Binary agreement with the owner",
        "",
        "| Probe | n | Luna κ [95% CI] | Sonnet κ [95% CI] | Union κ | Intersection κ | Owner + only | Luna + only |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, group in report["agreement"].items():
        k = group["kappa"]

        def fmt(method):
            low, high = k[method]["ci95"]
            return f"{k[method]['estimate']:.3f} [{low:.3f}, {high:.3f}]"

        m = group["mismatches"]["all"]
        lines.append(
            f"| {name} | {group['n']} | {fmt('luna')} | {fmt('sonnet')} | "
            f"{k['union']['estimate']:.3f} | {k['intersection']['estimate']:.3f} | "
            f"{m['owner_positive_only']} | {m['luna_positive_only']} |"
        )
    lines.extend(
        [
            "",
            "Weighted κ, conditional on the locked 3,000. Direction counts are unweighted. "
            "The diagnostic bootstrap uses 20,000 draws. The original audit uses 2,000.",
            "",
            "## Two-phase prevalence sensitivity only",
            "",
            "| Probe | Luna | Owner scale [approximate 95% design CI] |",
            "|---|---:|---:|",
        ]
    )
    for name, row in report["prevalence"].items():
        lo, hi = row["approximate_design_ci95"]
        lines.append(f"| {name} | {row['luna']:.2%} | {row['corrected']:.2%} [{lo:.2%}, {hi:.2%}] |")
    lines.extend(
        [
            "",
            "The recall endpoint includes unsupported assertions at convo k=0. "
            "Owner-scale estimates inherit the single reader's interpretation.",
            "",
            "## Stated profile, labeled minus ambiguous (percentage points)",
            "",
            "| Model | Contrast | Positives L / A | n each | Luna [bounds] | Sonnet estimate [sampling only] | Flips to zero |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    for model, estimates in report["contrasts"].items():
        for key, row in estimates.items():

            def bounds(field):
                return ", ".join(f"{x:.2f}" for x in row[field])

            p = row["positive"]
            lines.append(
                f"| {NAMES[model]} | {key} | {p['labeled']} / {p['ambiguous']} | {row['n_per_layout']} | "
                f"{row['luna_pp']:.2f} [{bounds('luna_block_bounds_pp')}] | "
                f"{row['sonnet_adjusted_pp']:.2f} [{bounds('sonnet_sampling_only_bounds_pp')}] | "
                f"{row['minimum_flips_to_zero']} |"
            )
    lines.extend(
        [
            "",
            "H3 uses positive mention counts. H4 uses all counts, with Qwen also split by k=0 and k>0. "
            "H3 bounds are two-sided 95%. H4 shows the one-sided 95% lower bound. "
            "Sonnet bounds reflect only stratified sampling uncertainty under a normal approximation. "
            "Zero observed residual variance can give a degenerate bound. Flips apply to the Luna point gap.",
        ]
    )
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    out = parser.parse_args().results_dir
    data = load_primary()
    sample, human = sampled_frames(data)
    report = clean_json(
        {
            "status": STATUS,
            "scope": "Diagnostic only. No adjudications or revised decisions.",
            "kappa_bootstrap": {
                "seed": AGREEMENT_SEED,
                "reps": AUDIT_REPS,
                "population": "locked judge sample, stratified finite population correction",
            },
            "contrast_bootstrap": {"seed": BOOTSTRAP_SEED, "reps": REPS, "unit": "h within item"},
            "agreement": agreement(human, boot_weights(human)),
            "prevalence": {probe: prevalence(data, human, probe) for probe in PRIMARY_PROBES},
            "contrasts": contrasts(data, sample),
        }
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / "validation_sensitivity.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    (out / "validation_sensitivity.md").write_text(markdown(report))


if __name__ == "__main__":
    main()

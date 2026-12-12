"""Simulate decision power and bootstrap coverage for the crossed block design."""

import argparse
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.special import ndtri

from .analyze import (
    CELL_SHAPE, DELTA, M_L, NAMES, WEIGHT_MATRIX, contrast_values, decision_rules, endpoint,
    resample_counts,
)
from .common import KS, LAYOUTS, PRIMARY_PROBES, read_jsonl
from .pilot import complete_codes, pilot_by_model, pilot_floor_summary

H_LEVELS = (3, 5, 8, 10, 15)
SIMULATION_SEED = 46167
TARGETS = (
    "D_k", "D_L", "D_k - D_L", "D_k + D_L", "R_avg", "D_R", "R_avg_vs_mixed", "D_R_vs_mixed",
    *(f"R_{k}" for k in KS),
    *(f"R_{k}_vs_mixed" for k in KS),
)
DOSE = np.log1p(KS) / np.log(9)


def probabilities(rng, sims, adoption, recall, d_k, d_l, r_avg, d_r, item_sd):
    base = np.empty(CELL_SHAPE)
    adoption_layout = (np.asarray(KS) > 0)[:, None, None] * np.array([0, r_avg, -r_avg]) / 2
    base[0] = adoption + d_k * DOSE[:, None, None] + np.array([-d_l, d_l, -d_l])[None, :, None] / 2
    base[0] += adoption_layout
    base[1] = recall + np.array([0, d_r, -d_r]) / 2
    if not np.isfinite(base).all() or np.any((base < -1e-12) | (base > 1 + 1e-12)):
        raise ValueError("Base rates and effects imply a probability outside [0, 1].")
    base = np.clip(base, 0, 1)
    # A shared additive shift per item and arm preserves the target risk differences.
    item_effect = rng.normal(0, item_sd, size=(sims, 10, 2, 1, 1, 1))
    shift = np.clip(item_effect, -base.min(axis=(1, 2, 3))[:, None, None, None],
                    1 - base.max(axis=(1, 2, 3))[:, None, None, None])
    return base + shift


def simulate(H, *, r_avg, sims=100, reps=2000, seed=SIMULATION_SEED, adoption=0.08, recall=0.85,
             d_k=0.10, d_l=0.0, d_r=0.0, item_sd=0.03, rho=0.25, m_l=M_L, delta=DELTA):
    if min(H, sims, reps) < 1 or not 0 <= rho < 1 or item_sd < 0 or min(m_l, delta) <= 0:
        raise ValueError("Invalid simulation size, variance, dependence or margin.")
    rng = np.random.default_rng(seed)
    probs = probabilities(rng, sims, adoption, recall, d_k, d_l, r_avg, d_r, item_sd)
    shared = rng.standard_normal((sims, 10, H, 1, 1, 1, 1))
    residual = rng.standard_normal((sims, 10, H, *CELL_SHAPE))
    outcomes = np.sqrt(rho) * shared + np.sqrt(1 - rho) * residual < ndtri(probs[:, :, None])
    keep = [NAMES.index(name) for name in TARGETS]

    # With complete binary data the contrast is linear: aggregate within each block first.
    block_effects = outcomes.reshape(sims, 10, H, -1) @ WEIGHT_MATRIX[:, keep]
    counts = resample_counts(rng, 10, H, reps) / (10 * H)
    boot = np.zeros((reps, sims, len(keep)))
    for item in range(10):
        effects = block_effects[:, item].transpose(1, 0, 2).reshape(H, -1)
        boot += (counts[item] @ effects).reshape(reps, sims, len(keep))
    low, one_sided, high = np.quantile(boot, (0.025, 0.05, 0.975), axis=0)
    truth = contrast_values(probs.mean(axis=1))[:, keep]
    lower, upper = dict(zip(TARGETS, low.T)), dict(zip(TARGETS, high.T))
    recall_index = TARGETS.index("D_R")
    recall_lower = one_sided[:, recall_index]
    mixed_recall_index = TARGETS.index("D_R_vs_mixed")
    lower["D_R_vs_mixed"] = one_sided[:, mixed_recall_index]
    decisions = decision_rules(lower, upper, recall_lower, m_l=m_l, delta=delta)
    covered = (low - 1e-12 <= truth) & (truth <= high + 1e-12)
    covered[:, recall_index] = recall_lower - 1e-12 <= truth[:, recall_index]
    covered[:, mixed_recall_index] = lower["D_R_vs_mixed"] - 1e-12 <= truth[:, mixed_recall_index]
    return (
        {name: float(np.mean(rule)) for name, rule in decisions.items()},
        dict(zip(TARGETS, covered.mean(axis=0))),
    )


def pilot_rates(rows, model=None):
    models = pilot_by_model(rows)
    if model is None:
        if len(models) != 1:
            raise ValueError("Select one pilot model with --pilot-model. Available: " + ", ".join(sorted(models)))
        model = next(iter(models))
    if model not in models:
        raise ValueError(f"No primary pilot judgments for {model}.")
    cells = models[model]
    ambiguous_rate = pilot_floor_summary(cells)["k8_adoption"]["ambiguous"]
    if ambiguous_rate is None:
        raise ValueError(f"{model} needs 6 ambiguous k=8 primary open pilot judgments at L=12 and 40.")
    rates = []
    counts = {}
    for probe, levels, fallback in zip(PRIMARY_PROBES, ((0,), KS), (0.08, 0.85)):
        by_layout = {layout: complete_codes(cells, probe, layout, levels) for layout in LAYOUTS}
        codes = [code for subset in by_layout.values() for code in subset]
        rates.append(float(np.mean([endpoint(probe, code) for code in codes])) if codes else fallback)
        counts[probe] = {"layouts": [layout for layout, subset in by_layout.items() if subset],
                         "codes": dict(sorted(Counter(codes).items()))}
    return model, ambiguous_rate, rates, counts


def pilot_effect(ambiguous_rate, adoption, d_k, d_l):
    # Keep D_k and D_L fixed when placing symmetric layout effects on the three-layout mean.
    centers = adoption + d_k * DOSE[1:, None] + np.array([-d_l, d_l]) / 2
    room = max(0, float(np.minimum(centers, 1 - centers).min()))
    return -min(ambiguous_rate / 2, 2 * room)


def markdown_table(headings, rows):
    return "\n".join([
        "| " + " | ".join(headings) + " |",
        "| " + " | ".join("---" for _ in headings) + " |",
        *("| " + " | ".join(row) + " |" for row in rows),
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--H", type=int, nargs="+", default=H_LEVELS)
    parser.add_argument("--sims", type=int, default=100)
    parser.add_argument("--reps", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=SIMULATION_SEED)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--pilot-judgments", type=Path, help="Calibrate base rates and the H3 effect from pilot judgments.")
    source.add_argument("--r-avg", type=float, help="Supply an already selected signed pilot H3 risk difference.")
    parser.add_argument("--pilot-model", help="Choose a model when the pilot file contains several.")
    parser.add_argument("--adoption", type=float, help="k=0 base rate averaged over L and layout.")
    parser.add_argument("--recall", type=float, help="Recall rate averaged over L and layout.")
    parser.add_argument("--d-k", type=float, default=0.10)
    parser.add_argument("--d-l", type=float, default=0.0)
    parser.add_argument("--d-r", type=float, default=0.0)
    parser.add_argument("--item-sd", type=float, default=0.03)
    parser.add_argument("--rho", type=float, default=0.25)
    parser.add_argument("--m-l", type=float, default=M_L)
    parser.add_argument("--delta", type=float, default=DELTA)
    parser.add_argument("--output", type=Path, default=Path("results/power.md"))
    args = parser.parse_args()
    code_counts = {}
    ambiguous_rate = None
    try:
        base = (0.08, 0.85)
        if args.pilot_model and not args.pilot_judgments:
            raise ValueError("--pilot-model requires --pilot-judgments.")
        if args.pilot_judgments:
            if not args.pilot_judgments.is_file():
                raise ValueError("The specified pilot judgments are missing.")
            model, ambiguous_rate, base, code_counts = pilot_rates(
                read_jsonl(args.pilot_judgments), args.pilot_model,
            )
        adoption = args.adoption if args.adoption is not None else base[0]
        recall = args.recall if args.recall is not None else base[1]
        r_avg = args.r_avg if ambiguous_rate is None else pilot_effect(ambiguous_rate, adoption, args.d_k, args.d_l)
        if not np.isfinite(r_avg) or r_avg > 0:
            raise ValueError("H3 effect must be a finite, nonpositive risk difference.")
        powers = {}
        coverage = {}
        for H in sorted(set(args.H)):
            powers[H], coverage[H] = simulate(
                H, sims=args.sims, reps=args.reps, seed=args.seed + H, adoption=adoption, recall=recall,
                d_k=args.d_k, d_l=args.d_l, r_avg=r_avg, d_r=args.d_r, item_sd=args.item_sd,
                rho=args.rho, m_l=args.m_l, delta=args.delta,
            )
    except ValueError as error:
        parser.error(str(error))
    power_headers = list(next(iter(powers.values())))
    cover_headers = [f"{name} (one-sided)" if name.startswith("D_R") else name for name in TARGETS]
    report = [
        "# Power and interval coverage", "",
        f"{args.sims} simulations per H, {args.reps} bootstrap draws per simulation, seed {args.seed} plus H.",
        f"Adoption base {adoption:g}, recall base {recall:g}, item SD {args.item_sd:g}, "
        f"within-block latent correlation {args.rho:g}.",
        f"True D_k {args.d_k:g}, D_L {args.d_l:g}, H3 average {r_avg:g}, D_R {args.d_r:g}. "
        f"Length margin {args.m_l:g}, non-inferiority margin {args.delta:g}.",
    ]
    if ambiguous_rate is not None:
        source_line = (f"{model} ambiguous k=8 primary open adoption was {ambiguous_rate:.2%} (6 pilot replies). "
                       f"H3 uses a {abs(r_avg):.2%} reduction, half that rate capped by feasible cell probabilities.")
        report.append(source_line)
        report.extend(f"Pilot codes for {probe}. {counts}" for probe, counts in code_counts.items())
    else:
        source_line = f"H3 uses the supplied risk difference {r_avg:g}."
        report.append(source_line)
        report.append("Illustrative base rates. Use pilot judgments or explicit rates to set main H.")
    for name, headings, table in (("Decision power", power_headers, powers),
                                  ("95% interval coverage", cover_headers, coverage)):
        report += ["", f"## {name}", "", markdown_table(["H", *headings], [
            [str(H), *(f"{value:.1%}" for value in values.values())] for H, values in table.items()
        ])]
    eligible = [H for H, rates in powers.items() if all(rates[name] >= 0.8 for name in ("H1", "H2", "H3", "H4"))]
    report.extend(["", f"Smallest tested H with all four power estimates at least 80% is {min(eligible)}."
                   if eligible else "No tested H reaches 80% on all four primary rules."])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(source_line)
    print(f"Wrote {args.output}.")


if __name__ == "__main__":
    main()

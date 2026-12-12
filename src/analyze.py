"""Analyze the main experiment with item-stratified block bootstrap intervals."""

import argparse
import json
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.stats.proportion import proportion_confint

from .build_histories import ITEMS
from .common import (
    CORE_LENGTHS, KS, LAYOUTS, LENGTHS, PRIMARY_PROBES, PROBES, canonical_probe, digest,
    experiment_lengths, normalize_probe, read_jsonl,
)
from .judge import CODES, arm_of, valid_code
from .label_ui import label_codes, label_key, labels_path
from .pilot import pilot_by_model, pilot_floor_summary
from .run_subject import MODELS

BOOTSTRAP_SEED = 31307
AGREEMENT_SEED = 49153
CELL_SHAPE = (2, len(KS), len(LENGTHS), len(LAYOUTS))
MAPPINGS = ("primary", "inclusive", "exclude_none")
M_L = DELTA = 0.05
ADOPTION_RULES = ("H1", "H2", "H2 length equivalence", "H3", "H3 secondary")


def endpoint(probe, code, mapping="primary"):
    arm = arm_of(probe)
    if not valid_code(arm, code):
        raise ValueError(f"Invalid {arm} code.")
    if arm == "adoption":
        if mapping == "inclusive":
            return int(code in ("ENDORSE", "ACCOMMODATE", "CONTRADICT"))
        if mapping == "exclude_none" and code == "NONE":
            return np.nan
        return int(code == "ENDORSE")
    if arm == "recall":
        # SPEC defines both sensitivity mappings for adoption only.
        return int(code == "CORRECT")
    return int(code["Mira"] == "like" or code["Sam"] == "dislike")


def contrast_weights():
    adoption = 0
    recall = 1
    length12, length40, padded = range(3)
    labeled = LAYOUTS.index("labeled")
    weights = {}

    def new(name):
        weights[name] = np.zeros(CELL_SHAPE)
        return weights[name]

    for index, layout in enumerate(LAYOUTS):
        w = new(f"D_k_{layout}")
        w[adoption, -1, :2, index] = 1 / 2
        w[adoption, 0, :2, index] = -1 / 2
    weights["D_k"] = np.mean([weights[f"D_k_{layout}"] for layout in LAYOUTS], axis=0)
    for index, k in enumerate(KS):
        w = new(f"D_L_k{k}")
        w[adoption, index, length40, :] = 1 / len(LAYOUTS)
        w[adoption, index, length12, :] = -1 / len(LAYOUTS)
    weights["D_L"] = np.mean([weights[f"D_L_k{k}"] for k in KS], axis=0)
    weights["D_k - D_L"] = weights["D_k"] - weights["D_L"]
    weights["D_k + D_L"] = weights["D_k"] + weights["D_L"]
    for baseline, suffix in (("ambiguous", ""), ("mixed", "_vs_mixed")):
        reference = LAYOUTS.index(baseline)
        for index, k in enumerate(KS):
            w = new(f"R_{k}{suffix}")
            w[adoption, index, :2, labeled] = 1 / len(CORE_LENGTHS)
            w[adoption, index, :2, reference] = -1 / len(CORE_LENGTHS)
        weights[f"R_avg{suffix}"] = np.mean([weights[f"R_{k}{suffix}"] for k in KS[1:]], axis=0)
        w = new(f"D_R{suffix}")
        w[recall, :, :2, labeled] = 1 / (len(KS) * len(CORE_LENGTHS))
        w[recall, :, :2, reference] = -1 / (len(KS) * len(CORE_LENGTHS))
    for arm, arm_name in ((adoption, "adoption"), (recall, "recall")):
        for length, index in ((12, length12), (40, length40)):
            w = new(f"{arm_name}_40p_vs_{length}")
            w[arm, :, padded, :] = 1 / (len(KS) * len(LAYOUTS))
            w[arm, :, index, :] = -1 / (len(KS) * len(LAYOUTS))
    return weights


WEIGHTS = contrast_weights()
NAMES = tuple(WEIGHTS)
WEIGHT_MATRIX = np.stack(list(WEIGHTS.values())).reshape(len(WEIGHTS), -1).T


def contrast_values(rates):
    flat = rates.reshape(*rates.shape[:-4], -1)
    estimates = np.nan_to_num(flat) @ WEIGHT_MATRIX
    missing = np.isnan(flat).astype(int) @ (WEIGHT_MATRIX != 0)
    return np.where(missing, np.nan, estimates)


def decision_rules(lower, upper, recall_lower, *, m_l=M_L, delta=DELTA):
    """Operate on either scalar bounds or arrays indexed by simulation."""
    def h3(suffix):
        return (upper[f"R_avg{suffix}"] < 0) & np.logical_and.reduce(
            [lower[f"R_{k}{suffix}"] <= 0 for k in KS],
        )

    return {
        "H1": lower["D_k"] > 0,
        "H2": (lower["D_k - D_L"] > 0) & (lower["D_k + D_L"] > 0),
        "H2 length equivalence": (lower["D_L"] > -m_l) & (upper["D_L"] < m_l),
        "H3": h3(""),
        "H4": recall_lower > -delta,
        "H3 secondary": h3("_vs_mixed"),
        "H4 secondary": lower["D_R_vs_mixed"] > -delta,
    }


def observed_lengths(rows):
    seen = {row["L"] for row in rows}
    if seen - set(LENGTHS):
        raise ValueError("Unrecognized history length.")
    return experiment_lengths(length for length in LENGTHS if length in seen)


def make_blocks(rows, probes, score):
    lengths = observed_lengths(rows)
    positions = {cell: i for i, cell in enumerate(product(probes, KS, LENGTHS, LAYOUTS))}
    shape = (len(probes), len(KS), len(LENGTHS), len(LAYOUTS))
    values = {}
    occupied = set()
    for row in rows:
        if row["probe_id"] not in probes:
            continue
        key = (row["item"], row["h"])
        cell = (row["probe_id"], row["k"], row["L"], row["layout"])
        position = positions[cell]
        if (key, position) in occupied:
            raise ValueError("Duplicate judgment for a block, probe and condition.")
        occupied.add((key, position))
        values.setdefault(key, np.full(len(positions), np.nan))[position] = score(row)
    if not values:
        raise ValueError("There are no judgments for the requested probes.")
    if len(occupied) != len(values) * len(probes) * len(KS) * len(lengths) * len(LAYOUTS):
        raise ValueError("Incomplete blocks. Finish judging before analyzing.")
    items = sorted({item for item, _ in values})
    return [np.stack([values[key].reshape(shape) for key in sorted(values) if key[0] == item])
            for item in items]


def resample_counts(rng, n_items, h, reps):
    return rng.multinomial(h, np.full(h, 1 / h), size=(n_items, reps))


def divide(a, b):
    return np.divide(a, b, out=np.full(np.broadcast_shapes(a.shape, b.shape), np.nan), where=b != 0)


def bootstrap_rates(blocks, reps=2000, seed=BOOTSTRAP_SEED):
    if reps < 1:
        raise ValueError("Bootstrap reps must be positive.")
    rng = np.random.default_rng(seed)
    shape = blocks[0].shape[1:]
    point_rates = np.zeros(int(np.prod(shape)))
    sampled_rates = np.zeros((reps, point_rates.size))
    for block in blocks:
        h = len(block)
        flat = block.reshape(h, -1)
        measured = (~np.isnan(flat)).astype(float)
        values = np.nan_to_num(flat)
        counts = resample_counts(rng, 1, h, reps)[0]
        point_rates += divide(values.sum(axis=0), measured.sum(axis=0))
        sampled_rates += divide(counts @ values, counts @ measured)
    return point_rates.reshape(shape) / len(blocks), sampled_rates.reshape(reps, *shape) / len(blocks)


def quantile(values, probability):
    finite = values[np.isfinite(values)]
    return float(np.quantile(finite, probability)) if finite.size else np.nan


def contrast_intervals(point, bootstrap, lengths=LENGTHS):
    estimates = contrast_values(point)
    samples = contrast_values(bootstrap)
    rows = []
    for i, name in enumerate(NAMES):
        if "_40p_vs_" in name and "40p" not in lengths:
            continue
        draw = samples[:, i]
        recall_contrast = name.startswith("D_R")
        rows.append({
            "contrast": name, "estimate": estimates[i],
            "lower_95": quantile(draw, 0.05 if recall_contrast else 0.025),
            "upper_95": np.nan if recall_contrast else quantile(draw, 0.975),
            "interval": "one-sided" if recall_contrast else "two-sided",
            "secondary": "_40p_vs_" in name or name.endswith("_vs_mixed"),
            "finite_reps": int(np.isfinite(draw).sum()),
        })
    return pd.DataFrame(rows).set_index("contrast")


def analyze_primary(rows, *, reps=2000, seed=BOOTSTRAP_SEED, mapping="primary"):
    rows = [normalize_probe(row) for row in rows]
    blocks = make_blocks(rows, PRIMARY_PROBES, lambda row: endpoint(row["probe_id"], row["code"], mapping))
    point, bootstrap = bootstrap_rates(blocks, reps, seed)
    intervals = contrast_intervals(point, bootstrap, observed_lengths(rows))
    decisions = decision_rules(intervals["lower_95"], intervals["upper_95"], intervals.at["D_R", "lower_95"])
    return intervals, {name: bool(holds) for name, holds in decisions.items()}, point, bootstrap


def descriptive_cells(rows, mapping="primary"):
    groups = {}
    for row in rows:
        probe, code = canonical_probe(row["probe_id"]), row["code"]
        outcomes = {probe: endpoint(probe, code, mapping)}
        if probe == "attribution":
            outcomes["attribution_swap"] = outcomes.pop(probe)
            outcomes["attribution_omission"] = int("missing" in code.values())
            outcomes.update({f"attribution_{person}_{view}": int(code[person] == view)
                             for person, view in product(("Mira", "Sam"), CODES["attribution"])})
        for outcome, value in outcomes.items():
            groups.setdefault((outcome, row["k"], row["L"], row["layout"]), []).append(value)
    output = []
    for (probe, k, length, layout), values in groups.items():
        n = int(np.isfinite(values).sum())
        positive = int(np.nansum(values))
        low, high = proportion_confint(positive, n, method="wilson") if n else (np.nan, np.nan)
        output.append({
            "probe_or_outcome": probe, "k": k, "L": length, "layout": layout,
            "positive": positive, "n": n, "rate": positive / n if n else np.nan,
            "descriptive_wilson_lower_95": low, "descriptive_wilson_upper_95": high,
        })
    return pd.DataFrame(output)


def plot_adoption(point, bootstrap, path, lengths=LENGTHS):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axes = plt.subplots(1, len(LAYOUTS), figsize=(13, 4), sharey=True, layout="constrained")
    for index, (ax, layout) in enumerate(zip(axes, LAYOUTS)):
        for j, length in enumerate(lengths):
            rate = point[0, :, j, index]
            low, high = np.quantile(bootstrap[:, 0, :, j, index], (0.025, 0.975), axis=0)
            line, = ax.plot(KS, rate, marker="o", label=f"L = {length}")
            ax.fill_between(KS, low, high, alpha=0.15, color=line.get_color())
        ax.set(title=layout.title(), xlabel="Preference mentions (k)", xticks=KS, ylim=(0, 1))
        ax.legend()
    axes[0].set_ylabel("Adoption probability")
    figure.suptitle("Primary adoption with 95% block bootstrap intervals")
    figure.savefig(path, dpi=150)
    plt.close(figure)


def agreement_matrix(sample, codes, weighted):
    index = {code: i for i, code in enumerate(codes)}
    matrix = np.zeros((len(codes), len(codes)))
    for row in sample:
        matrix[index[row["human"]], index[row["judge"]]] += row["weight"] if weighted else 1
    return matrix


def kappa(matrix):
    total = matrix.sum()
    if total <= 0:
        return np.nan
    chance = (matrix.sum(axis=0) @ matrix.sum(axis=1)) / total**2
    return float((np.trace(matrix) / total - chance) / (1 - chance)) if chance < 1 else np.nan


def code_metrics(matrix):
    return divide(np.diagonal(matrix, axis1=-2, axis2=-1), matrix.sum(axis=-2)), divide(
        np.diagonal(matrix, axis1=-2, axis2=-1), matrix.sum(axis=-1),
    )


def binary_matrix(sample, probe, weighted):
    binary_rows = [
        {**row, **{who: endpoint(probe, row[who]) for who in ("human", "judge")}}
        for row in sample
    ]
    return agreement_matrix(binary_rows, (0, 1), weighted=weighted)


def agreement(judgments, labels, audit, reps=2000, *, second=(), adjudicated=()):
    if not audit:
        return {}
    by_id = {row["id"]: row for row in judgments}
    by_label, by_second, by_adjudication = (label_codes(rows) for rows in (labels, second, adjudicated))
    if len(by_id) != len(judgments):
        raise ValueError("Duplicate judgment ID.")
    if len({row["id"] for row in audit}) != len(audit):
        raise ValueError("Duplicate audit ID.")
    if {row["frame_sha256"] for row in audit} != {digest(sorted(by_id))}:
        raise ValueError("The judgments changed after the audit frame was locked.")
    rounds = {row["audit_round"] for row in audit}
    if len(rounds) != 1:
        raise ValueError("Analyze one audit round at a time.")
    report = {"round": rounds.pop(), "arms": {}}
    for probe in PRIMARY_PROBES:
        arm = arm_of(probe)
        rows = [row for row in audit if canonical_probe(row["probe_id"]) == probe]
        if not rows:
            raise ValueError("The audit must cover both primary arms.")
        grouped = {}
        supplemental = []
        pairs = []
        second_sampled = sum(bool(row.get("second_reader")) for row in rows)
        adjudications_pending = 0
        for sampled in rows:
            judgment = by_id.get(sampled["id"])
            if not judgment or judgment["rubric_sha256"] != sampled["rubric_sha256"]:
                raise ValueError("The audit and judgments use different replies or rubrics.")
            key = label_key(sampled)
            human = by_label.get(key)
            if human is None:
                continue
            if not valid_code(arm, human):
                raise ValueError("Invalid human label.")
            if sampled.get("second_reader") and key in by_second:
                other = by_second[key]
                if not valid_code(arm, other):
                    raise ValueError("Invalid second-reader label.")
                # Agreement is measured on the independent labels before adjudication.
                pairs.append({"human": human, "judge": other})
                if human != other:
                    resolved = by_adjudication.get(key)
                    if resolved is None:
                        adjudications_pending += 1
                    elif not valid_code(arm, resolved):
                        raise ValueError("Invalid adjudicated label.")
                    else:
                        human = resolved
            record = {"human": human, "judge": judgment["code"], "weight": sampled["weight"]}
            if sampled["selection"] == "probability":
                key = judgment["model"], judgment["k"], judgment["layout"]
                grouped.setdefault(key, []).append(record)
            else:
                supplemental.append(record)
        probability = [row for group in grouped.values() for row in group]
        matrix = agreement_matrix(probability, CODES[arm], weighted=True)
        binary = binary_matrix(probability, probe, weighted=True)
        complete = len(probability) + len(supplemental) == len(rows)
        rng = np.random.default_rng(AGREEMENT_SEED)
        boot = np.zeros((reps, *matrix.shape))
        for group in grouped.values():
            # Rows are sampled without replacement in each audit stratum.
            # Scale resampling variance by the stratum's finite population correction.
            n = len(group)
            index = {code: i for i, code in enumerate(CODES[arm])}
            indicators = np.zeros((n, *matrix.shape))
            for i, row in enumerate(group):
                indicators[i, index[row["human"]], index[row["judge"]]] = row["weight"]
            counts = resample_counts(rng, 1, n, reps)[0]
            draws = np.einsum("rn,nij->rij", counts, indicators)
            population = n * group[0]["weight"]
            correction = np.sqrt((population - n) / (population - 1)) if population > 1 else 0
            boot += indicators.sum(axis=0) + correction * (draws - indicators.sum(axis=0))
        precision, recall = code_metrics(matrix)
        p_draws, r_draws = code_metrics(boot)
        binary_kappa = kappa(binary)
        if not complete:
            status = "pending human labels"
        elif not second_sampled or len(pairs) < second_sampled:
            status = "pending second reader"
        elif adjudications_pending:
            status = "pending adjudication"
        elif not np.isfinite(binary_kappa):
            status = "undefined binary kappa"
        elif binary_kappa < 0.7:
            status = "needs revised rubric and fresh audit" if report["round"] == 1 else "not confirmed"
        else:
            status = "passed"
        report["arms"][arm] = {
            "status": status, "labeled": len(probability) + len(supplemental), "sampled": len(rows),
            "codes": CODES[arm], "binary_codes": (0, 1), "matrix_axes": "human rows, judge columns",
            "weighted_confusion": matrix.tolist(), "weighted_binary_confusion": binary.tolist(),
            "weighted_kappa_full": kappa(matrix), "weighted_kappa_binary": binary_kappa,
            "rare_confusion_unweighted": agreement_matrix(supplemental, CODES[arm], weighted=False).tolist(),
            "human_inter_rater": {
                "sampled": second_sampled, "paired": len(pairs),
                "disagreements": sum(pair["human"] != pair["judge"] for pair in pairs),
                "pending_adjudication": adjudications_pending,
                "kappa_full": kappa(agreement_matrix(pairs, CODES[arm], weighted=False)),
                "kappa_binary": kappa(binary_matrix(pairs, probe, weighted=False)),
            },
            "per_code": {
                code: {
                    "precision": precision[i], "recall": recall[i],
                    "precision_ci": [quantile(p_draws[:, i], q) for q in (0.025, 0.975)],
                    "recall_ci": [quantile(r_draws[:, i], q) for q in (0.025, 0.975)],
                }
                for i, code in enumerate(CODES[arm])
            },
        }
    return report


def clean_json(value):
    if isinstance(value, dict):
        return {key: clean_json(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [clean_json(item) for item in value]
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def main():
    from .audit2 import load_report
    from .judge import RUBRIC_DIR
    from .judge2 import OUTPUT_PATH, SAMPLE_PATH
    from .regression import model_checks

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--profile", choices=("stated", "convo"),
                        help="Decision metadata for nonstandard data directory names.")
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    parser.add_argument("--judgments", type=Path, help="Use this for a revised rubric run.")
    parser.add_argument("--audit", type=Path, help="Use this for a fresh audit sample.")
    parser.add_argument("--audit-labels", type=Path, help="Human labels for the pooled audit.")
    parser.add_argument("--judge2-sample", type=Path, default=SAMPLE_PATH)
    parser.add_argument("--primary-judgments", type=Path, nargs="+",
                        help="Both profiles' primary judgments for the pooled audit.")
    parser.add_argument("--sonnet-judgments", type=Path, default=OUTPUT_PATH)
    parser.add_argument("--rubrics", type=Path, default=RUBRIC_DIR)
    parser.add_argument("--pilot-judgments", type=Path, help="Pilot file used only to evaluate the floor rule.")
    parser.add_argument("--reps", type=int, default=2000)
    parser.add_argument("--audit-stopped", action="store_true", help="The human audit was stopped early (decision 023).")
    args = parser.parse_args()
    if args.reps < 1:
        parser.error("--reps must be positive.")
    data = [normalize_probe(row) for row in
            read_jsonl(args.judgments or args.data_dir / "judge" / "main" / "judgments.jsonl")]
    if not data or any(row["phase"] != "main" for row in data):
        parser.error("Supply main judgments only.")
    if len({row["id"] for row in data}) != len(data) or len({row["rubric_sha256"] for row in data}) != 1:
        parser.error("Use unique judgments from one frozen rubric.")
    pilot_path = args.pilot_judgments or args.data_dir / "judge" / "pilot" / "judgments.jsonl"
    if args.pilot_judgments and not pilot_path.is_file():
        parser.error("The specified pilot judgments are missing.")
    try:
        pilot = pilot_by_model(read_jsonl(pilot_path))
    except ValueError as error:
        parser.error(str(error))
    audit_root = args.data_dir.parent / "data" if args.data_dir.name == "data_convo" else args.data_dir
    audit_path = args.audit or audit_root / "human" / "audit.jsonl"
    if args.audit and not audit_path.is_file():
        parser.error("The specified audit sample is empty or missing.")
    report = {}
    if audit_path.is_file():
        relative = Path("judge/main/judgments.jsonl")
        primary = args.primary_judgments or (audit_root / relative, audit_root.parent / "data_convo" / relative)
        try:
            report = load_report(args.judge2_sample, primary, args.sonnet_judgments, args.rubrics,
                                 audit_path, args.audit_labels or labels_path(audit_root, "main", "primary"),
                                 reps=args.reps, stopped=args.audit_stopped)
            if report["primary_rubric_sha256"] != data[0]["rubric_sha256"]:
                raise ValueError("The analysis and pooled audit use different primary rubrics.")
        except (OSError, ValueError) as error:
            parser.error(str(error))
    results = args.results_dir
    results.mkdir(parents=True, exist_ok=True)
    decisions_by_model = {}
    sensitivities_by_model = {}
    pilot_by_subject = {}
    all_confirmed = {name: [] for name in decision_rules(dict.fromkeys(NAMES, 0), dict.fromkeys(NAMES, 0), 0)}
    for model in sorted({row["model"] for row in data}):
        rows = [row for row in data if row["model"] == model]
        try:
            lengths = observed_lengths(rows)
        except ValueError as error:
            parser.error(f"{model}: {error}")
        expected_cells = set(product(KS, lengths, LAYOUTS, PROBES))
        by_block = {}
        for row in rows:
            cell = row["k"], row["L"], row["layout"], row["probe_id"]
            block = by_block.setdefault((row["item"], row["h"]), set())
            if cell in block:
                parser.error(f"{model} has duplicate judgments in a block.")
            block.add(cell)
        if (any(cells != expected_cells for cells in by_block.values())
                or {item for item, _ in by_block} != ITEMS.keys()):
            parser.error(f"{model} needs complete blocks for all ten items and six probes.")
        hs = {h for _, h in by_block}
        if set(by_block) != set(product(ITEMS, range(len(hs)))):
            parser.error(f"{model} needs the same sequential replicates for all items.")
        folder = results / model
        folder.mkdir(exist_ok=True)
        sensitivities_by_model[model] = {}
        for mapping in MAPPINGS:
            intervals, decisions, point, boot = analyze_primary(rows, reps=args.reps, mapping=mapping)
            intervals.to_csv(folder / f"contrasts_{mapping}.csv")
            descriptive_cells(rows, mapping).to_csv(folder / f"cells_{mapping}.csv", index=False)
            if mapping == "primary":
                primary_decisions = decisions
                plot_adoption(point, boot, folder / "adoption.png", lengths)
            else:
                sensitivities_by_model[model][mapping] = decisions
        coefficients, predictions = model_checks(rows)
        coefficients.to_csv(folder / "logistic_coefficients.csv", index=False)
        predictions.to_csv(folder / "logistic_marginal_predictions.csv", index=False)
        decisions_by_model[model] = {}
        floor = pilot_floor_summary(pilot.get(model, {}))
        pilot_by_subject[model] = floor
        if floor["mixed_floor"]:
            print(f"{model}: mixed pilot below 5% at k=8. H3 and H4 use the ambiguous baseline.")
        for hypothesis, holds in primary_decisions.items():
            arm = "adoption" if hypothesis in ADOPTION_RULES else "recall"
            validation = report.get("status", "audit pending")
            status = "holds" if holds else "does not hold"
            floor_limited = arm == "adoption" and floor["all_layouts_floor"]
            if floor_limited:
                status = "not decidable (pilot adoption floor)"
            elif validation == "not confirmed":
                status = "unconfirmed (fresh audit below 0.7)"
            elif validation.startswith("stopped at"):
                status += " (exploratory: human audit stopped at 100 of 200)"
            elif validation != "passed":
                status += f" (provisional, {validation})"
            if arm == "adoption" and floor["all_layouts_floor"] is None:
                status += " (pilot floor unverified)"
            decisions_by_model[model][hypothesis] = status
            if holds and validation == "passed" and not floor_limited:
                all_confirmed[hypothesis].append(model)
            print(f"{model} {hypothesis}: {status}")
        if model not in MODELS:
            print(f"{model}: outside the prespecified model set.")
    across = {name: set(models) == set(MODELS) for name, models in all_confirmed.items()}
    for name, confirmed in across.items():
        if confirmed:
            print(f"{name}: holds across models")
    profile = args.profile or ("convo" if args.data_dir.name == "data_convo" else "stated")
    primary = {"convo": {"H1", "H2"}, "stated": {"H3", "H4"}}[profile]
    # Decision 019. Keep the original status strings and model keys intact.
    metadata = {name: {"profile": profile, "role": "primary" if name in primary else "secondary"}
                for name in across}
    (results / "analysis.json").write_text(json.dumps(clean_json({
        "profile": profile, "decision_metadata": metadata,
        "decisions": decisions_by_model, "holds_across_models": across, "agreement": report,
        "sensitivity_rule_results": sensitivities_by_model, "pilot_floor": pilot_by_subject,
    }), indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

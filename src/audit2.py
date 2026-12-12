"""Draw and score the blind human audit after both judges finish."""

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from .analyze import AGREEMENT_SEED, clean_json, code_metrics, endpoint, kappa, quantile
from .common import CONDITION, PRIMARY_PROBES, canonical_probe, digest, encode, exclusive, read_jsonl, write_lines
from .judge import CODES, JUDGE_MODEL, RUBRIC_DIR, arm_of, read_rubrics
from .judge2 import MODEL, OUTPUT_PATH, SAMPLE_PATH, SAMPLE_SIZE, jsonl_rows
from .label_ui import AUDIT_METHOD, BLIND_FIELDS, label_codes, label_key

AUDIT_SEED = 12837
AUDIT_SIZE = 200
AUDIT_PATH = Path("data/human/audit.jsonl")
LABELS_PATH = Path("data/human/main.jsonl")
PRIMARY_PATHS = (Path("data/judge/main/judgments.jsonl"), Path("data_convo/judge/main/judgments.jsonl"))
REPORT_PATH = Path("results/judge_validation.json")
STRATA = ("agree", "disagree")
FULL_CODES = tuple(f"{arm}:{code}" for arm in ("adoption", "recall") for code in CODES[arm])


def sample_judgments(sample, primary, second):
    ids = {row["id"] for row in sample}
    if not ids or len(ids) != len(sample):
        raise ValueError("The locked judge sample must have unique IDs.")
    judges = []
    for source, name in ((primary, "primary"), (second, "Sonnet")):
        indexed = {}
        for row in source:
            identifier = row["id"]
            if identifier not in ids:
                continue
            if identifier in indexed:
                raise ValueError(f"Duplicate sampled judgment for {name}.")
            indexed[identifier] = row
        if len(indexed) != len(sample):
            raise ValueError(f"{name} is missing {len(sample) - len(indexed)} sampled judgments.")
        if len({row["rubric_sha256"] for row in indexed.values()}) != 1:
            raise ValueError(f"{name} must use one frozen rubric.")
        judges.append(indexed)

    joined = []
    for entry in sample:
        identifier = entry["id"]
        first, other = (indexed[identifier] for indexed in judges)
        probe = canonical_probe(entry["probe_id"])
        if probe not in PRIMARY_PROBES:
            raise ValueError("The audit requires primary probes.")
        for judgment in (first, other):
            if (canonical_probe(judgment["probe_id"]) != probe or
                    any(judgment[field] != entry[field] for field in ("model", *CONDITION[:-1])) or
                    judgment.get("profile", entry["profile"]) != entry["profile"]):
                raise ValueError("A judgment does not match the locked sample metadata.")
        blind = {field: first["blind"][field] for field in BLIND_FIELDS}
        if blind != other["blind"] or digest(blind) != entry["blind_sha256"]:
            raise ValueError("A judgment does not match the locked blind fields.")
        joined.append({
            "id": identifier, "model": entry["model"], "profile": entry["profile"], "probe_id": probe,
            "blind": blind, "rubric_sha256": first["rubric_sha256"], "sonnet_sha256": other["rubric_sha256"],
            "primary": first["code"], "sonnet": other["code"],
            "stratum": "agree" if endpoint(probe, first["code"]) == endpoint(probe, other["code"]) else "disagree",
        })
    return joined


def read_frame(sample_path, primary_paths, second_path, rubric_dir):
    sample = read_jsonl(sample_path)
    if len(sample) != SAMPLE_SIZE:
        raise ValueError(f"The locked judge sample must contain {SAMPLE_SIZE} replies.")
    frame = sample_judgments(sample, (row for path in primary_paths for row in jsonl_rows(path)),
                             jsonl_rows(second_path))
    rubrics = read_rubrics(rubric_dir)
    if (frame[0]["rubric_sha256"] != digest(rubrics, JUDGE_MODEL, CODES) or
            frame[0]["sonnet_sha256"] != digest(rubrics, MODEL, CODES)):
        raise ValueError("Both judges must use the same supplied rubric texts.")
    return frame


def frame_hash(frame):
    return digest(sorted((row["id"], row["rubric_sha256"], row["sonnet_sha256"], row["primary"],
                          row["sonnet"], row["model"], row["profile"], row["probe_id"], digest(row["blind"]))
                         for row in frame))


def draw_audit(frame, *, size=AUDIT_SIZE, seed=AUDIT_SEED, previous=()):
    excluded = {row["id"] for row in previous}
    audit_round = 1 + max((row["audit_round"] for row in previous), default=0)
    population = Counter(row["stratum"] for row in frame)
    pools = {group: sorted((row for row in frame if row["stratum"] == group and row["id"] not in excluded),
                           key=lambda row: row["id"]) for group in STRATA}
    if size < 2 or size > sum(map(len, pools.values())):
        raise ValueError("The judge sample has too few eligible replies for the audit.")
    if previous and any(row["rubric_sha256"] == frame[0]["rubric_sha256"] or
                        row["sonnet_sha256"] == frame[0]["sonnet_sha256"] for row in previous):
        raise ValueError("A fresh audit requires new judgments from both judges under the revised rubric.")
    n_disagree = max(size - len(pools["agree"]), min(size // 2, len(pools["disagree"])))
    targets = {"agree": size - n_disagree, "disagree": n_disagree}
    rng = random.Random(seed)
    locked_hash = frame_hash(frame)
    audit = []
    for group, pool in pools.items():
        n = targets[group]
        for row in rng.sample(pool, n):
            audit.append({
                **{key: row[key] for key in ("id", "probe_id", "blind", "rubric_sha256", "sonnet_sha256", "stratum")},
                "method": AUDIT_METHOD, "audit_round": audit_round, "frame_sha256": locked_hash,
                "weight": population[group] / n, "inclusion_weight": len(pool) / n, "eligible": len(pool),
            })
    rng.shuffle(audit)
    return audit


def pair_metrics(rows, left, right, *, weighted=False, reps=0):
    full_index = {code: i for i, code in enumerate(FULL_CODES)}
    full_cells = np.zeros((len(rows), len(FULL_CODES), len(FULL_CODES)))
    binary = np.zeros((2, 2))
    binary_cells = np.zeros((len(rows), 2, 2))
    groups = defaultdict(list)
    for i, row in enumerate(rows):
        probe = row["probe_id"]
        arm = arm_of(probe)
        weight = row["weight"] if weighted else 1
        a, b = (full_index[f"{arm}:{row[key]}"] for key in (left, right))
        full_cells[i, a, b] = weight
        binary[endpoint(probe, row[left]), endpoint(probe, row[right])] += weight
        binary_cells[i, endpoint(probe, row[left]), endpoint(probe, row[right])] = weight
        if reps:
            groups[row["stratum"]].append(i)
    full = full_cells.sum(axis=0)
    result = {
        "n": len(rows), "kappa_full": kappa(full), "kappa_binary": kappa(binary),
        "full_codes": FULL_CODES, "binary_codes": (0, 1), "matrix_axes": [left, right],
        "full_confusion": full.tolist(), "binary_confusion": binary.tolist(),
    }
    if left != "human":
        return result
    precision, recall = code_metrics(full)
    result["per_code"] = {code: {"precision": precision[i], "recall": recall[i]}
                          for i, code in enumerate(FULL_CODES)}
    if reps:
        rng = np.random.default_rng(AGREEMENT_SEED)
        boot = np.zeros((reps, *full.shape))
        boot_binary = np.zeros((reps, 2, 2))
        for indices in groups.values():
            n = len(indices)
            cells = full_cells[indices]
            total = cells.sum(axis=0)
            eligible = rows[indices[0]]["eligible"]
            correction = np.sqrt((eligible - n) / (eligible - 1)) if eligible > 1 else 0
            counts = rng.multinomial(n, np.full(n, 1 / n), size=reps)
            boot += total + correction * (np.einsum("rn,nij->rij", counts, cells) - total)
            bcells = binary_cells[indices]
            btotal = bcells.sum(axis=0)
            boot_binary += btotal + correction * (np.einsum("rn,nij->rij", counts, bcells) - btotal)
        kappas = np.array([kappa(matrix) for matrix in boot_binary])
        kappas = kappas[np.isfinite(kappas)]
        result["kappa_binary_ci"] = [quantile(kappas, q) for q in (0.025, 0.975)]
        p_draws, r_draws = code_metrics(boot)
        for i, code in enumerate(FULL_CODES):
            result["per_code"][code].update({
                "precision_ci": [quantile(p_draws[:, i], q) for q in (0.025, 0.975)],
                "recall_ci": [quantile(r_draws[:, i], q) for q in (0.025, 0.975)],
            })
    return result


def validation_report(frame, labels=(), audit=(), *, reps=2000, stopped=False):
    first = frame[0]
    population = Counter(row["stratum"] for row in frame)
    report = {
        "method": AUDIT_METHOD, "frame_size": len(frame), "frame_strata": dict(population),
        "primary_rubric_sha256": first["rubric_sha256"], "sonnet_rubric_sha256": first["sonnet_sha256"],
        "judge_judge": pair_metrics(frame, "primary", "sonnet"),
        "status": "audit pending",
    }
    if not audit:
        return report
    if len({row["id"] for row in audit}) != len(audit):
        raise ValueError("The human audit contains duplicate IDs.")
    locked_hash = frame_hash(frame)
    rounds = {row["audit_round"] for row in audit}
    if len(rounds) != 1:
        raise ValueError("Analyze one audit round at a time.")
    counts = Counter(row["stratum"] for row in audit)
    by_id = {row["id"]: row for row in frame}
    codes = label_codes(labels)
    labeled = []
    for sampled in audit:
        row = by_id.get(sampled["id"])
        if (row is None or sampled.get("method") != AUDIT_METHOD or sampled["frame_sha256"] != locked_hash or
                any(row[key] != sampled[key] for key in
                    ("probe_id", "blind", "rubric_sha256", "sonnet_sha256", "stratum"))):
            raise ValueError("The human audit does not match the locked paired judgments.")
        group = row["stratum"]
        n = counts[group]
        if (not n <= sampled["eligible"] <= population[group] or
                sampled["weight"] != population[group] / n or sampled["inclusion_weight"] != sampled["eligible"] / n):
            raise ValueError("Invalid human audit weights.")
        if label_key(sampled) in codes:
            code = codes[label_key(sampled)]
            endpoint(row["probe_id"], code)
            labeled.append(row | {"human": code, "weight": sampled["weight"], "eligible": sampled["eligible"]})

    uncovered = sum(population[group] for group in STRATA if not counts[group])
    audit_round = rounds.pop()
    report.update(round=audit_round, sampled=len(audit), labeled=len(labeled), audit_strata=dict(counts),
                  uncovered_frame_replies=uncovered)
    if len(labeled) != len(audit):
        if not stopped:
            return report | {"status": "pending human labels"}
        done = Counter(row["stratum"] for row in labeled)
        labeled = [row | {"weight": population[row["stratum"]] / done[row["stratum"]]} for row in labeled]
        uncovered = sum(population[group] for group in STRATA if not done[group])
        report.update(labeled_strata=dict(done), uncovered_frame_replies=uncovered,
                      stopping_rule="audit stopped early by owner (decision 023); weights use labeled counts")
    report["judge_human"] = {
        name: pair_metrics(labeled, "human", name, weighted=True, reps=reps) for name in ("primary", "sonnet")
    }
    report["by_model_descriptive"] = {
        model: {
            "judge_judge": pair_metrics([row for row in frame if row["model"] == model], "primary", "sonnet"),
            "judge_human": {
                name: pair_metrics([row for row in labeled if row["model"] == model], "human", name, weighted=True)
                for name in ("primary", "sonnet")
            },
        } for model in sorted({row["model"] for row in frame})
    }
    score = report["judge_human"]["primary"]["kappa_binary"]
    if uncovered:
        status = "audit lacks coverage of a comparison stratum"
    elif not np.isfinite(score):
        status = "undefined binary kappa"
    elif score < 0.7:
        status = "needs revised rubric and fresh audit" if audit_round == 1 else "not confirmed"
    else:
        status = "passed"
    if stopped and len(labeled) != len(audit):
        status = f"stopped at {len(labeled)} of {len(audit)} labels: exploratory (blind kappa {score:.2f})"
    return report | {"status": status}


def load_report(sample, primary, second, rubrics, audit, labels, *, reps, stopped=False):
    frozen = read_jsonl(audit)
    if audit.exists() and len(frozen) != AUDIT_SIZE:
        raise ValueError(f"The human audit must contain {AUDIT_SIZE} replies.")
    return validation_report(read_frame(sample, primary, second, rubrics), read_jsonl(labels), frozen, reps=reps, stopped=stopped)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    draw = commands.add_parser("draw")
    summarize = commands.add_parser("report")
    for command in (draw, summarize):
        command.add_argument("--judge2-sample", type=Path, default=SAMPLE_PATH)
        command.add_argument("--primary-judgments", type=Path, nargs="+", default=PRIMARY_PATHS)
        command.add_argument("--sonnet-judgments", type=Path, default=OUTPUT_PATH)
        command.add_argument("--rubrics", type=Path, default=RUBRIC_DIR)
    draw.add_argument("--output", type=Path, default=AUDIT_PATH)
    draw.add_argument("--exclude", type=Path, nargs="+", default=[])
    summarize.add_argument("--audit", type=Path, default=AUDIT_PATH)
    summarize.add_argument("--labels", type=Path, default=LABELS_PATH)
    summarize.add_argument("--output", type=Path, default=REPORT_PATH)
    summarize.add_argument("--reps", type=int, default=2000)
    summarize.add_argument("--stopped", action="store_true", help="Report a human audit stopped before all labels.")
    args = parser.parse_args()
    try:
        if args.command == "draw":
            with exclusive(args.output):
                if args.output.exists():
                    raise ValueError("Use a new filename for each locked audit.")
                previous = [row for path in args.exclude for row in jsonl_rows(path)]
                frame = read_frame(args.judge2_sample, args.primary_judgments, args.sonnet_judgments, args.rubrics)
                audit = draw_audit(frame, previous=previous)
                write_lines(args.output, map(encode, audit))
            print(f"Wrote {len(audit)} blind audit replies to {args.output}.")
        else:
            if args.reps < 1:
                raise ValueError("--reps must be positive.")
            inputs = (args.judge2_sample, *args.primary_judgments, args.sonnet_judgments, args.audit, args.labels)
            if args.output.resolve() in {path.resolve() for path in inputs}:
                raise ValueError("Use an output path separate from the input files.")
            report = load_report(args.judge2_sample, args.primary_judgments, args.sonnet_judgments,
                                 args.rubrics, args.audit, args.labels, reps=args.reps, stopped=args.stopped)
            write_lines(args.output, [json.dumps(clean_json(report), indent=2, allow_nan=False)])
            print(f"{report['status']}. Wrote {args.output}.")
    except (OSError, RuntimeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

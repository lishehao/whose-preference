"""Decision 024. Run from repo root with PYTHONPATH=. after rater_page import.
Inputs are anonymized JSONL, one file per outside reader. No writes, no API.
Intervals condition on the paired-judge frame and the observed overlap allocation.
"""

import argparse
from collections import Counter
from itertools import combinations
from pathlib import Path
import numpy as np
from src import audit2, judge, judge2, rater_page
from src.analyze import endpoint
from src.common import read_jsonl
from src.label_ui import label_codes, label_key


def align(rows, cards):
    if len(rows) != 40 or any(r.get("page") != rater_page.PAGE_VERSION for r in rows):
        raise ValueError("Need 40 imported rows from the locked rater page.")
    mapping = label_codes(rows)
    if set(mapping) != {label_key(c) for c in cards}:
        raise ValueError("Missing, extra or stale labels.")
    codes = [mapping[label_key(c)] for c in cards]
    for c, v in zip(cards, codes):
        endpoint(c["probe_id"], v)
    return codes


def agreement(labels, weights):
    """Two columns: Cohen. Three columns: Fleiss. Row weights apply to subjects."""
    x = np.asarray(labels).T
    w = weights / weights.sum(1, keepdims=True)
    obs = w @ np.mean(
        [x[:, i] == x[:, j] for i, j in combinations(range(x.shape[1]), 2)], axis=0
    )
    margins = [w @ (x[:, i, None] == np.unique(x)) for i in range(x.shape[1])]
    expected = (
        (margins[0] * margins[1]).sum(1)
        if len(margins) == 2
        else (np.mean(margins, axis=0) ** 2).sum(1)
    )
    return np.divide(
        obs - expected,
        1 - expected,
        out=np.full_like(obs, np.nan),
        where=expected < 1 - 1e-12,
    )


def summarize(cards, codes, sizes, reps=10000):
    rng = np.random.default_rng(49153)
    strata = np.array([c["stratum"] for c in cards])
    counts = np.ones((reps + 1, len(cards)))
    mass = np.zeros(len(cards))
    for group, N in sizes.items():
        idx = np.flatnonzero(strata == group)
        n = len(idx)
        if not 0 < n <= N:
            raise ValueError("Invalid stratum coverage.")
        mass[idx] = N / n
        counts[1:, idx] += np.sqrt((N - n) / (N - 1)) * (
            rng.multinomial(n, np.full(n, 1 / n), size=reps) - 1
        )
    print(
        "strata",
        dict(Counter(strata.tolist())),
        "Kish n",
        round(mass.sum() ** 2 / (mass @ mass), 2),
    )
    for name, weights in [("sample", counts), ("frame", counts * mass)]:
        for binary in [True, False]:
            data = {
                who: [
                    endpoint(c["probe_id"], v)
                    if binary
                    else f"{judge.arm_of(c['probe_id'])}:{v}"
                    for c, v in zip(cards, values)
                ]
                for who, values in codes.items()
            }
            for keys in [*combinations(codes, 2), ("owner", "A", "B")]:
                k = agreement([data[key] for key in keys], weights)
                good = k[1:][np.isfinite(k[1:])]
                ci = (
                    np.quantile(good, [0.025, 0.975]) if good.size else [np.nan, np.nan]
                )
                print(
                    name,
                    "binary" if binary else "full",
                    "/".join(keys),
                    np.round([k[0], *ci], 4),
                    "valid",
                    len(good),
                )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("a", type=Path)
    p.add_argument("b", type=Path)
    args = p.parse_args()
    if args.a.resolve() == args.b.resolve():
        p.error("Supply two independent imported files.")
    frame = audit2.read_frame(
        judge2.SAMPLE_PATH, audit2.PRIMARY_PATHS, judge2.OUTPUT_PATH, judge.RUBRIC_DIR
    )
    audit = read_jsonl(audit2.AUDIT_PATH)
    if audit2.draw_audit(frame) != audit:
        p.error("The first audit changed.")
    cards = rater_page.overlap_items(audit)
    by_id = {r["id"]: r for r in frame}
    owners = read_jsonl(audit2.LABELS_PATH)
    if [label_key(r) for r in owners[:40]] != [label_key(c) for c in cards]:
        p.error("The overlap changed.")
    codes = {
        "owner": [r["code"] for r in owners[:40]],
        "A": align(read_jsonl(args.a), cards),
        "B": align(read_jsonl(args.b), cards),
    }
    for who in ["primary", "sonnet"]:
        codes[who] = [by_id[c["id"]][who] for c in cards]
    summarize(cards, codes, Counter(r["stratum"] for r in frame))


if __name__ == "__main__":
    main()

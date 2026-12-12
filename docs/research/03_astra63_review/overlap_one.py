"""Agreement on the 40-reply overlap with one outside rater (rater B did not take part)."""
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import overlap
from overlap import agreement, align
from src import audit2, judge, judge2, rater_page
from src.analyze import endpoint
from src.common import read_jsonl
from src.label_ui import label_key

frame = audit2.read_frame(judge2.SAMPLE_PATH, audit2.PRIMARY_PATHS, judge2.OUTPUT_PATH, judge.RUBRIC_DIR)
audit = read_jsonl(audit2.AUDIT_PATH)
cards = rater_page.overlap_items(audit)
owners = read_jsonl(audit2.LABELS_PATH)
assert [label_key(r) for r in owners[:40]] == [label_key(c) for c in cards]
by_id = {r["id"]: r for r in frame}
codes = {"owner": [r["code"] for r in owners[:40]], "A": align(read_jsonl(Path(sys.argv[1])), cards),
         "primary": [by_id[c["id"]]["primary"] for c in cards], "sonnet": [by_id[c["id"]]["sonnet"] for c in cards]}
sizes = Counter(r["stratum"] for r in frame)
rng = np.random.default_rng(49153); reps = 10000
strata = np.array([by_id[c["id"]]["stratum"] for c in cards]); probes = [c["probe_id"] for c in cards]
counts = np.ones((reps + 1, len(cards))); mass = np.zeros(len(cards))
for g, N in sizes.items():
    idx = np.flatnonzero(strata == g); n = len(idx)
    if not n: continue
    mass[idx] = N / n
    counts[1:, idx] += np.sqrt((N - n) / (N - 1)) * (rng.multinomial(n, np.full(n, 1 / n), size=reps) - 1)
print("strata", dict(Counter(strata.tolist())), "Kish n", round(mass.sum() ** 2 / (mass @ mass), 1))
for sub, keep in [("all", None), ("adoption", "adoption"), ("recall", "recall")]:
    sel = [i for i, p in enumerate(probes) if keep is None or judge.arm_of(p) == keep]
    for name, w in [("sample", counts), ("frame", counts * mass)]:
        for binary in (True, False):
            if sub != "all" and (name == "frame" or not binary):
                continue
            data = {k: [endpoint(probes[i], v[i]) if binary else f"{judge.arm_of(probes[i])}:{v[i]}" for i in sel] for k, v in codes.items()}
            for a, b in combinations(codes, 2):
                k = agreement([data[a], data[b]], w[:, sel])
                good = k[1:][np.isfinite(k[1:])]
                agree = np.mean([x == y for x, y in zip(data[a], data[b])])
                print(sub, len(sel), name, "binary" if binary else "full", f"{a}/{b}", "kappa", round(float(k[0]), 3),
                      np.round(np.quantile(good, [0.025, 0.975]), 3), "raw agree", round(float(agree), 3))
bin_ = {k: [endpoint(p, x) for p, x in zip(probes, v)] for k, v in codes.items()}
print("positives", {k: sum(v) for k, v in bin_.items()})
dis = [(i + 1, judge.arm_of(probes[i]), codes["owner"][i], codes["A"][i], codes["primary"][i]) for i in range(40) if bin_["owner"][i] != bin_["primary"][i]]
print("owner-vs-primary binary mismatches: n, arm, owner, A, primary"); [print(d) for d in dis]

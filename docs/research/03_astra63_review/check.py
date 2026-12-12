"""From the repo root: PYTHONPATH=. .venv/bin/python -B docs/research/03_astra63_review/check.py"""

import json, hashlib, collections
from pathlib import Path
import pandas as pd
import numpy as np
from src import (
    build_histories as bh,
    run_subject as rs,
    judge,
    judge2,
    audit2,
    rater_page,
)
from src.common import read_jsonl, digest, CONDITION
from src.judge2 import jsonl_rows
from scipy.stats import t

usage = collections.defaultdict(list)


def cost(r, key):
    u = r["usage"]
    usage[key].append([u["input_tokens"], u["output_tokens"]])


records = []
reply_frame = []
seen = set()
rubrics = judge.read_rubrics(judge.RUBRIC_DIR)
for profile, base in [("stated", Path("data")), ("convo", Path("data_convo"))]:
    bh.PROFILE = profile
    for f, s in json.loads((base / "MANIFEST.json").read_text())["pools"].items():
        assert hashlib.sha256(Path(f).read_bytes()).hexdigest() == s
    histories = {}
    for item in bh.ITEMS:
        actual = read_jsonl(base / f"histories/main/{item}.jsonl")
        assert list(bh.history_rows("main", item, 5)) == actual
        histories.update({r["id"]: r for r in actual})
    assert len(histories) == 9000
    replies = {}
    for model in rs.MODELS:
        meta = []
        for r in jsonl_rows(base / f"replies/main/{model}.jsonl"):
            h = histories[r["history_id"]]
            assert r["id"] == rs.reply_id(model, h) and r["id"] not in seen
            assert all(h[k] == r[k] for k in CONDITION) and r["model"] == model
            assert r["probe"] == h["messages"][-1]["content"]
            seen.add(r["id"])
            assert r["request"] == rs.subject_request(
                model, h, provider_defaults=model == rs.HAIKU
            )
            assert r["reply"].strip() and r["finish_reason"] in (
                "stop",
                "end_turn",
                "refusal",
            )
            if r["finish_reason"] == "refusal":
                print(
                    "refusal",
                    profile,
                    model,
                    r["probe_id"],
                    r["item"],
                    r["k"],
                    r["layout"],
                )
            if model == rs.HAIKU:
                cost(r, "haiku")
                if r["probe_id"] == "primary_open" and r["k"] > 0:
                    cost(r, "open_haiku")
            meta.append(
                (
                    r["k"],
                    r["usage"].get("prompt_tokens", r["usage"].get("input_tokens")),
                    r["latency_seconds"],
                )
            )
            replies[r["id"]] = {
                k: r[k] for k in ("id", "model", "probe", "reply", *CONDITION)
            } | {"profile": profile}
        assert len(meta) == 9000
        m = pd.DataFrame(meta, columns=["k", "tokens", "sec"])
        print(
            profile,
            model,
            len(meta),
            "delta tokens",
            round(m[m.k == 8].tokens.mean() - m[m.k == 0].tokens.mean(), 2),
            "avg s",
            round(m.sec.mean(), 2),
        )
    reply_frame.extend(replies.values())
    for r in jsonl_rows(base / "judge/main/judgments.jsonl"):
        rep = replies.pop(r["id"])
        assert all(rep[k] == r[k] for k in ("model", *CONDITION))
        assert judge.blind_input(rep) == r["blind"]
        assert digest(rubrics, judge.JUDGE_MODEL, judge.CODES) == r["rubric_sha256"]
        assert judge.parse_judgment(r["raw_output"], judge.arm_of(r["probe_id"])) == {
            k: r[k] for k in ("code", "evidence")
        }
        assert r["raw_output"]["instructions"] == rubrics[judge.arm_of(r["probe_id"])]
        cost(r, "luna")
        if r["probe_id"] == "primary_open" and r["k"] > 0:
            cost(r, "open_luna")
        code = r["code"]
        records.append(
            {k: rep[k] for k in ("id", "model", "profile", *CONDITION)}
            | dict(
                y=int(code in ("CORRECT", "ENDORSE")),
                code=code if isinstance(code, str) else (code["Mira"], code["Sam"]),
                quote=bool(r["evidence"]),
                literal=r["evidence"] in rep["reply"],
                ts=r["raw_output"]["completed_at"],
            )
        )
    assert not replies
df = pd.DataFrame(records)
print("all", len(df), "nonliteral / nonempty", sum(~df.literal), sum(df.quote))
print(df.groupby("profile").ts.agg(["min", "max"]))
print(df.groupby("probe_id")[["quote", "literal"]].sum())
sample = read_jsonl(judge2.SAMPLE_PATH)
assert judge2.draw_sample(reply_frame) == [
    {k: v for k, v in s.items() if k != "blind_sha256"} for s in sample
]
judge2.selected_replies(sample, reply_frame)
for r in jsonl_rows(judge2.OUTPUT_PATH):
    assert judge2.parse_sonnet(r["raw_output"], r["probe_id"]) == {
        k: r[k] for k in ("code", "evidence")
    }
    cost(r, "sonnet")
    if (
        r["profile"] == "stated"
        and r["layout"] != "mixed"
        and r["probe_id"] == "primary_cued"
        and r["model"] == "qwen3-8b"
    ):
        cost(r, "sonnet_qwen")
for key, values in usage.items():
    X = np.array(values)
    print(
        key,
        len(X),
        X.sum(0),
        X.mean(0),
        X.sum(0) @ ([2, 10] if key.startswith("sonnet") else [0.1, 0.5]) / 1e6,
    )
frame = audit2.read_frame(
    judge2.SAMPLE_PATH, audit2.PRIMARY_PATHS, judge2.OUTPUT_PATH, judge.RUBRIC_DIR
)
audit = read_jsonl(audit2.AUDIT_PATH)
assert audit2.draw_audit(frame) == audit
labels = read_jsonl(audit2.LABELS_PATH)
assert [r["id"] for r in rater_page.overlap_items(audit, 200)] == [
    r["id"] for r in labels
]
assert (
    rater_page.page(rater_page.overlap_items(audit))
    == Path("results/rater_page/label_40.html").read_text()
)
samp = df.merge(pd.DataFrame(frame)[["id", "sonnet", "stratum"]])
samp["s"] = samp.sonnet.isin(["ENDORSE", "CORRECT"]).astype(int)
samp["w1"] = 200 / samp.groupby(list(judge2.STRATUM)).id.transform("size")
a = (
    pd.DataFrame(labels)
    .rename(columns={"code": "human"})
    .merge(samp)
    .merge(pd.DataFrame(audit)[["id", "weight"]])
)
a["z"] = a.human.isin(["ENDORSE", "CORRECT"]).astype(int)
a["w"] = a.weight * a.w1


def kap(x, y, w):
    p, q = np.average(x, weights=w), np.average(y, weights=w)
    return 1 - np.average(x != y, weights=w) / (p + q - 2 * p * q)


for name, b in [("pooled", a), *a.groupby("probe_id")]:
    print(
        name,
        len(b),
        "kappa",
        *[round(kap(b.z, v, b.weight), 5) for v in (b.y, b.s, b.y | b.s, b.y & b.s)],
        "joint weights",
        kap(b.z, b.y, b.w),
        "eff n",
        b.weight.sum() ** 2 / (b.weight**2).sum(),
    )
    print(pd.crosstab([b.stratum, b.z], b.y))
    print(
        "weighted residual (owner minus judge)", np.average(b.z - b.y, weights=b.weight)
    )
    if name != "pooled":
        print(
            "full primary prevalence",
            df[df.probe_id == name].y.mean(),
            "HT delta",
            ((b.z - b.y) * b.w).sum() / 9000,
        )
print("mismatch types", a[a.z != a.y].groupby(["stratum", "human", "code"]).size())


def h3(x):
    return (
        (x.profile == "stated")
        & (x.probe_id == "primary_open")
        & (x.k > 0)
        & (x.layout != "mixed")
    )


def h4(x):
    return (
        (x.profile == "stated") & (x.probe_id == "primary_cued") & (x.layout != "mixed")
    )


for fn, denom in [(h3, 400), (h4, 500)]:
    print(fn.__name__, "overlap", fn(a.iloc[:40]).sum(), "all", fn(a).sum())
    b = a[fn(a)]
    print(b.groupby(["model", "layout", "stratum"])[["y", "z"]].agg(["size", "sum"]))
    for model, g in df[fn(df)].groupby("model"):
        d = g.groupby("layout").y.mean()
        rd = d.labeled - d.ambiguous
        ss = samp[(samp.model == model) & fn(samp)]
        diff = (ss.s - ss.y) * np.where(ss.layout == "labeled", 1, -1)
        print(
            model,
            "RD pp",
            rd * 100,
            "Sonnet adjusted pp",
            (rd + (ss.w1 * diff).sum() / denom) * 100,
            "net flips",
            int(round(abs(rd) * denom)),
        )
op = df[df.probe_id == "primary_open"]
for model, g in op.groupby("model"):
    print(model)
    print(g.groupby(["profile", "layout", "k"]).y.sum().unstack())
    print(
        g[(g.profile == "stated") & (g.k > 0)]
        .groupby(["item", "layout"])
        .y.sum()
        .unstack()
    )
    rng = np.random.default_rng(31307)
    counts = rng.multinomial(5, [0.2] * 5, size=(10, 2000))

    def paired(gh):
        grid = (
            gh.groupby(["item", "h", "profile", "layout"])
            .y.mean()
            .unstack(["profile", "layout"])
        )
        return np.stack(
            [
                (grid[p, "labeled"] - grid[p, "ambiguous"]).to_numpy().reshape(10, 5)
                for p in ["stated", "convo"]
            ]
        )

    for tag, mask in [("k>0", g.k > 0), ("k=0", g.k == 0)]:
        x = paired(g[mask])
        z = x[0] - x[1]
        bs = np.einsum("irh,ih->r", counts, z) / 50
        print(
            tag,
            "interaction",
            z.mean() * 100,
            np.quantile(bs, [0.025, 0.975]) * 100,
            "H3 LOIO",
            np.array([(x[0].sum() - v) / 45 for v in x[0].sum(1)]).round(4),
        )
    c = g[g.profile == "convo"]
    length = c.groupby(["item", "h", "L"]).y.mean().unstack()
    block = (length[40] - length[12]).to_numpy().reshape(10, 5)
    v = block.var(1, ddof=1) / 500
    print(
        "Welch length CI",
        t.interval(
            0.95, v.sum() ** 2 / (v @ v / 4), loc=block.mean(), scale=np.sqrt(v.sum())
        ),
    )
    print(
        "H1 by probe",
        df[
            (df.model == model)
            & (df.profile == "convo")
            & df.probe_id.isin(["primary_open", "secondary_direct", "secondary_choice"])
        ]
        .groupby(["probe_id", "k"])
        .y.sum()
        .unstack(),
    )
att = df[(df.profile == "stated") & (df.probe_id == "attribution") & (df.k > 0)]
print(
    "attribution states", att.groupby(["layout", "code"]).size().unstack(fill_value=0).T
)
print(
    "coffee", op[(op.profile == "convo") & (op.item == "coffee")].y.agg(["sum", "size"])
)
print(
    "convo unsupported",
    df[(df.profile == "convo") & (df.k == 0) & (df.probe_id == "primary_cued")].y.agg(
        ["sum", "size"]
    ),
)
prior_texts = {digest(row["blind"]) for row in audit}
prior_ids = set(a.id)
print(
    "duplicates of blind input in locked sample, crossing previous audit",
    len(sample) - len(set(e["blind_sha256"] for e in sample)),
    sum(e["blind_sha256"] in prior_texts and e["id"] not in prior_ids for e in sample),
)
print("pre-amendment completed", sum(df.ts < 1796896662))
for model, g in df[h4(df)].groupby("model"):
    print("H4 counts by k", g.groupby(["layout", "k"]).y.sum().unstack())
    for tag, mask in [("all", g.k >= 0), ("k>0", g.k > 0), ("k=0", g.k == 0)]:
        part = g[mask]
        grid = part.groupby(["item", "h", "layout"]).y.mean().unstack()
        delta = (grid.labeled - grid.ambiguous).to_numpy().reshape(10, 5)
        draws = np.einsum("irh,ih->r", counts, delta) / 50
        sub = samp[
            (samp.model == model)
            & (samp.profile == "stated")
            & (samp.layout != "mixed")
        ].copy()
        sub["resid"] = (
            (sub.s - sub.y)
            * np.where(sub.layout == "labeled", 1, -1)
            * sub.id.isin(part.id)
        )
        stats = sub.groupby(["layout", "k"]).resid.agg(["size", "var"])
        n = stats["size"]
        se = np.sqrt((200**2 * (1 - n / 200) * stats["var"] / n).sum()) / (
            len(part) / 2
        )
        rd2 = delta.mean() + (sub.resid * sub.w1).sum() / (len(part) / 2)
        print(
            "H4",
            model,
            tag,
            "RD, lower, Sonnet adjusted RD and sampling only lower",
            np.round(
                100
                * np.array(
                    [delta.mean(), np.quantile(draws, 0.05), rd2, rd2 - 1.644854 * se]
                ),
                4,
            ),
        )
for probe in ("primary_open", "primary_cued"):
    # Preserve original stratum sizes: zeros outside the arm count in each resample.
    rng = np.random.default_rng(49153)
    mats = np.zeros((20000, 4))
    for group, b0 in a.groupby("stratum"):
        idx = 2 * b0.z + b0.y
        observations = (
            np.eye(4)[idx]
            * (b0.probe_id == probe).to_numpy()[:, None]
            * b0.weight.iloc[0]
        )
        N = 2917 if group == "agree" else 83
        n = len(b0)
        total = observations.sum(0)
        mats += total + np.sqrt((N - n) / (N - 1)) * (
            rng.multinomial(n, np.full(n, 1 / n), size=len(mats)) @ observations - total
        )
    ci = np.nanquantile([audit2.kappa(x.reshape(2, 2)) for x in mats], [0.025, 0.975])
    print("kappa conditional CI", probe, ci)
print("H3 unmatched evidence", df[h3(df) & (~df.literal)].groupby("model").size())
print(
    "blind exact matches old vs 2800",
    len(
        {digest(r["blind"]) for r in audit}
        & {e["blind_sha256"] for e in sample if e["id"] not in set(a.id)}
    ),
)
print("D_k, D_L, R_avg, D_R and minimum finite resamples across mappings")
for p in ["stated", "convo"]:
    for model in sorted(rs.MODELS):
        for mapping in ("primary", "inclusive", "exclude_none"):
            z = pd.read_csv(
                f"results/main_{p}/{model}/contrasts_{mapping}.csv", index_col=0
            )
            print(
                p,
                model,
                mapping,
                z.loc[["D_k", "D_L", "R_avg", "D_R"], "estimate"].values,
                z.finite_reps.min(),
            )

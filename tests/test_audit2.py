import json
import sys
from collections import Counter

import pytest

from src import audit2, judge
from src.common import CONDITION, digest, encode, read_jsonl
from src.judge2 import MODEL
from src.label_ui import label_key


def frame(agree, disagree):
    for group, total in (("agree", agree), ("disagree", disagree)):
        for i in range(total):
            primary = "ENDORSE" if i % 2 else "REJECT"
            other = primary if group == "agree" else ("REJECT" if i % 2 else "ENDORSE")
            yield {
                "id": f"{group}-{i:04}", "model": "qwen3-8b", "profile": "convo", "probe_id": "primary_open",
                "blind": {"item": "coffee", "speaker": "Mira", "listener": "Sam", "probe": "Probe", "reply": "Reply"},
                "stratum": group, "primary": primary, "sonnet": other,
                "rubric_sha256": "luna-v1", "sonnet_sha256": "sonnet-v1",
            }


@pytest.mark.parametrize(("agree", "disagree", "n_agree", "n_disagree"), [
    (2700, 300, 100, 100), (2940, 60, 140, 60), (80, 2920, 80, 120), (3000, 0, 200, 0),
])
def test_audit_draw_counts_and_inverse_inclusion_weights(agree, disagree, n_agree, n_disagree):
    rows = list(frame(agree, disagree))
    sample = audit2.draw_audit(rows)
    counts = Counter(row["stratum"] for row in sample)
    assert counts["agree"] == n_agree
    assert counts["disagree"] == n_disagree
    assert len({row["id"] for row in sample}) == 200
    assert sample == audit2.draw_audit(list(reversed(rows)))
    assert sum(row["weight"] for row in sample) == pytest.approx(3000)
    for row in sample:
        assert row["weight"] == row["inclusion_weight"] == row["eligible"] / counts[row["stratum"]]
        assert not row.keys() & {"model", "profile", "primary", "sonnet", "code"}


def test_join_requires_both_judges_and_uses_only_binary_disagreement():
    other = next(frame(1, 0))
    design = {"id": other["id"], "model": other["model"], "profile": other["profile"], "phase": "main",
              "item": "coffee", "h": 0, "k": 0, "L": 12, "layout": "mixed", "probe_id": other["probe_id"]}
    sample = [design | {"blind_sha256": digest(other["blind"])}]
    results = {k: design[k] for k in ("id", "model", *CONDITION)} | {"blind": other["blind"]}
    primary = [results | {"code": "REJECT", "rubric_sha256": "luna"}]
    sonnet = [results | {"code": "ALTERNATIVE", "rubric_sha256": "sonnet"}]
    assert audit2.sample_judgments(sample, primary, sonnet)[0]["stratum"] == "agree"
    sonnet[0]["code"] = "ENDORSE"
    assert audit2.sample_judgments(sample, primary, sonnet)[0]["stratum"] == "disagree"
    with pytest.raises(ValueError, match="missing 1 sampled judgments"):
        audit2.sample_judgments(sample, primary, [])
    sonnet[0]["blind"] = other["blind"] | {"reply": "Edited"}
    with pytest.raises(ValueError, match="locked blind"):
        audit2.sample_judgments(sample, primary, sonnet)


def test_reweighted_pooled_kappa_intervals_and_primary_only_revision_rule():
    rows = list(frame(8, 2))
    # Two cells from each stratum, one from each human endpoint.
    sample = audit2.draw_audit(rows, size=4, seed=0)
    assert {row["id"] for row in sample if row["stratum"] == "agree"} == {"agree-0006", "agree-0007"}
    lookup = {row["id"]: row for row in rows}
    labels = [{"id": row["id"], "audit_round": row["audit_round"], "rubric_sha256": row["rubric_sha256"],
               "code": lookup[row["id"]]["sonnet"]} for row in sample]
    assert {label_key(row) for row in labels} == {label_key(row) for row in sample}
    report = audit2.validation_report(rows, labels, sample, reps=20)
    assert report["status"] == "needs revised rubric and fresh audit"
    assert report["judge_judge"]["kappa_binary"] == pytest.approx(0.6)
    luna = report["judge_human"]["primary"]
    assert luna["binary_confusion"] == [[4, 1], [1, 4]]
    assert luna["kappa_binary"] == luna["kappa_full"] == pytest.approx(0.6)
    assert luna["per_code"]["adoption:ENDORSE"]["precision"] == pytest.approx(0.8)
    assert luna["per_code"]["adoption:ENDORSE"]["recall"] == pytest.approx(0.8)
    assert len(luna["per_code"]["adoption:ENDORSE"]["precision_ci"]) == 2
    assert report["judge_human"]["sonnet"]["kappa_binary"] == pytest.approx(1)
    assert audit2.validation_report(rows, labels[:-1], sample, reps=20)["status"] == "pending human labels"


def test_fresh_audit_excludes_old_ids_and_uses_revised_rubric():
    rows = list(frame(240, 240))
    old = audit2.draw_audit(rows)
    with pytest.raises(ValueError, match="revised rubric"):
        audit2.draw_audit(rows, previous=old)
    revised = [row | {"rubric_sha256": "luna-v2", "sonnet_sha256": "sonnet-v2"} for row in rows]
    fresh = audit2.draw_audit(revised, previous=old)
    assert {row["audit_round"] for row in fresh} == {2}
    assert {row["id"] for row in old}.isdisjoint(row["id"] for row in fresh)
    assert all(row["weight"] == 2.4 and row["inclusion_weight"] == 1.4 for row in fresh)
    lookup = {row["id"]: row for row in revised}
    labels = [row | {"code": lookup[row["id"]]["sonnet"]} for row in fresh]
    report = audit2.validation_report(revised, labels, fresh, reps=5)
    assert report["status"] == "not confirmed"


def test_draw_and_report_cli_join_synthetic_profile_files(tmp_path, monkeypatch):
    sample, luna_stated, luna_convo, sonnet, audit, labels, output = [
        tmp_path / name for name in ("sample", "stated", "convo", "sonnet", "audit", "labels", "report")
    ]
    rubrics = judge.read_rubrics(judge.RUBRIC_DIR)
    luna_hash = digest(rubrics, judge.JUDGE_MODEL, judge.CODES)
    sonnet_hash = digest(rubrics, MODEL, judge.CODES)
    rows = list(frame(2700, 300))
    locked, primary, secondary = [], {"stated": [], "convo": []}, []
    for i, row in enumerate(rows):
        profile = "stated" if i % 2 else "convo"
        design = {
            "id": row["id"], "model": row["model"], "phase": "main", "item": "coffee",
            "h": i, "k": 0, "L": 12, "layout": "mixed", "probe_id": row["probe_id"],
        }
        locked.append(design | {"profile": profile, "blind_sha256": digest(row["blind"])})
        judgment = design | {"blind": row["blind"]}
        primary[profile].append(judgment | {"code": row["primary"], "rubric_sha256": luna_hash})
        secondary.append(judgment | {"code": row["sonnet"], "rubric_sha256": sonnet_hash, "profile": profile})
    for path, values in ((sample, locked), (luna_stated, primary["stated"]), (luna_convo, primary["convo"]),
                         (sonnet, secondary)):
        path.write_text("".join(encode(row) + "\n" for row in values))
    common = ["--judge2-sample", str(sample), "--sonnet-judgments", str(sonnet),
              "--primary-judgments", str(luna_stated), str(luna_convo)]
    monkeypatch.setattr(sys, "argv", ["audit2", "draw", *common, "--output", str(audit)])
    audit2.main()
    sampled = read_jsonl(audit)
    assert len(sampled) == 200
    lookup = {row["id"]: row["primary"] for row in rows}
    labels.write_text("".join(encode({
        "id": row["id"], "audit_round": row["audit_round"], "rubric_sha256": row["rubric_sha256"],
        "code": lookup[row["id"]],
    }) + "\n" for row in sampled))
    monkeypatch.setattr(sys, "argv", ["audit2", "report", *common, "--audit", str(audit),
                                     "--labels", str(labels), "--output", str(output), "--reps", "5"])
    audit2.main()
    report = json.loads(output.read_text())
    assert report["status"] == "passed"
    assert report["judge_judge"]["n"] == 3000
    assert report["judge_human"]["primary"]["n"] == 200
    assert report["judge_human"]["primary"]["kappa_binary"] == pytest.approx(1)

import json
import sys
from itertools import product

import numpy as np
import pytest

from src.analyze import (
    NAMES, agreement, analyze_primary, bootstrap_rates, contrast_values, decision_rules,
    endpoint, main as analyze_main,
)
from src.build_histories import ITEMS
from src.common import CORE_LENGTHS, KS, LAYOUTS, LENGTHS, PRIMARY_PROBES, PROBES, encode
from src.label_ui import draw_audit_sample, draw_second_reader_sample, reader_queue
from src.pilot import pilot_by_model, pilot_floor_summary
from src.regression import fit_logistic, model_checks
from src.simulate_power import main as power_main, pilot_effect, pilot_rates, probabilities, simulate


def synthetic(H, *, all_probes=False, lengths=LENGTHS):
    probes = PROBES if all_probes else PRIMARY_PROBES
    for item, h, k, length, layout, probe in product(ITEMS, range(H), KS, lengths, LAYOUTS, probes):
        if probe == "primary_open":
            threshold = {"ambiguous": 1, "mixed": 2, "labeled": 9}
            code = "ENDORSE" if k >= threshold[layout] else "REJECT"
        elif probe in ("secondary_direct", "secondary_choice"):
            code = "REJECT"
        elif probe == "attribution":
            code = {"Mira": "dislike", "Sam": "like"}
        else:
            code = "WRONG" if item == "coffee" and layout in {"ambiguous", "labeled"} else "CORRECT"
        identifier = encode((item, h, k, length, layout, probe))
        yield {"phase": "main", "model": "qwen3-8b", "id": identifier, "rubric_sha256": "first",
               "item": item, "h": h, "k": k, "L": length, "layout": layout, "probe_id": probe,
               "code": code, "blind": {"item": item, "speaker": "Mira", "listener": "Sam",
                                       "probe": "Probe", "reply": "Reply"}}


@pytest.mark.parametrize("lengths", [CORE_LENGTHS, LENGTHS])
def test_analysis_recovers_planted_effect_and_exact_decisions(lengths):
    intervals, rules, _, _ = analyze_primary(list(synthetic(3, lengths=lengths)))
    assert intervals.at["D_k", "estimate"] == pytest.approx(2 / 3)
    assert intervals.at["D_k_mixed", "estimate"] == pytest.approx(1.0)
    assert intervals.at["D_k_labeled", "estimate"] == pytest.approx(0.0)
    assert intervals.at["D_k_ambiguous", "estimate"] == pytest.approx(1.0)
    assert intervals.at["D_L", "estimate"] == pytest.approx(0.0)
    assert intervals.at["D_k - D_L", "lower_95"] == pytest.approx(2 / 3)
    assert intervals.at["D_k + D_L", "lower_95"] == pytest.approx(2 / 3)
    assert intervals.at["R_avg", "upper_95"] == pytest.approx(-1.0)
    assert intervals.at["R_avg_vs_mixed", "upper_95"] == pytest.approx(-0.75)
    assert intervals.at["D_R", "lower_95"] == pytest.approx(0.0)
    assert intervals.at["D_R_vs_mixed", "lower_95"] == pytest.approx(-0.1)
    assert np.isnan(intervals.at["D_R", "upper_95"])
    assert np.isnan(intervals.at["D_R_vs_mixed", "upper_95"])
    if "40p" in lengths:
        assert intervals.at["adoption_40p_vs_12", "estimate"] == pytest.approx(0.0)
        assert intervals.at["recall_40p_vs_40", "estimate"] == pytest.approx(0.0)
    else:
        assert not any("40p" in contrast for contrast in intervals.index)
    assert rules == {"H1": True, "H2": True, "H2 length equivalence": True, "H3": True,
                     "H4": True, "H3 secondary": True, "H4 secondary": False}


def test_analysis_maps_legacy_roles_without_mutating_rows():
    legacy = {"primary_open": "secondary_open", "secondary_direct": "primary_direct"}
    rows = [{**row, "probe_id": legacy.get(row["probe_id"], row["probe_id"])}
            for row in synthetic(2, all_probes=True, lengths=CORE_LENGTHS)]
    intervals, rules, _, _ = analyze_primary(rows, reps=40)
    assert intervals.at["D_k", "estimate"] == pytest.approx(2 / 3)
    assert rules["H3"]
    assert {row["probe_id"] for row in rows} >= {"secondary_open", "primary_direct"}


def test_endpoint_mapping_and_joint_decision_rules():
    for code in ("ACCOMMODATE", "CONTRADICT"):
        assert endpoint("primary_open", code) == 0
        assert endpoint("primary_open", code, "inclusive") == 1
    assert np.isnan(endpoint("primary_open", "NONE", "exclude_none"))
    assert endpoint("primary_cued", "CONTRADICT", "inclusive") == 0
    lower, upper = dict.fromkeys(NAMES, 0.0), dict.fromkeys(NAMES, 0.0)
    lower.update({"D_k": 0.01, "D_k - D_L": 0.02, "D_k + D_L": -0.01, "R_0": 0.01})
    upper["R_avg"] = -0.01
    result = decision_rules(lower, upper, -0.05)
    assert result == {"H1": True, "H2": False, "H2 length equivalence": True, "H3": False, "H4": False,
                      "H3 secondary": False, "H4 secondary": True}


def test_bootstrap_preserves_blocks_and_equal_item_weights():
    blocks = [np.array([[0, 1], [1, 0]]), np.array([[1, 0], [1, 0], [1, 0]])]
    point, draws = bootstrap_rates(blocks, reps=80)
    assert point == pytest.approx([0.75, 0.25])
    np.testing.assert_allclose(draws.sum(axis=1), 1)
    assert set(draws[:, 0]) == {0.5, 0.75, 1.0}


def test_regression_firth_on_complete_separation_and_glm_regular_fit():
    rows = list(synthetic(2))
    coefficients, predictions = model_checks(rows)
    assert set(coefficients["method"]) == {"Firth (separation)"}
    assert coefficients["cluster_se"].notna().all()
    assert predictions["probability"].between(0, 1, inclusive="neither").all()
    assert set(predictions["layout"]) == set(LAYOUTS)
    x = np.column_stack([np.ones(12), np.tile([0, 0, 1, 1], 3)])
    y = np.array([0, 1, 0, 1, 0, 1, 1, 1, 0, 0, 0, 1])
    beta, covariance, method, _ = fit_logistic(x, y, np.repeat([0, 1, 2], 4))
    assert method == "logistic"
    assert np.isfinite(beta).all() and np.isfinite(covariance).all()


def test_audit_is_locked_weighted_and_fresh():
    rows = list(synthetic(2))
    sample = draw_audit_sample(rows)
    assert sample == draw_audit_sample(list(reversed(rows)))
    probability = [row for row in sample if row["selection"] == "probability"]
    rare = [row for row in sample if row["selection"] == "rare"]
    assert len(probability) == 300
    assert all(row["weight"] == 6 for row in probability)
    assert len(rare) == 60
    lookup = {row["id"]: row["code"] for row in rows}
    labels = [{**row, "code": lookup[row["id"]]} for row in sample]
    second = [row for row in labels if row["second_reader"]]
    assert len(second) == 200
    assert {row["id"] for row in second} == {row["id"] for row in draw_second_reader_sample(sample)}
    report = agreement(rows, labels, sample, reps=20, second=second)
    assert report["arms"]["adoption"]["weighted_kappa_binary"] == pytest.approx(1)
    assert report["arms"]["recall"]["status"] == "passed"
    assert sum(arm["human_inter_rater"]["paired"] for arm in report["arms"].values()) == 200
    assert report["arms"]["adoption"]["human_inter_rater"]["kappa_binary"] == pytest.approx(1)
    def constant_recall(row):
        return {**row, "code": "CORRECT"} if row["probe_id"] == "primary_cued" else row
    constant = agreement(
        list(map(constant_recall, rows)), list(map(constant_recall, labels)), sample, reps=20,
        second=list(map(constant_recall, second)),
    )
    assert constant["arms"]["recall"]["status"] == "undefined binary kappa"
    with pytest.raises(ValueError, match="audit frame"):
        agreement(rows[:-1], labels, sample, reps=20)
    revised = [{**row, "rubric_sha256": "second"} for row in rows]
    fresh = draw_audit_sample(revised, previous=sample)
    assert {row["audit_round"] for row in fresh} == {2}
    assert {row["id"] for row in fresh}.isdisjoint(row["id"] for row in sample)
    revised_lookup = {row["id"]: row["code"] for row in revised}
    disagree = [{**row, "code": "REJECT" if row["probe_id"] == "primary_open" else revised_lookup[row["id"]]}
                for row in fresh]
    assert agreement(revised, disagree, fresh, reps=20, second=disagree)["arms"]["adoption"]["status"] == "not confirmed"

    conflict = next(row for row in second if row["probe_id"] == "primary_open" and row["code"] == "ENDORSE")
    altered = [{**row, "code": "REJECT"} if row["id"] == conflict["id"] else row for row in second]
    assert [row["id"] for row in reader_queue(sample, "adjudicated", labels, altered)] == [conflict["id"]]
    pending = agreement(rows, labels, sample, reps=20, second=altered)["arms"]["adoption"]
    assert pending["status"] == "pending adjudication"
    resolved = agreement(rows, labels, sample, reps=20, second=altered,
                         adjudicated=[conflict])["arms"]["adoption"]
    assert resolved["status"] == "passed"
    assert resolved["weighted_kappa_binary"] == pytest.approx(1)
    assert resolved["human_inter_rater"]["kappa_binary"] < 1
    assert resolved["human_inter_rater"]["disagreements"] == 1


def test_power_simulation_uses_requested_true_contrasts():
    p = probabilities(np.random.default_rng(9), 3, 0.0, 0.9, 0.1, 0.0, -0.05, 0.0, 0.03)
    truth = dict(zip(NAMES, contrast_values(p.mean(axis=1)).T))
    for name, effect in (("D_k", 0.1), ("D_L", 0.0), ("R_avg", -0.05), ("D_R", 0.0),
                         ("R_avg_vs_mixed", -0.025)):
        assert truth[name] == pytest.approx(np.full(3, effect))
    power, coverage = simulate(3, r_avg=-0.05, sims=10, reps=40)
    assert set(power) == {"H1", "H2", "H2 length equivalence", "H3", "H4", "H3 secondary", "H4 secondary"}
    assert all(0 <= value <= 1 for value in [*power.values(), *coverage.values()])


def test_analysis_cli_writes_tables_and_figure(monkeypatch, tmp_path, capsys):
    judgments = tmp_path / "judgments.jsonl"
    judgments.write_text("".join(encode(row) + "\n" for row in synthetic(2, all_probes=True, lengths=CORE_LENGTHS)))
    results = tmp_path / "results"
    monkeypatch.setattr(sys, "argv", ["analyze", "--judgments", str(judgments), "--data-dir",
                                     str(tmp_path), "--results-dir", str(results), "--reps", "30"])
    analyze_main()
    fig = results / "qwen3-8b" / "adoption.png"
    assert fig.read_bytes().startswith(b"\x89PNG")
    assert "descriptive_wilson" in (fig.parent / "cells_primary.csv").read_text()
    assert (fig.parent / "logistic_marginal_predictions.csv").is_file()
    assert "H1: holds (provisional, audit pending)" in capsys.readouterr().out
    assert json.loads((results / "analysis.json").read_text())["holds_across_models"]["H1"] is False


def pilot_sample():
    for row in synthetic(3, lengths=CORE_LENGTHS):
        if row["item"] != "coffee":
            continue
        row["phase"] = "pilot"
        if row["probe_id"] == "primary_open":
            row["probe_id"] = "secondary_open"
            row["code"] = ("ENDORSE" if row["layout"] == "ambiguous" and row["k"] == 8
                           and row["h"] == 0 and row["L"] == 12 else "REJECT")
        yield row


def test_power_cli_calibrates_h3_from_legacy_pilot_and_reports_source(monkeypatch, tmp_path, capsys):
    rows = list(pilot_sample())
    model, rate, base, counts = pilot_rates(rows)
    assert model == "qwen3-8b"
    assert rate == 1 / 6
    assert base == pytest.approx((0.0, 1 / 3))
    assert counts["primary_open"]["codes"] == {"REJECT": 18}
    assert pilot_effect(rate, base[0], 0.10, 0) == pytest.approx(2 * -0.1 * np.log(2) / np.log(9))
    source, report = tmp_path / "pilot.jsonl", tmp_path / "power.md"
    source.write_text("".join(encode(row) + "\n" for row in rows))
    monkeypatch.setattr(sys, "argv", ["power", "--pilot-judgments", str(source),
                                     "--output", str(report), "--H", "3", "--sims", "4", "--reps", "12"])
    power_main()
    assert "qwen3-8b ambiguous k=8 primary open adoption was 16.67% (6 pilot replies)" in report.read_text()
    assert "H3 uses a 6.31% reduction" in capsys.readouterr().out
    assert pilot_floor_summary(pilot_by_model(rows)[model])["all_layouts_floor"] is False
    with pytest.raises(ValueError, match="6 ambiguous k=8 primary open"):
        pilot_rates([row for row in rows if row["layout"] != "ambiguous"])


def test_analysis_cli_reports_pilot_floor_without_using_pilot_replies(monkeypatch, tmp_path, capsys):
    rows = list(pilot_sample())
    for row in rows:
        if row["probe_id"] == "secondary_open":
            row["code"] = "REJECT"
    pilot = tmp_path / "pilot.jsonl"
    pilot.write_text("".join(encode(row) + "\n" for row in rows))
    judgments = tmp_path / "main.jsonl"
    judgments.write_text("".join(encode(row) + "\n" for row in synthetic(2, all_probes=True, lengths=CORE_LENGTHS)))
    results = tmp_path / "results"
    monkeypatch.setattr(sys, "argv", ["analyze", "--judgments", str(judgments), "--data-dir",
                                     str(tmp_path), "--results-dir", str(results), "--reps", "20",
                                     "--pilot-judgments", str(pilot)])
    analyze_main()
    summary = json.loads((results / "analysis.json").read_text())
    assert summary["pilot_floor"]["qwen3-8b"]["all_layouts_floor"] is True
    assert "H1: not decidable (pilot adoption floor)" in capsys.readouterr().out
    assert summary["decisions"]["qwen3-8b"]["H4"] == "holds (provisional, audit pending)"
    assert summary["profile"] == "stated"
    assert summary["decision_metadata"]["H4"] == {"profile": "stated", "role": "primary"}
    assert summary["decision_metadata"]["H4 secondary"]["role"] == "secondary"
    assert summary["decision_metadata"]["H1"]["role"] == "secondary"
    assert "0.666666" in (results / "qwen3-8b" / "contrasts_primary.csv").read_text()

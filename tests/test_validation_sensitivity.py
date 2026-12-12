import json
from itertools import combinations, product

import numpy as np
import pandas as pd
import pytest

from src.run_subject import save_config
from src.validation_sensitivity import (
    adjusted_contrast,
    agreement,
    binary_kappa,
    boot_weights,
    prevalence,
)


def test_stratum_census_and_arm_specific_direction():
    audit = pd.DataFrame(
        {
            "stratum": ["agree"] * 4 + ["disagree"] * 2,
            "eligible": [12] * 4 + [2] * 2,
            "weight": [3] * 4 + [1] * 2,
            "owner": [1, 0, 1, 0, 0, 1],
            "luna": [1, 0, 0, 0, 1, 0],
            "sonnet": [1, 0, 0, 0, 0, 1],
            "probe_id": ["primary_open", "primary_cued"] * 3,
            "owner_code": ["ENDORSE", "OMIT", "ENDORSE", "OMIT", "REJECT", "CORRECT"],
            "code": ["ENDORSE", "OMIT", "NONE", "OMIT", "ENDORSE", "OMIT"],
        }
    )
    weights = boot_weights(audit, reps=150)
    assert np.all(weights[:, 4:] == 1)
    np.testing.assert_allclose(weights.sum(axis=1), 14)
    assert np.std(weights[:, ::2].sum(axis=1)) > 0  # arm counts are not fixed
    output = agreement(audit, weights)
    m = output["pooled"]["mismatches"]["all"]
    assert (m["owner_positive_only"], m["luna_positive_only"], m["owner_correct_luna_omit"]) == (2, 1, 1)
    assert m["weighted_owner_positive_only"] == 4
    assert output["primary_open"]["mismatches"]["all"]["luna_positive_only"] == 1
    assert output["primary_cued"]["kappa"]["union"]["estimate"] == 1
    assert output["primary_cued"]["kappa"]["intersection"]["estimate"] == 0
    # Weighted owner-by-Luna counts [[6,1],[4,3]] give expected agreement 1/2.
    assert output["pooled"]["kappa"]["luna"]["estimate"] == pytest.approx(2 / 7)
    singular = binary_kappa(np.zeros(6), np.zeros(6), weights)
    assert np.isnan(singular["estimate"]) and singular["ci95"] == [None, None]


def test_two_phase_estimator_and_variance_by_exhaustive_sampling():
    # One design stratum. Enumerate SRS 4 -> 3 -> 2 with one human stratum.
    data = pd.DataFrame(
        {
            "luna": [0, 1, 1, 0],
            "owner": [1, 1, 0, 1],
            "model": "m",
            "profile": "convo",
            "layout": "mixed",
            "k": 1,
            "probe_id": "primary_open",
        }
    )
    estimates, v1, v2 = [], [], []
    for first in combinations(range(4), 3):
        for second in combinations(first, 2):
            human = data.loc[list(second)].assign(
                stratum="agree", N=4, n=3, eligible=3, w1=4 / 3, weight=3 / 2
            )
            result = prevalence(data, human, "primary_open")
            estimates.append(result["corrected"])
            v1.append(result["phase_one_variance"])
            v2.append(result["phase_two_variance"])
    assert np.mean(estimates) == pytest.approx(0.75)
    assert np.mean(v1) > 0 and np.mean(v2) > 0
    assert np.mean(v1) + np.mean(v2) == pytest.approx(np.var(estimates))


def test_sonnet_residuals_keep_both_probes_in_sampling_denominator():
    rows = []
    for layout, item, h, probe in product(
        ["labeled", "ambiguous"], ["a", "b"], range(2), ["primary_open", "primary_cued"]
    ):
        rows.append(
            dict(
                layout=layout,
                item=item,
                h=h,
                probe_id=probe,
                id=len(rows),
                model="m",
                profile="stated",
                k=1,
                luna=int(layout == "labeled"),
            )
        )
    data = pd.DataFrame(rows)
    sample = data[data.item == "a"].copy()
    sample["sonnet"] = sample.luna
    sample.loc[sample.id == 1, "sonnet"] = 0
    sample.loc[sample.id == 8, "sonnet"] = 1  # other probe, zero contribution
    result = adjusted_contrast(data[data.probe_id == "primary_cued"], sample.assign(N=8, n=4, w1=2), "H4")
    assert result["minimum_flips_to_zero"] == 4
    assert result["luna_pp"] == 100
    assert result["sonnet_adjusted_pp"] == 50
    assert len(result["sonnet_sampling_only_bounds_pp"]) == 1
    assert result["sonnet_sampling_only_bounds_pp"][0] < 50


def test_run_config_does_not_overwrite_the_other_profile(tmp_path):
    path = tmp_path / "summary.json"
    for profile, reason in [("stated", "refusal"), ("convo", "length")]:
        save_config(path, "main", profile, "m", {}, [{"finish_reason": reason, "response_model": "m"}])
    result = json.loads(path.read_text())["main"]
    assert result["stated"]["m"]["finish_reasons"] == {"refusal": 1}
    assert result["stated"]["m"]["truncations"] == 0
    assert result["convo"]["m"]["truncations"] == 1

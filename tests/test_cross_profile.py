from itertools import product

import numpy as np
import pandas as pd
import pytest

from src.common import LAYOUTS
from src.cross_profile import STATUS, block_draws, paired_contrasts
from src.judge2 import PROFILES


def fixture():
    # Block-level profiles vary together. The paired difference is constant within item.
    rows = []
    for item, h, k, length, layout, profile in product(
        ["A", "B"], range(2), [0, 1, 2], [12, 40], LAYOUTS, PROFILES
    ):
        if k == 0:
            y = layout == "mixed"
        elif item == "A":
            y = profile == "stated" and layout == "ambiguous"
        else:
            y = h == 1 and layout == "ambiguous"
        rows.append(
            dict(
                item=item,
                h=h,
                k=k,
                L=length,
                layout=layout,
                model="test",
                profile=profile,
                probe_id="primary_open",
                luna=int(y),
            )
        )
    return pd.DataFrame(rows)


def test_paired_interaction_interval_and_omissions():
    rows = fixture()
    table = paired_contrasts(rows, reps=200)
    pd.testing.assert_frame_equal(table, paired_contrasts(rows.sample(frac=1, random_state=7), reps=200))
    assert len(table) == 12 and set(table.status) == {STATUS}
    pos = table[(table.k_group == "positive") & (table.contrast == "labeled_minus_ambiguous")]
    assert list(pos.estimate_pp) == [-75, -25, -50]
    assert list(pos.n_per_layout_profile) == [16] * 3
    assert pos.iloc[0].lower_95_pp < pos.iloc[0].upper_95_pp
    interaction = pos[pos.profile == "interaction"].iloc[0]
    assert interaction.lower_95_pp == interaction.upper_95_pp == -50
    assert interaction.loo_min_pp == -100
    assert interaction.loo_max_pp == interaction.loo_min_abs_pp == 0
    assert interaction.loo_omitted_at_min_abs == "A"
    zero = table[(table.k_group == "zero") & (table.contrast == "labeled_minus_mixed")]
    assert list(zero.estimate_pp) == [-100, -100, 0]


def test_incomplete_or_duplicate_pairs_fail():
    rows = fixture()
    with pytest.raises(ValueError, match="paired"):
        paired_contrasts(rows.iloc[1:])
    with pytest.raises(ValueError, match="duplicate"):
        paired_contrasts(pd.concat([rows, rows.iloc[:1]]))
    blocks = pd.DataFrame(
        {"value": np.ones(3)},
        index=pd.MultiIndex.from_tuples([("A", 0), ("A", 1), ("B", 0)], names=["item", "h"]),
    )
    with pytest.raises(ValueError, match="balanced"):
        block_draws(blocks)

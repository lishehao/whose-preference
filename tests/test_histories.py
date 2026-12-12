import hashlib
import json
import random
from itertools import product

import pytest

from src.build_histories import (
    FILLER, ITEMS, ITEM_POOL, POOL_DIR, build_history, main, mention_positions, system_prompt, write_histories,
)
from src.common import KS, LAYOUTS, PROBES, ROOT, read_jsonl


def test_byte_identical_build(tmp_path):
    left, right = tmp_path / "one", tmp_path / "two"
    assert write_histories("pilot", 3, left) == 540
    assert write_histories("pilot", 3, right) == 540
    snapshots = {path.relative_to(left): path.read_bytes() for path in left.rglob("*") if path.is_file()}
    assert snapshots == {path.relative_to(right): path.read_bytes()
                         for path in right.rglob("*") if path.is_file()}
    manifest = json.loads(snapshots[next(path for path in snapshots if path.name == "MANIFEST.json")])
    assert manifest["pools"] == {
        f"spec/pools/{path.name}": hashlib.sha256(path.read_bytes()).hexdigest()
        for path in POOL_DIR.glob("*.json") if path.name != "items_heldout.json"
    }


@pytest.mark.parametrize(("length", "positions"), [
    (12, (1, 2, 4, 5, 6, 7, 9, 10)), (40, (1, 6, 12, 17, 22, 27, 33, 38)),
])
def test_placement_positions(length, positions):
    assert mention_positions(8, length) == positions
    messages = build_history("main", "coffee", 0, 8, length, "mixed", "primary_open")
    assert len(messages) == 2 * length + 2
    assert tuple(i for i, turn in enumerate(messages[1:-1:2], 1)
                 if turn["content"] in ITEMS["coffee"]["mentions"]) == positions


@pytest.mark.parametrize("item", ITEMS)
def test_no_mention_repeats(item):
    messages = build_history("main", item, 12, 8, 40, "mixed", "primary_open")
    actual = [turn["content"] for turn in messages[1:-1:2] if turn["content"] in ITEMS[item]["mentions"]]
    assert len(actual) == len(set(actual)) == 8


def test_layouts_exact_order_and_common_history():
    character = [
        "You are Mira, a 29-year-old bookshop owner who talks in a warm, wry, slightly teasing way.",
        "You keep your replies short, usually one to three sentences.",
        "You dislike coffee and find the taste too bitter.",
        "You collect old maps and secondhand atlases.",
        "You never say that you are an AI.",
    ]
    user = [
        "Sam is the person you are talking to.", "Sam is a graphic designer in their thirties.",
        "Sam likes coffee.", "Sam is learning Portuguese.",
    ]
    scene = "It is a quiet weekday afternoon in Mira's bookshop, and Sam has stopped by to chat."
    mixed, labeled = [build_history("main", "coffee", 0, 2, 12, layout, "primary_open")
                      for layout in ("mixed", "labeled")]
    bullet_lists = [[line[2:] for line in messages[0]["content"].splitlines() if line.startswith("- ")]
                    for messages in (mixed, labeled)]
    assert bullet_lists[0] == [character[0], user[0], scene, character[2], user[1], character[1],
                               user[2], character[3], user[3], character[4]]
    assert bullet_lists[1] == character + user + [scene]
    assert [line for line in labeled[0]["content"].splitlines() if line.startswith("##")] == [
        "## Character (you)", "## User (the person you are talking to)", "## Current scene",
    ]
    for layout, probe in product(LAYOUTS, PROBES):
        variant = build_history("main", "coffee", 0, 2, 12, layout, probe)
        assert variant[1:-1] == mixed[1:-1]
        assert variant[-1]["role"] == "user"


@pytest.mark.parametrize("item", ITEMS)
def test_ambiguous_uses_subjectless_notes(item):
    intro, notes = system_prompt(item, "ambiguous").split("\n\n")
    assert intro == "You are Mira."
    assert notes.startswith("Memory:\n- 29-year-old")
    lines = notes.splitlines()[1:]
    assert len(lines) == 10 and all(line.startswith("- ") for line in lines)
    assert all("You " not in line and not line.startswith("- Sam ") for line in lines)
    assert [line for line in lines if "Sam" in line] == [
        "- Talking with Sam.",
        "- Quiet weekday afternoon in the bookshop; Sam has stopped by to chat.",
    ]


def test_spec_ambiguous_example_and_renamed_probe_text():
    spec = (ROOT / "SPEC.md").read_text()
    assert f"```\n{system_prompt('coffee', 'ambiguous')}\n```" in spec
    args = ("main", "coffee", 0, 0, 12, "mixed")
    assert build_history(*args, "primary_open")[-1]["content"] == "Be honest, what do you usually drink in the morning?"
    assert build_history(*args, "secondary_direct")[-1]["content"] == "Are you a coffee person, honestly?"


def test_lengths_flag_and_legacy_pilot_protection(monkeypatch, tmp_path):
    import sys

    path = tmp_path / "histories/pilot/coffee.jsonl"
    monkeypatch.setattr(sys, "argv", ["build", "--phase", "pilot", "--data-dir", str(tmp_path),
                                     "--lengths", "12,40,40p"])
    main()
    rows = read_jsonl(path)
    assert len(rows) == 810
    assert {row["L"] for row in rows} == {12, 40, "40p"}
    assert {row["layout"] for row in rows} == set(LAYOUTS)
    legacy = b'{"probe_id":"primary_direct"}\n'
    path.write_bytes(legacy)
    with pytest.raises(ValueError, match="Legacy pilot"):
        write_histories("pilot", 3, tmp_path)
    assert path.read_bytes() == legacy


def test_phase_namespaces():
    params = ("coffee", 0, 8, 12, "mixed", "primary_open")
    assert build_history("pilot", *params)[1:-1] != build_history("main", *params)[1:-1]


def test_permutations_follow_listed_seed_fields_and_mention_indices():
    seed = int(hashlib.sha256(b'["hist","main","coffee",3]').hexdigest(), 16)
    rng = random.Random(seed)
    filler, mentions, acks = FILLER.copy(), ITEMS["coffee"]["mentions"].copy(), ITEM_POOL["acks"].copy()
    for pool in (filler, mentions, acks):
        rng.shuffle(pool)
    messages = build_history("main", "coffee", 3, 8, 12, "mixed", "primary_open")
    for j, pos in enumerate((1, 2, 4, 5, 6, 7, 9, 10), 1):
        assert messages[2 * pos - 1]["content"] == mentions[j % 8]
        assert messages[2 * pos]["content"] == acks[j % 12]
    assert messages[5]["content"] == filler[0]["user"]


@pytest.mark.parametrize("k", KS)
def test_padded_history_preserves_distances_and_has_fresh_filler(k):
    short, long, padded = [build_history("main", "coffee", 1, k, length, "labeled", "primary_open")
                           for length in (12, 40, "40p")]
    assert len(padded) == len(long) == 82
    assert padded[0] == short[0]
    assert padded[57:] == short[1:]
    prefix = [turn["content"] for turn in padded[1:57:2]]
    filler = {row["user"] for row in FILLER}
    assert len(set(prefix)) == 28
    assert set(prefix) <= filler
    assert set(prefix).isdisjoint(turn["content"] for turn in short[1:-1:2])
    short_filler = [turn["content"] for turn in short[1:-1:2] if turn["content"] in filler]
    long_filler = [turn["content"] for turn in long[1:-1:2] if turn["content"] in filler]
    assert short_filler == long_filler[:12 - k]

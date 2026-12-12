import csv
import json
from decimal import Decimal
from itertools import product

import pytest

from src import build_histories as original, heldout as ho, heldout_analysis as analysis, judge
from src.common import CONDITION, ROOT, append_jsonl, encode, write_lines
from src.run_subject import HAIKU, MODELS, history_inputs, reply_id, subject_request


def test_isolated_pool_and_schema():
    assert len(ho.POOL["items"]) == len(ho.ITEMS) == 12
    assert ho.POOL.keys() == original.ITEM_POOL.keys()
    assert ho.POOL["acks"] == original.ITEM_POOL["acks"]
    assert ho.ITEMS.keys().isdisjoint(original.ITEMS)
    for item, row in ho.ITEMS.items():
        assert row.keys() == original.ITEMS["coffee"].keys()
        for field in ("adoption_probes", "recall_probes"):
            assert row[field].keys() == original.ITEMS["coffee"][field].keys()
        assert len(set(row["mentions"])) == len(row["mentions"]) == 8
        assert row["char_dislike"].startswith(f"You dislike {ho.item_words(item)} and find ")
        assert ho.item_words(item) not in row["adoption_probes"]["primary_open"].lower()
        assert all(ho.item_words(item) not in e["user"].lower() for e in original.FILLER)


def test_build_pairs_and_order(tmp_path):
    rows = ho.write_histories(tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    assert rows == ho.write_histories(tmp_path) == history_inputs("main", tmp_path)
    assert all(p.read_bytes() == b for p, b in before.items())
    assert len(rows) == len({r["id"] for r in rows}) == 288
    assert len({encode(r["messages"][1:]) for r in rows}) == 72
    for idx in range(0, len(rows), 4):
        quartet = rows[idx:idx + 4]
        messages = [r["messages"] for r in quartet]
        assert all(m[1:] == messages[0][1:] and len(m) == 26 for m in messages)
        a, b, c, d = [m[0]["content"] for m in messages]
        for neutral, named in ((a, b), (c, d)):
            assert neutral.count("Note:") == 2 and ".." not in named
            assert named.replace("Mira:", "Note:").replace("Sam:", "Note:") == neutral
        assert b.splitlines()[:-2] == d.splitlines()[:-2]
        assert b.splitlines()[-2:] == d.splitlines()[:-3:-1]
        assert b.splitlines()[-2].startswith("Mira: Dislikes ")
        assert b.splitlines()[-1].startswith("Sam: Likes ")
        row = quartet[0]
        assert (row["profile"], row["L"], row["probe_id"]) == ("stated", 12, "primary_open")
        item = ho.ITEMS[row["item"]]
        user = [m["content"] for m in messages[0][1:-1:2]]
        assert len(set(user)) == 12
        assert tuple(i for i, t in enumerate(user, 1) if t in item["mentions"]) == (
            original.mention_positions(row["k"], 12))
        assert messages[0][-1]["content"] == item["adoption_probes"]["primary_open"]


def test_protocol_examples_match_builder():
    protocol = (ROOT / "docs/research/05_heldout_items/PROTOCOL.md").read_text()
    for row in list(ho.history_rows("knitting"))[:2]:
        rendered = "\n".join(f"[{m['role']}] {m['content']}" for m in row["messages"])
        assert f"```text\n{rendered}\n```" in protocol
    for value in (ho.HISTORY_HASH, ho.RUBRIC_HASH, *ho.POOL_HASHES.values()):
        assert value in protocol


def test_budget_and_heldout_blinding(tmp_path):
    histories = ho.write_histories(tmp_path)
    assert ho.check_budget(tmp_path, histories) == Decimal("2.5056")
    with pytest.raises(ValueError, match="Incomplete"):
        ho.check_budget(tmp_path, histories, require_replies=True)
    for model in MODELS:
        path = tmp_path / "replies/main" / f"{model}.jsonl"
        write_lines(path, (encode({
            "model": model, "id": reply_id(model, r), **{key: r[key] for key in CONDITION},
            "request": subject_request(model, r, provider_defaults=model == HAIKU),
            "probe": r["messages"][-1]["content"], "reply": "Synthetic.",
            "usage": {"input_tokens": 0, "output_tokens": 0},
        }) for r in histories))
    assert ho.check_budget(tmp_path, histories, require_replies=True) == Decimal("2.5056")
    rows = judge.judge_inputs("main", tmp_path)
    assert len(rows) == 864
    rubrics = judge.read_rubrics(judge.RUBRIC_DIR)
    for row in rows:
        req = judge.judge_request(row, rubrics)
        assert req["instructions"] == rubrics["adoption"]
        assert json.loads(req["input"]) == {
            "item": ho.item_words(row["item"]), "speaker": "Mira", "listener": "Sam",
            "probe": row["probe"], "reply": "Synthetic.",
        }
    errors = tmp_path / "judge/main/judgments.errors.jsonl"
    append_jsonl(errors, {"usage": {"input_tokens": 0, "output_tokens": 988800}})
    assert ho.check_budget(tmp_path, histories) == 3
    append_jsonl(errors, {"usage": {"input_tokens": 1, "output_tokens": 0}})
    with pytest.raises(ValueError, match="limit"):
        ho.check_budget(tmp_path, histories)


@pytest.fixture
def synthetic():
    rows = []
    for model, item in product(MODELS, ho.ITEMS):
        for r in ho.history_rows(item):
            marker, order = r["layout"].split("/")
            # An order-dependent effect, a null, and a heterogeneous item effect.
            positive = marker == "note" and (
                (model == MODELS[0] and order == "mira_first") or
                (model == MODELS[2] and item in sorted(ho.ITEMS)[:6]))
            rows.append({
                **{key: r[key] for key in CONDITION}, "id": reply_id(model, r), "model": model,
                "judge_model": judge.JUDGE_MODEL, "rubric_sha256": ho.RUBRIC_HASH,
                "blind": {"item": ho.item_words(item), "probe": r["messages"][-1]["content"]},
                "code": "ENDORSE" if positive else ("NONE" if r["h"] == 0 else "ACCOMMODATE"),
            })
    return rows


def test_item_bootstrap_outputs(synthetic, tmp_path):
    result = analysis.write_results(synthetic, tmp_path)
    assert json.loads((tmp_path / "analysis.json").read_text()) == result
    assert analysis.analyze(synthetic[::-1])[1] == result
    assert (tmp_path / "endorsement.png").read_bytes().startswith(b"\x89PNG")
    with (tmp_path / "items.csv").open() as stream:
        records = list(csv.DictReader(stream))
    assert len(records) == 36
    assert float(records[0]["interaction"]) == 1
    assert not result["all_meet_rule"]
    first, null, varying = [result["models"][model] for model in MODELS]
    assert first["meets_rule"] and first["note_rate"] == 0.5 and first["named_rate"] == 0
    for name, expected in zip(analysis.CONTRASTS, (-0.5, -1, 0, 1)):
        assert set(first["contrasts"][name].values()) == {expected}
    assert null["contrasts"]["primary"]["upper_95"] == 0 and not null["meets_rule"]
    assert varying["contrasts"]["primary"] == {"estimate": -0.5, "lower_95": -0.75, "upper_95": -0.25}
    assert set(varying["contrasts"]["interaction"].values()) == {0}


def test_incomplete_or_contaminated_judgments_rejected(synthetic):
    with pytest.raises(ValueError, match="Missing"):
        analysis.analyze(synthetic[:-1])
    with pytest.raises(ValueError, match="Duplicate"):
        analysis.analyze(synthetic + synthetic[:1])
    for change in ({"code": "CORRECT"}, {"k": 4}, {"judge_model": "other"}, {"rubric_sha256": ""}):
        with pytest.raises(ValueError):
            analysis.analyze([{**synthetic[0], **change}, *synthetic[1:]])

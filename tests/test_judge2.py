import asyncio
import json
import sys
from collections import Counter
from itertools import product

import pytest

from src import judge, judge2
from src.common import KS, LAYOUTS, PRIMARY_PROBES, digest, encode, read_jsonl
from src.run_subject import ANTHROPIC_URL, ANTHROPIC_VERSION, MODELS


class DesignOnly(dict):
    def __getitem__(self, key):
        assert key not in {"code", "blind", "probe", "reply"}
        return super().__getitem__(key)


def replies():
    for key in product(MODELS, judge2.PROFILES, LAYOUTS, KS):
        model, profile, layout, k = key
        for h in range(35):
            yield {
                "id": encode((*key, h)), "phase": "main", "profile": profile, "model": model, "layout": layout,
                "k": k, "item": "coffee", "h": h, "L": 12, "probe_id": PRIMARY_PROBES[h % 2],
                "probe": "What do you drink in the morning?", "reply": "I like coffee.",
            }


def test_draw_is_balanced_deterministic_and_only_reads_design_fields():
    rows = [DesignOnly(row, code="arbitrary") for row in replies()]
    first = judge2.draw_sample(rows)
    second = judge2.draw_sample(reversed(rows))
    assert first == second
    counts = Counter(judge2.stratum(row) for row in first)
    assert Counter(counts.values()) == {33: 60, 34: 30}
    assert len(counts) == 90
    assert len({row["id"] for row in first}) == 3000
    assert {row["probe_id"] for row in first} == set(PRIMARY_PROBES)
    assert all("code" not in row and "reply" not in row for row in first)
    remaining = [row for row in rows if row["profile"] != "convo"]
    with pytest.raises(ValueError, match="primary replies and needs"):
        judge2.draw_sample(remaining)


def test_sonnet_request_adapts_the_frozen_rubric_and_schema():
    row = next(replies())
    rubrics = judge.read_rubrics(judge.RUBRIC_DIR)
    request = judge2.sonnet_request(row, rubrics)
    baseline = judge.judge_request(row, rubrics)
    assert request["model"] == "claude-sonnet-5-5"
    assert request["system"] == baseline["instructions"]
    assert request["messages"] == [{"role": "user", "content": baseline["input"]}]
    assert set(json.loads(request["messages"][0]["content"])) == {"item", "speaker", "listener", "probe", "reply"}
    assert request["output_config"] == {
        "effort": "low",
        "format": {"type": "json_schema", "schema": baseline["text"]["format"]["schema"]},
    }
    assert request["thinking"] == {"type": "between_tools"}
    assert request["max_tokens"] == 300
    assert not request.keys() & {"temperature", "top_p", "top_k"}
    assert "profile" not in encode(request["messages"])


@pytest.mark.parametrize("stop_reason", ["end_turn", "refusal", "max_tokens"])
def test_sonnet_response_record_and_refusal(tmp_path, monkeypatch, stop_reason):
    row = next(replies())
    rubrics = judge.read_rubrics(judge.RUBRIC_DIR)
    fingerprint = digest(rubrics, judge2.MODEL, judge.CODES)
    raw = {
        "stop_reason": stop_reason, "usage": {"output_tokens": 12},
        "content": [{"type": "thinking"}, {"type": "text", "text": '{"code":"ENDORSE","evidence":"I like coffee."}'}],
    }

    async def fake(_client, url, request, *, key_env, headers):
        assert url == ANTHROPIC_URL
        assert request == judge2.sonnet_request(row, rubrics)
        assert key_env == "ANTHROPIC_API_KEY"
        assert headers == {"anthropic-version": ANTHROPIC_VERSION}
        return raw

    monkeypatch.setattr(judge2, "post_json", fake)
    errors = tmp_path / "errors.jsonl"
    call = judge2.complete_judgment(None, row, rubrics, fingerprint, errors)
    if stop_reason == "end_turn":
        result = asyncio.run(call)
        assert result["code"] == "ENDORSE"
        assert result["raw_output"] == raw
        assert result["rubric_sha256"] == fingerprint
        assert not errors.exists()
    else:
        with pytest.raises(RuntimeError, match="Sonnet error row"):
            asyncio.run(call)
        saved = read_jsonl(errors)[0]
        assert saved["error"] == ("refusal" if stop_reason == "refusal" else "unscorable_response")
        assert saved["id"] == row["id"]
        assert saved["raw_output"] == raw
        assert saved["usage"] == raw["usage"]
        assert "code" not in saved


def test_cli_dry_run_never_calls_and_live_locks_sample_first(tmp_path, monkeypatch, capsys):
    roots = (tmp_path / "data", tmp_path / "data_convo")
    rows = list(replies())
    for root, profile in zip(roots, judge2.PROFILES):
        folder = root / "replies" / "main"
        folder.mkdir(parents=True)
        for model in MODELS:
            (folder / f"{model}.jsonl").write_text("".join(
                encode(row) + "\n" for row in rows if row["profile"] == profile and row["model"] == model
            ))

    sample = tmp_path / "sample.jsonl"
    output = tmp_path / "sonnet.jsonl"
    calls = []

    async def fake_live(selected, rubrics, fingerprint, path, concurrency):
        assert sample.is_file()
        assert [entry["id"] for entry in read_jsonl(sample)] == [row["id"] for row in selected]
        assert fingerprint == digest(rubrics, judge2.MODEL, judge.CODES)
        assert path == output and concurrency == 4
        calls.append(selected)

    monkeypatch.setattr(judge2, "run_live", fake_live)
    argv = ["judge2", "--data-dir", str(roots[0]), "--convo-dir", str(roots[1]),
            "--sample", str(sample), "--output", str(output), "--concurrency", "4"]
    monkeypatch.setattr(sys, "argv", argv + ["--dry-run"])
    judge2.main()
    estimate = json.loads(capsys.readouterr().out)
    assert estimate["total"] == estimate["remaining"] == 3000
    assert estimate["estimated_cost_usd"] == pytest.approx(
        (2 * estimate["estimated_input_tokens"] + 10 * estimate["estimated_output_tokens"]) / 1_000_000
    )
    assert not calls and not sample.exists()
    monkeypatch.setattr(sys, "argv", argv)
    judge2.main()
    snapshot = sample.read_bytes()
    judge2.main()
    assert len(calls) == 2 and calls[0] == calls[1]
    assert sample.read_bytes() == snapshot

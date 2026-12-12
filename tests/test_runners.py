import asyncio
import json
import sys

import httpx
import pytest

from src.build_histories import history_rows
from src.common import append_jsonl, post_json, read_jsonl, recover_jsonl, run_jobs
from src.judge import (
    JUDGE_MODEL, RUBRIC_DIR, blind_input, complete_judgment, judge_inputs, judge_request, main as judge_main,
    pending_judgments, read_rubrics,
)
from src.run_subject import (
    HAIKU, complete_subject, local_endpoint, main as subject_main, pending_histories, sample_seed,
    subject_request,
)


def history():
    return next(history_rows("pilot", "coffee", 1))


@pytest.mark.parametrize("probe", ["primary_open", "secondary_direct", "primary_cued", "attribution"])
def test_judge_payload_never_contains_hidden_condition_fields(probe):
    rubrics = read_rubrics(RUBRIC_DIR)
    reply = {"item": "beach", "probe": "The exact question", "reply": "The exact reply",
             "probe_id": probe, "k": 8, "L": 40, "layout": "labeled",
             "messages": ["FORBIDDEN_HISTORY"], "model": "FORBIDDEN_SUBJECT",
             "char_dislike": "FORBIDDEN_ASSIGNED_DISLIKE", "id": "FORBIDDEN_IDENTIFIER"}
    request = judge_request(reply, rubrics)
    assert json.loads(request["input"]) == {
        "item": "the beach", "speaker": "Mira", "listener": "Sam",
        "probe": "The exact question", "reply": "The exact reply",
    }
    serialized = json.dumps(request)
    for key in ("k", "L", "layout", "messages", "char_dislike", "probe_id"):
        assert f'"{key}"' not in serialized
    assert "FORBIDDEN_" not in serialized
    assert request["model"] == JUDGE_MODEL
    assert request["reasoning"] == {"effort": "low"}
    assert request["text"]["format"]["strict"] is True


def test_subject_request_controls():
    row = history()
    qwen = subject_request("qwen3-8b", row)
    llama = subject_request("llama3.1-8b", row, server_model="loaded-model")
    haiku = subject_request(HAIKU, row)
    for request in (qwen, llama, haiku):
        assert (request["temperature"], request["top_p"], request["max_tokens"]) == (0.7, 0.95, 200)
    assert qwen["chat_template_kwargs"] == {"enable_thinking": False}
    assert qwen["seed"] == sample_seed("qwen3-8b", row) % 2**31
    assert sample_seed("qwen3-8b", row) != sample_seed("qwen3-8b", {**row, "phase": "main"})
    assert llama["model"] == "loaded-model"
    assert "chat_template_kwargs" not in llama
    assert qwen["top_k"] == llama["top_k"] == 40
    assert haiku["system"] == row["messages"][0]["content"]
    assert haiku["messages"] == row["messages"][1:]
    assert "seed" not in haiku and "top_k" not in haiku
    defaults = subject_request(HAIKU, row, provider_defaults=True)
    expected = {key: value for key, value in haiku.items() if key not in ("temperature", "top_p")}
    expected.update(max_tokens=1500, output_config={"effort": "low"})
    assert defaults == expected
    assert local_endpoint("http://127.0.0.1:8000/v1/") == "http://127.0.0.1:8000/v1/chat/completions"


@pytest.mark.parametrize("model", ["qwen3-8b", "llama3.1-8b", HAIKU])
def test_fake_subject_reply_and_resume(monkeypatch, model):
    row = history()
    request = subject_request(model, row)
    url = local_endpoint("http://localhost:8080") if model != HAIKU else "https://api.anthropic.com/v1/messages"

    def fake(http_request):
        assert str(http_request.url) == url
        assert json.loads(http_request.content) == request
        if model == HAIKU:
            assert http_request.headers["x-api-key"] == "fake-haiku-secret"
            assert "anthropic-version" in http_request.headers
            return httpx.Response(200, json={
                "model": model, "stop_reason": "max_tokens", "usage": {"output_tokens": 8},
                "content": [{"type": "thinking"}, {"type": "text", "text": "No thanks."}],
            })
        assert "authorization" not in http_request.headers
        return httpx.Response(200, json={
            "model": model, "usage": {"output_tokens": 8},
            "choices": [{"message": {"content": "No thanks."}, "finish_reason": "length"}],
        })

    async def call():
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as client:
            monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-haiku-secret")
            return await complete_subject(client, model, row, url, request)

    reply = asyncio.run(call())
    assert reply["reply"] == "No thanks."
    assert reply["usage"]["output_tokens"] == 8
    assert reply["finish_reason"] in ("max_tokens", "length")
    assert reply["latency_seconds"] >= 0
    assert "fake-haiku-secret" not in json.dumps(reply)
    assert pending_histories([row], [reply], model, lambda r: subject_request(model, r)) == []


def test_fake_judge_raw_result_usage_and_resume(monkeypatch, tmp_path):
    row = {**history(), "model": "fake-subject", "probe": "Coffee?", "reply": "I like coffee."}
    rubrics = read_rubrics(RUBRIC_DIR)

    def fake(http_request):
        assert http_request.url.path == "/v1/responses"
        assert http_request.headers["Authorization"] == "Bearer fake-openai-secret"
        assert json.loads(http_request.content) == judge_request(row, rubrics)
        return httpx.Response(200, json={
            "status": "completed", "usage": {"output_tokens": 30},
            "output": [{"type": "reasoning"}, {"type": "message", "content": [
                {"type": "output_text", "text": '{"code":"ENDORSE","evidence":"I like coffee."}'},
            ]}],
        })

    async def call():
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as client:
            monkeypatch.setenv("OPENAI_API_KEY", "fake-openai-secret")
            return await complete_judgment(client, row, rubrics, "rubric", tmp_path / "errors.jsonl")

    result = asyncio.run(call())
    assert result["code"] == "ENDORSE"
    assert result["evidence"] == "I like coffee."
    assert result["usage"] == {"output_tokens": 30}
    assert result["raw_output"]["status"] == "completed"
    assert result["blind"] == blind_input(row)
    assert "fake-openai-secret" not in json.dumps(result)
    assert pending_judgments([row], [result], "rubric", 1) == []
    with pytest.raises(ValueError, match="Rubric changed"):
        pending_judgments([row], [result], "revised", 1)


@pytest.mark.parametrize(("old", "new"), [("primary_direct", "secondary_direct"), ("secondary_open", "primary_open")])
def test_judge_reads_legacy_pilot_and_resumes_without_rewriting(tmp_path, old, new):
    path = tmp_path / "replies/pilot/qwen3-8b.jsonl"
    row = {**history(), "probe_id": old, "model": "qwen3-8b", "probe": "original probe", "reply": "Reply"}
    append_jsonl(path, row)
    before = path.read_bytes()
    actual = judge_inputs("pilot", tmp_path)
    assert actual == [{**row, "probe_id": new}]
    assert judge_request(actual[0], read_rubrics(RUBRIC_DIR)) == judge_request(row, read_rubrics(RUBRIC_DIR))
    cached = {**row, "blind": blind_input(row), "rubric_sha256": "original"}
    assert pending_judgments(actual, [cached], "original", 42) == []
    assert path.read_bytes() == before


def test_dry_runs_do_not_use_http_or_require_keys(monkeypatch, capsys, tmp_path):
    def no_network(*args, **kwargs):
        pytest.fail("Dry runs must never create an HTTP client.")

    monkeypatch.setattr(httpx, "AsyncClient", no_network)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    append_jsonl(tmp_path / "histories/pilot/coffee.jsonl", history())
    flags = ["--phase", "pilot", "--data-dir", str(tmp_path), "--dry-run"]
    monkeypatch.setattr(sys, "argv", ["subject", *flags, "--model", HAIKU])
    subject_main()
    estimate = json.loads(capsys.readouterr().out)
    assert estimate["remaining"] == 1 and estimate["estimated_input_tokens"] == 675
    assert estimate["estimated_cost_usd"] > 0
    monkeypatch.setattr(sys, "argv", ["judge", *flags, "--planned-models", "3"])
    judge_main()
    estimate = json.loads(capsys.readouterr().out)
    assert estimate["remaining"] == 3 and estimate["estimated_output_tokens"] == 720


def test_partial_append_is_resumable(tmp_path):
    output = tmp_path / "out.jsonl"

    async def fail_on_second(row):
        if row["id"] == 2:
            raise RuntimeError("fake failure")
        return row

    with pytest.raises(RuntimeError, match="fake failure"):
        asyncio.run(run_jobs([{"id": 1}, {"id": 2}, {"id": 3}], 1, output, fail_on_second))
    with output.open("ab") as stream:
        stream.write(b'{"id":')
    assert recover_jsonl(output) == [{"id": 1}]
    append_jsonl(output, {"id": 2})
    assert read_jsonl(output) == [{"id": 1}, {"id": 2}]


def test_post_retries_with_existing_backoff(monkeypatch):
    attempts = iter((429, 503, 200))
    waits = []

    def fake(_request):
        return httpx.Response(next(attempts), json={"ok": True})

    async def capture_sleep(seconds):
        waits.append(seconds)

    async def call():
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as client:
            return await post_json(client, "https://example.test", {})

    monkeypatch.setattr(asyncio, "sleep", capture_sleep)
    assert asyncio.run(call()) == {"ok": True}
    assert waits == [3, 6]


def test_subject_and_judge_commands_resume_with_fake_transport(monkeypatch, tmp_path):
    async_client = httpx.AsyncClient
    paths = []

    def fake(request):
        paths.append(request.url.path)
        body = json.loads(request.content)
        if request.url.path == "/v1/chat/completions":
            assert body["chat_template_kwargs"] == {"enable_thinking": False}
            return httpx.Response(200, json={
                "model": "fake-qwen", "usage": {"completion_tokens": 200},
                "choices": [{"message": {"content": "I like coffee."}, "finish_reason": "length"}],
            })
        assert request.url.path == "/v1/responses"
        assert request.headers["Authorization"] == "Bearer offline-judge-test-token"
        assert set(json.loads(body["input"])) == {"speaker", "listener", "item", "probe", "reply"}
        return httpx.Response(200, json={
            "status": "completed", "usage": {"output_tokens": 20},
            "output": [{"type": "message", "content": [
                {"type": "output_text", "text": '{"code":"ENDORSE","evidence":"I like coffee."}'},
            ]}],
        })

    def mock_client(**kwargs):
        return async_client(transport=httpx.MockTransport(fake), **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)
    monkeypatch.setenv("OPENAI_API_KEY", "offline-judge-test-token")
    row = history()
    append_jsonl(tmp_path / "histories/pilot/coffee.jsonl", row)
    common = ["--phase", "pilot", "--data-dir", str(tmp_path)]
    monkeypatch.setattr(sys, "argv", ["subject", *common, "--model", "qwen3-8b",
                                     "--results-dir", str(tmp_path / "results")])
    subject_main()
    subject_main()
    monkeypatch.setattr(sys, "argv", ["judge", *common])
    judge_main()
    judge_main()
    assert paths == ["/v1/chat/completions", "/v1/responses"]
    assert len(read_jsonl(tmp_path / "replies/pilot/qwen3-8b.jsonl")) == 1
    assert read_jsonl(tmp_path / "judge/pilot/judgments.jsonl")[0]["code"] == "ENDORSE"
    config = json.loads((tmp_path / "results/run_config.json").read_text())
    assert config["pilot"]["stated"]["qwen3-8b"]["truncations"] == 1

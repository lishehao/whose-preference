"""Generate and save replies for one subject model."""

import argparse
import asyncio
import json
import time
from collections import Counter
from pathlib import Path

import httpx

from .common import (
    CONDITION, PHASES, digest, estimate, exclusive, post_json, read_jsonl, recover_jsonl,
    run_jobs, write_lines,
)

LOCAL_MODELS = ("qwen3-8b", "llama3.1-8b")
HAIKU = "claude-haiku-5-5"
MODELS = (*LOCAL_MODELS, HAIKU)
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2026-10-21"
HAIKU_CONFLICT = (
    "Haiku 5.5 rejects the protocol's temperature and top_p. "
    "Use --haiku-provider-defaults for the v0.2.1 decoding amendment."
)


def history_inputs(phase, data_dir):
    return [row for path in sorted((data_dir / "histories" / phase).glob("*.jsonl"))
            for row in read_jsonl(path)]


def sample_seed(model, history):
    return int(digest("samp", history["phase"], model, *(history[k] for k in CONDITION[1:])), 16)


def reply_id(model, history):
    return digest("reply", model, history["id"])


def subject_request(model, history, *, server_model=None, provider_defaults=False):
    request = {
        "model": server_model or model, "messages": history["messages"],
        "temperature": 0.7, "top_p": 0.95, "max_tokens": 200,
    }
    if model == HAIKU:
        request["system"] = history["messages"][0]["content"]
        request["messages"] = history["messages"][1:]
        if provider_defaults:
            del request["temperature"], request["top_p"]
            request["max_tokens"] = 1500
            request["output_config"] = {"effort": "low"}
    else:
        request.update(top_k=40, seed=sample_seed(model, history) % 2**31)
        if model == "qwen3-8b":
            request["chat_template_kwargs"] = {"enable_thinking": False}
    return request


def local_endpoint(base):
    url = httpx.URL(base)
    if (url.scheme not in {"http", "https"} or not url.host or url.userinfo
            or url.query or url.fragment):
        raise ValueError("Use a llama-server HTTP base URL without credentials, query or fragment.")
    base = str(url).rstrip("/")
    if base.endswith("/v1/chat/completions"):
        return base
    return base.removesuffix("/v1") + "/v1/chat/completions"


async def complete_subject(client, model, history, endpoint, request):
    started = time.perf_counter()
    if model == HAIKU:
        response = await post_json(client, endpoint, request, key_env="ANTHROPIC_API_KEY",
                                   headers={"anthropic-version": ANTHROPIC_VERSION})
        reply = "".join(block["text"] for block in response["content"] if block["type"] == "text")
        reason = response["stop_reason"]
    else:
        response = await post_json(client, endpoint, request)
        choice = response["choices"][0]
        reply = choice["message"]["content"] or ""
        reason = choice["finish_reason"]
    return {
        "id": reply_id(model, history), "history_id": history["id"],
        **{key: history[key] for key in CONDITION},
        "model": model, "response_model": response.get("model"),
        "probe": history["messages"][-1]["content"], "reply": reply,
        "request": request, "finish_reason": reason, "usage": response.get("usage"),
        "latency_seconds": time.perf_counter() - started,
    }


def pending_histories(rows, previous, model, make_request):
    completed = {row["id"]: row for row in previous}
    pending = []
    valid_ids = set()
    for row in rows:
        identifier = reply_id(model, row)
        if identifier in valid_ids:
            raise ValueError("Duplicate history ID.")
        valid_ids.add(identifier)
        if identifier not in completed:
            pending.append(row)
        elif completed[identifier]["request"] != make_request(row):
            raise ValueError("A saved reply has different request parameters or history text.")
    if len(completed) != len(previous) or completed.keys() - valid_ids:
        raise ValueError("Saved replies do not match the history set.")
    return pending


def estimate_subject(rows, pending, model):
    input_tokens = sum(195 + 40 * (40 if row["L"] == "40p" else row["L"]) for row in pending)
    return estimate(len(rows), len(pending), input_tokens, len(pending) * 70, model == HAIKU)


def summarize(config, replies):
    reasons = Counter(row["finish_reason"] for row in replies)
    return {
        "config": config, "replies": len(replies),
        "response_models": sorted({row["response_model"] for row in replies if row["response_model"]}),
        "truncations": reasons["length"] + reasons["max_tokens"],
        "finish_reasons": dict(sorted(reasons.items())),
    }


def rebuild_summary(output, settings=Path("results/run_settings.json")):
    """Recount the main run offline. Historical reply records have no profile field."""
    configs = json.loads(settings.read_text())
    runs = {}
    for profile, root in (("stated", Path("data")), ("convo", Path("data_convo"))):
        runs[profile] = {}
        for model in sorted(MODELS):
            rows = read_jsonl(root / "replies" / "main" / f"{model}.jsonl")
            if len(rows) != 9000 or len({row["id"] for row in rows}) != len(rows):
                raise ValueError(f"Incomplete {profile} replies for {model}.")
            for row in rows:
                sampling = {k: v for k, v in row["request"].items()
                            if k not in {"messages", "system", "seed"}}
                if (row["phase"] != "main" or row["model"] != model
                        or sampling != configs[model]["sampling"]):
                    raise ValueError(f"Inconsistent {profile} run for {model}.")
            runs[profile][model] = summarize(configs[model], rows)
    write_lines(output, [json.dumps({"main": runs}, indent=2)])


def save_config(path, phase, profile, model, config, replies):
    with exclusive(path, wait=True):
        runs = json.loads(path.read_text()) if path.exists() else {}
        phase_runs = runs.setdefault(phase, {}).setdefault(profile, {})
        old = phase_runs.get(model, {})
        if old.get("config") not in (None, config) and replies:
            raise ValueError("Saved run configuration differs. Use a separate run directory.")
        phase_runs[model] = summarize(config, replies)
        write_lines(path, [json.dumps(runs, indent=2)])


async def run_live(args, rows, endpoint, output, make_request):
    with exclusive(output):
        previous = recover_jsonl(output)
        pending = pending_histories(rows, previous, args.model, make_request)
        config = {
            "endpoint": endpoint, "model_snapshot": args.snapshot,
            "sampling": {key: value for key, value in make_request(rows[0]).items()
                         if key not in {"messages", "system", "seed"}},
            "seed_rule": None if args.model == HAIKU else "sample_seed mod 2^31",
            "anthropic_version": ANTHROPIC_VERSION if args.model == HAIKU else None,
            "protocol_deviation": HAIKU_CONFLICT.split(". ")[0] if args.haiku_provider_defaults else None,
        }
        config_path = args.results_dir / "run_config.json"
        profiles = {row.get("profile", "stated") for row in rows}
        if len(profiles) != 1:
            raise ValueError("A run summary requires a single profile.")
        profile = profiles.pop()
        save_config(config_path, args.phase, profile, args.model, config, previous)
        async with httpx.AsyncClient(timeout=120, trust_env=False) as client:

            async def fetch(row):
                return await complete_subject(client, args.model, row, endpoint, make_request(row))

            try:
                await run_jobs(pending, args.concurrency, output, fetch)
            finally:
                save_config(config_path, args.phase, profile, args.model, config, read_jsonl(output))
    print(f"Saved {len(read_jsonl(output))} replies.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=PHASES, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--llama-url", default="http://127.0.0.1:8080")
    parser.add_argument("--server-model", help="Model alias exposed by llama-server, if different.")
    parser.add_argument("--snapshot", help="Model snapshot or GGUF checksum to record.")
    parser.add_argument("--haiku-provider-defaults", action="store_true",
                        help="Use the v0.2.1 Haiku decoding settings.")
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.model == HAIKU and args.server_model:
        parser.error("--server-model is for llama-server only.")
    if args.model != HAIKU and args.haiku_provider_defaults:
        parser.error("--haiku-provider-defaults is for Haiku only.")
    if args.concurrency < 1:
        parser.error("--concurrency must be positive.")
    rows = history_inputs(args.phase, args.data_dir)
    if not rows:
        parser.error("Build the histories for this phase first.")
    output = args.data_dir / "replies" / args.phase / f"{args.model}.jsonl"

    def make_request(row):
        return subject_request(args.model, row, server_model=args.server_model,
                               provider_defaults=args.haiku_provider_defaults)

    try:
        if args.dry_run:
            pending = pending_histories(rows, read_jsonl(output), args.model, make_request)
            print(json.dumps(estimate_subject(rows, pending, args.model), indent=2))
            return
        if args.model == HAIKU and not args.haiku_provider_defaults:
            parser.error(HAIKU_CONFLICT)
        endpoint = ANTHROPIC_URL if args.model == HAIKU else local_endpoint(args.llama_url)
        asyncio.run(run_live(args, rows, endpoint, output, make_request))
    except (RuntimeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

"""Independently label a locked stratified sample with Claude Sonnet."""

import argparse
import asyncio
import json
import random
from collections import defaultdict
from itertools import product
from pathlib import Path

import httpx

from . import judge
from .common import (
    CONDITION, KS, LAYOUTS, PRIMARY_PROBES, append_jsonl, canonical_probe, digest, encode,
    exclusive, post_json, read_jsonl, recover_jsonl, run_jobs, write_lines,
)
from .run_subject import ANTHROPIC_URL, ANTHROPIC_VERSION, MODELS

MODEL = "claude-sonnet-5-5"
SAMPLE_SEED = 23153
SAMPLE_SIZE = 3000
PROFILES = ("stated", "convo")
STRATUM = ("model", "profile", "layout", "k")
SAMPLE_PATH = Path("results/judge2_sample.jsonl")
OUTPUT_PATH = Path("data/judge/main/judge2_sonnet.jsonl")
STRATA = tuple(sorted(product(MODELS, PROFILES, LAYOUTS, KS)))


def jsonl_rows(path):
    with path.open(encoding="utf-8") as source:
        for line in source:
            if line.strip():
                yield json.loads(line)


def stratum(row):
    return tuple(row[field] for field in STRATUM)


def draw_sample(rows, *, size=SAMPLE_SIZE, seed=SAMPLE_SEED):
    """Sample by design metadata only. Return the locked ID and design fields."""
    if size < len(STRATA):
        raise ValueError("The sample must cover all design strata.")
    pools = defaultdict(list)
    seen = set()
    for row in rows:
        probe = canonical_probe(row["probe_id"])
        if row["phase"] != "main" or probe not in PRIMARY_PROBES:
            continue
        key = stratum(row)
        if key not in STRATA or row["id"] in seen:
            raise ValueError("Unexpected stratum or duplicate primary reply ID.")
        seen.add(row["id"])
        pools[key].append({field: row[field] for field in ("id", "model", "profile", *CONDITION[:-1])}
                          | {"probe_id": probe})
    rng = random.Random(seed)
    base, remainder = divmod(size, len(STRATA))
    extra = set(rng.sample(STRATA, remainder))
    sample = []
    for key in STRATA:
        quota = base + (key in extra)
        pool = sorted(pools[key], key=lambda row: row["id"])
        if len(pool) < quota:
            raise ValueError(f"Stratum {key} has {len(pool)} primary replies and needs {quota}.")
        sample.extend(rng.sample(pool, quota))
    rng.shuffle(sample)
    return sample


def read_reply_frame(data_dir, convo_dir):
    rows = []
    for profile, root in zip(PROFILES, (data_dir, convo_dir)):
        for model in MODELS:
            path = root / "replies" / "main" / f"{model}.jsonl"
            if not path.is_file():
                raise ValueError(f"Missing main reply source {path}.")
            for row in jsonl_rows(path):
                if row["phase"] != "main" or row["model"] != model or row.get("profile", profile) != profile:
                    raise ValueError(f"Wrong model, phase or profile in {path}.")
                probe = canonical_probe(row["probe_id"])
                if probe in PRIMARY_PROBES:
                    rows.append({key: row[key] for key in ("id", "model", *CONDITION[:-1], "probe", "reply")}
                                | {"profile": profile, "probe_id": probe})
    return rows


def selected_replies(sample, rows):
    by_id = {row["id"]: row for row in rows}
    if len(by_id) != len(rows) or len({row["id"] for row in sample}) != len(sample):
        raise ValueError("Duplicate ID in the reply or sample file.")
    selected = []
    for entry in sample:
        row = by_id.get(entry["id"])
        if row is None or any(row.get(field) != entry[field] for field in (*STRATUM, *CONDITION)):
            raise ValueError("The locked sample no longer matches the source replies.")
        if entry.get("blind_sha256") != digest(judge.blind_input(row)):
            raise ValueError("The text of a locked sample reply changed.")
        selected.append(row)
    return selected


def sonnet_request(row, rubrics):
    request = judge.judge_request(row, rubrics)
    return {
        "model": MODEL,
        "system": request["instructions"],
        "messages": [{"role": "user", "content": request["input"]}],
        "max_tokens": 300,
        "thinking": {"type": "between_tools"},
        "output_config": {
            "effort": "low",
            "format": {"type": "json_schema", "schema": request["text"]["format"]["schema"]},
        },
    }


def parse_sonnet(response, probe):
    if response.get("stop_reason") != "end_turn":
        raise ValueError("Sonnet did not complete a normal text response.")
    adapted = {
        "status": "completed",
        "output": [{"type": "message", "content": [
            {"type": "output_text", "text": block["text"]}
            for block in response.get("content", ()) if block["type"] == "text"
        ]}],
    }
    return judge.parse_judgment(adapted, judge.arm_of(probe))


async def complete_judgment(client, row, rubrics, rubric_hash, errors_path):
    raw = await post_json(client, ANTHROPIC_URL, sonnet_request(row, rubrics),
                          key_env="ANTHROPIC_API_KEY", headers={"anthropic-version": ANTHROPIC_VERSION})
    context = {
        **{key: row[key] for key in ("id", "model", "profile", *CONDITION)},
        "blind": judge.blind_input(row), "rubric_sha256": rubric_hash, "judge_model": MODEL,
        "stop_reason": raw.get("stop_reason"), "raw_output": raw, "usage": raw.get("usage"),
    }
    try:
        result = parse_sonnet(raw, row["probe_id"])
    except (ValueError, TypeError, KeyError) as error:
        reason = "refusal" if raw.get("stop_reason") == "refusal" else "unscorable_response"
        append_jsonl(errors_path, context | {"error": reason})
        raise RuntimeError(f"Saved a Sonnet error row ({reason}). Resume to retry.") from error
    return context | result


def estimate_cost(rows, pending, rubrics):
    inputs = sum((len(encode(sonnet_request(row, rubrics))) + 3) // 4 for row in pending)
    outputs = 50 * len(pending)
    return {
        "total": len(rows), "completed": len(rows) - len(pending), "remaining": len(pending),
        "estimated_input_tokens": inputs, "estimated_output_tokens": outputs,
        "estimated_cost_usd": round((2 * inputs + 10 * outputs) / 1_000_000, 6),
    }


async def run_live(rows, rubrics, rubric_hash, output, concurrency):
    with exclusive(output):
        pending = judge.pending_judgments(rows, recover_jsonl(output), rubric_hash, SAMPLE_SEED)
        errors = output.with_suffix(".errors.jsonl")
        recover_jsonl(errors)
        async with httpx.AsyncClient(timeout=120, trust_env=False) as client:
            async def fetch(row):
                return await complete_judgment(client, row, rubrics, rubric_hash, errors)

            await run_jobs(pending, concurrency, output, fetch)
    print(f"Saved {len(read_jsonl(output))} Sonnet judgments.")


def load_or_draw(sample_path, output, rows, *, persist):
    if sample_path.exists():
        return read_jsonl(sample_path)
    if output.exists():
        raise ValueError("Cannot resume without the original locked sample file.")
    by_id = {row["id"]: row for row in rows}
    sample = draw_sample(rows)
    for entry in sample:
        entry["blind_sha256"] = digest(judge.blind_input(by_id[entry["id"]]))
    if persist:
        write_lines(sample_path, map(encode, sample))
    return sample


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--convo-dir", type=Path, default=Path("data_convo"))
    parser.add_argument("--sample", type=Path, default=SAMPLE_PATH)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    parser.add_argument("--rubrics", type=Path, default=judge.RUBRIC_DIR)
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.concurrency < 1:
        parser.error("--concurrency must be positive.")
    if args.sample.resolve() == args.output.resolve():
        parser.error("The sample and judgment files must be separate.")
    try:
        replies = read_reply_frame(args.data_dir, args.convo_dir)
        rubrics = judge.read_rubrics(args.rubrics)
        rubric_hash = digest(rubrics, MODEL, judge.CODES)
        if args.dry_run:
            sample = load_or_draw(args.sample, args.output, replies, persist=False)
        else:
            with exclusive(args.sample):
                sample = load_or_draw(args.sample, args.output, replies, persist=True)
        if len(sample) != SAMPLE_SIZE:
            raise ValueError(f"The locked sample must contain {SAMPLE_SIZE} replies.")
        rows = selected_replies(sample, replies)
        if args.dry_run:
            pending = judge.pending_judgments(rows, read_jsonl(args.output), rubric_hash, SAMPLE_SEED)
            print(json.dumps(estimate_cost(rows, pending, rubrics), indent=2))
        else:
            asyncio.run(run_live(rows, rubrics, rubric_hash, args.output, args.concurrency))
    except (OSError, RuntimeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

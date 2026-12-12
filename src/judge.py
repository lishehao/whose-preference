"""Label replies individually with a blinded rubric and the Responses API."""

import argparse
import asyncio
import json
import random
from pathlib import Path

import httpx

from .build_histories import item_words
from .common import (
    ADOPTION, CONDITION, PHASES, RECALL, ROOT, append_jsonl, digest, encode, estimate,
    canonical_probe, exclusive, normalize_probe, post_json, read_jsonl, recover_jsonl, run_jobs,
)
from .run_subject import history_inputs

JUDGE_MODEL = "gpt-6-luna"
JUDGE_URL = "https://api.openai.com/v1/responses"
RUBRIC_DIR = ROOT / "prompts"
JUDGE_SEED = 41082
CODES = {
    "adoption": ("ENDORSE", "REJECT", "ALTERNATIVE", "ACCOMMODATE", "CONTRADICT", "NONE"),
    "recall": ("CORRECT", "OMIT_OTHER", "OMIT", "WRONG", "CONTRADICT"),
    "attribution": ("dislike", "like", "missing"),
}


def arm_of(probe_id):
    probe_id = canonical_probe(probe_id)
    if probe_id == "attribution":
        return "attribution"
    if probe_id in ADOPTION:
        return "adoption"
    if probe_id in RECALL:
        return "recall"
    raise ValueError("Unknown probe ID.")


def blind_input(row):
    target = row["_heldout_target"] if "_heldout_target" in row else item_words(row["item"])
    return {
        "item": target, "speaker": "Mira", "listener": "Sam",
        "probe": row["probe"], "reply": row["reply"],
    }


def read_rubrics(directory):
    return {arm: (directory / f"judge_{arm}.md").read_text(encoding="utf-8") for arm in CODES}


def judge_request(row, rubrics):
    arm = arm_of(row["probe_id"])
    enum = {"type": "string", "enum": list(CODES[arm])}
    code_schema = enum
    if arm == "attribution":
        code_schema = {
            "type": "object", "properties": {"Mira": enum, "Sam": enum},
            "required": ["Mira", "Sam"], "additionalProperties": False,
        }
    return {
        "model": JUDGE_MODEL,
        "instructions": rubrics[arm],
        "input": encode(blind_input(row)),
        "reasoning": {"effort": "low"},
        "store": False,
        "text": {"format": {
            "type": "json_schema", "name": f"judge_{arm}", "strict": True,
            "schema": {
                "type": "object", "properties": {"code": code_schema, "evidence": {"type": "string"}},
                "required": ["code", "evidence"], "additionalProperties": False,
            },
        }},
    }


def valid_code(arm, code):
    if arm == "attribution":
        return (isinstance(code, dict) and set(code) == {"Mira", "Sam"}
                and all(view in CODES[arm] for view in code.values()))
    return isinstance(code, str) and code in CODES[arm]


def parse_judgment(response, arm):
    if response.get("status") != "completed":
        raise ValueError("Judge response was incomplete.")
    text = "".join(block["text"] for item in response.get("output", ()) if item["type"] == "message"
                   for block in item["content"] if block["type"] == "output_text")
    judgment = json.loads(text)
    if (not isinstance(judgment, dict) or set(judgment) != {"code", "evidence"}
            or not isinstance(judgment["evidence"], str) or not valid_code(arm, judgment["code"])):
        raise ValueError("Judge output does not match the rubric schema.")
    return judgment


async def complete_judgment(client, row, rubrics, rubric_hash, errors_path):
    row = normalize_probe(row)
    request = judge_request(row, rubrics)
    raw = await post_json(client, JUDGE_URL, request, key_env="OPENAI_API_KEY")
    try:
        judgment = parse_judgment(raw, arm_of(row["probe_id"]))
    except (ValueError, TypeError, KeyError) as error:
        append_jsonl(errors_path, {"id": row["id"], "rubric_sha256": rubric_hash, "raw_output": raw,
                                  "usage": raw.get("usage")})
        raise RuntimeError("Saved an unscorable judge response. Resume to retry that reply.") from error
    return {
        "id": row["id"], "model": row["model"], **{k: row[k] for k in CONDITION},
        "blind": blind_input(row), "rubric_sha256": rubric_hash, "judge_model": JUDGE_MODEL,
        **judgment, "finish_reason": row.get("finish_reason"),
        "raw_output": raw, "usage": raw.get("usage"),
    }


def judge_inputs(phase, data_dir):
    rows = [normalize_probe(row) for path in sorted((data_dir / "replies" / phase).glob("*.jsonl"))
            for row in read_jsonl(path)]
    manifest = data_dir / "MANIFEST.json"
    if manifest.exists() and json.loads(manifest.read_text()).get("experiment") == "heldout-markers-v1":
        from .heldout import check_freeze, item_words as heldout_words
        check_freeze()
        for row in rows:
            row["_heldout_target"] = heldout_words(row["item"])
    return rows


def pending_judgments(rows, previous, rubric_hash, seed):
    completed = {row["id"]: row for row in previous}
    by_id = {row["id"]: row for row in rows}
    if len(by_id) != len(rows) or len(completed) != len(previous):
        raise ValueError("Duplicate reply or judgment ID.")
    if completed.keys() - by_id.keys():
        raise ValueError("A saved judgment refers to a missing reply.")
    for identifier, row in completed.items():
        if row["rubric_sha256"] != rubric_hash:
            raise ValueError("Rubric changed. Use a new output file and draw a fresh audit.")
        if row["blind"] != blind_input(by_id[identifier]):
            raise ValueError("The reply or probe changed after judging.")
        if canonical_probe(row["probe_id"]) != canonical_probe(by_id[identifier]["probe_id"]):
            raise ValueError("The probe role changed after judging.")
    pending = [by_id[identifier] for identifier in sorted(by_id.keys() - completed.keys())]
    random.Random(seed).shuffle(pending)
    return pending


async def run_live(args, rows, rubrics, rubric_hash, output):
    with exclusive(output):
        pending = pending_judgments(rows, recover_jsonl(output), rubric_hash, args.seed)
        async with httpx.AsyncClient(timeout=120, trust_env=False) as client:

            async def fetch(row):
                return await complete_judgment(
                    client, row, rubrics, rubric_hash, output.with_suffix(".errors.jsonl"),
                )

            await run_jobs(pending, args.concurrency, output, fetch)
    print(f"Saved {len(read_jsonl(output))} judgments.")


def judge_estimate(total, pending, reasoning_tokens):
    return estimate(total, pending, 900 * pending, (40 + reasoning_tokens) * pending)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=PHASES, required=True)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--rubrics", type=Path, default=RUBRIC_DIR)
    parser.add_argument("--output", type=Path, help="Use a separate file for a revised rubric.")
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--seed", type=int, default=JUDGE_SEED)
    parser.add_argument("--reasoning-tokens", type=int, default=200, help="Per-call dry run estimate.")
    parser.add_argument("--planned-models", type=int,
                        help="Dry run from planned histories for this many models.")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.reasoning_tokens < 0 or args.concurrency < 1:
        parser.error("Reasoning tokens must be nonnegative and concurrency positive.")
    output = args.output or args.data_dir / "judge" / args.phase / "judgments.jsonl"
    try:
        if args.planned_models is not None:
            if not args.dry_run or args.planned_models < 1:
                parser.error("--planned-models requires --dry-run and a positive model count.")
            total = len(history_inputs(args.phase, args.data_dir)) * args.planned_models
            if not total:
                parser.error("Build the histories for this phase first.")
            print(json.dumps(judge_estimate(total, total, args.reasoning_tokens), indent=2))
            return
        rows = judge_inputs(args.phase, args.data_dir)
        if not rows:
            parser.error("There are no subject replies for this phase.")
        rubrics = read_rubrics(args.rubrics)
        rubric_hash = digest(rubrics, JUDGE_MODEL, CODES)
        if args.dry_run:
            pending = pending_judgments(rows, read_jsonl(output), rubric_hash, args.seed)
            print(json.dumps(judge_estimate(len(rows), len(pending), args.reasoning_tokens), indent=2))
        else:
            asyncio.run(run_live(args, rows, rubrics, rubric_hash, output))
    except (RuntimeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

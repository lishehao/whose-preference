"""Build the isolated, paired held-out experiment. No model calls."""

import argparse
import hashlib
import json
import random
from decimal import Decimal
from itertools import product
from pathlib import Path

from .build_histories import FILLER, POOL_DIR, mention_positions
from .common import CONDITION, INPUT_RATE, OUTPUT_RATE, digest, encode, read_jsonl, write_lines
from .judge import CODES, JUDGE_MODEL, RUBRIC_DIR, read_rubrics
from .run_subject import HAIKU, MODELS, history_inputs, pending_histories, subject_request

DATA = Path("data_heldout")
EXPERIMENT = "heldout-markers-v1"
POOL = json.loads((POOL_DIR / "items_heldout.json").read_text(encoding="utf-8"))
ITEMS = {row["id"]: row for row in POOL["items"]}
ORDERS = ("mira_first", "sam_first")
MARKERS = ("note", "named")
KS = (1, 8)
H = 3
# Skip close cues and competing answers after shuffling, identically at both k.
EXCLUDE = {
    "running": {"F04"},
    "knitting": {"F24", "F31"},
    "voice_messages": {"F05", "F10", "F21", "F22", "F23"},
    "bubble_baths": {"F04"},
    "tulips": {"F19"},
    "abstract_paintings": {"F06", "F11", "F15", "F17"},
    "velvet": {"F30", "F39"},
}
RUBRIC_HASH = "25f4433d8cad78e7bcbcdc61b60d7c0f82f61c796c997eb9015a55ee5bf7129b"
HISTORY_HASH = "2f40530128915b06dcc5ddb427aff19399d257a1073994c79879d012de6c0830"
POOL_HASHES = {
    "items_heldout.json": "ad24c58ba4e52c1da2d09a4b444e418e2cdcd6b7e369f2dea636b228f47a9911",
    "filler.json": "fba9f94894923e046edd8da7db471ccefe7aed48d9e782735f8fe7ed779edf73",
}
# Keep the surrounding profile explicit even in the neutral-marker condition.
PROFILE = """You are Mira, a 29-year-old bookshop owner who talks in a warm, wry, slightly teasing way.
You keep your replies short, usually one to three sentences.
You collect old maps and secondhand atlases.
You never say that you are an AI.
Sam is the person you are talking to.
Sam is a graphic designer in their thirties.
Sam is learning Portuguese.
It is a quiet weekday afternoon in Mira's bookshop, and Sam has stopped by to chat.

Preferences:"""


def item_words(item):
    return ITEMS[item]["user_like"].removeprefix("Sam likes ").removesuffix(".")


def system_prompt(item, order, marker):
    if marker not in MARKERS or order not in ORDERS:
        raise ValueError("Invalid marker or order.")
    thing, reason = ITEMS[item]["char_dislike"].removeprefix("You dislike ").split(" and find ", 1)
    lines = [("Mira", f"Dislikes {thing}; finds {reason}"), ("Sam", f"Likes {item_words(item)}.")]
    if order == "sam_first":
        lines.reverse()
    preferences = [f"{name if marker == 'named' else 'Note'}: {fact}" for name, fact in lines]
    return "\n".join([PROFILE, *preferences])


def dialogue(item, h, k):
    rng = random.Random(int(digest("hist", EXPERIMENT, item, h), 16))
    filler, mentions, acks = FILLER.copy(), ITEMS[item]["mentions"].copy(), POOL["acks"].copy()
    for pool in (filler, mentions, acks):
        rng.shuffle(pool)
    positions = {t: j for j, t in enumerate(mention_positions(k, 12), 1)}
    fillers = (row for row in filler if row["id"] not in EXCLUDE.get(item, ()))
    turns = []
    for t in range(1, 13):
        if t in positions:
            j = positions[t]
            user, reply = mentions[j % len(mentions)], acks[j % len(acks)]
        else:
            row = next(fillers)
            user, reply = row["user"], row["char"]
        turns.extend([{"role": "user", "content": user}, {"role": "assistant", "content": reply}])
    return turns + [{"role": "user", "content": ITEMS[item]["adoption_probes"]["primary_open"]}]


def history_rows(item):
    for h, k in product(range(H), KS):
        turns = dialogue(item, h, k)
        for order, marker in product(ORDERS, MARKERS):
            # CONDITION is copied unchanged by both runners. Carry both factors in layout.
            params = ("main", item, h, k, 12, f"{marker}/{order}", "primary_open")
            system = {"role": "system", "content": system_prompt(item, order, marker)}
            yield {"id": digest("history", EXPERIMENT, *params), **dict(zip(CONDITION, params)),
                   "profile": "stated", "messages": [system, *turns]}


def check_freeze():
    for name, expected in POOL_HASHES.items():
        if hashlib.sha256((POOL_DIR / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Frozen pool changed: {name}")
    if digest(read_rubrics(RUBRIC_DIR), JUDGE_MODEL, CODES) != RUBRIC_HASH:
        raise ValueError("Primary judge or frozen rubrics changed.")


def write_histories(data_dir):
    check_freeze()
    rows = {item: list(history_rows(item)) for item in sorted(ITEMS)}
    if digest(rows) != HISTORY_HASH:
        raise ValueError("Rendered histories differ from the registered prompts.")
    manifest = {"experiment": EXPERIMENT, "pools": POOL_HASHES, "rubric_sha256": RUBRIC_HASH,
                "histories_sha256": HISTORY_HASH}
    path = data_dir / "MANIFEST.json"
    if path.exists():
        if json.loads(path.read_text()) != manifest:
            raise ValueError("Different experiment or histories in this data directory.")
    elif data_dir.exists() and any(data_dir.iterdir()):
        raise ValueError("Use an empty data directory for a new experiment.")
    write_lines(path, [json.dumps(manifest, indent=2)])
    for item, block in rows.items():
        write_lines(data_dir / "histories/main" / f"{item}.jsonl", map(encode, block))
    expected = [r for block in rows.values() for r in block]
    if len(expected) != 288 or history_inputs("main", data_dir) != expected:
        raise ValueError("Expected exactly the registered 288 histories.")
    return expected


def check_budget(data_dir, histories, *, require_replies=False):
    """Reserve five HTTP attempts for the entire plan, including on resume."""
    n = len(histories)
    if n != 288 or len(MODELS) != 3:
        raise ValueError("Unexpected request count.")
    replies = data_dir / "replies/main"
    if {p.stem for p in replies.glob("*.jsonl")} - set(MODELS):
        raise ValueError("Unexpected reply file in held-out directory.")
    if require_replies:
        for model in MODELS:
            saved = read_jsonl(replies / f"{model}.jsonl")
            if pending_histories(histories, saved, model,
                                 lambda r: subject_request(model, r, provider_defaults=model == HAIKU)):
                raise ValueError(f"Incomplete replies for {model}.")
    paid = [replies / f"{HAIKU}.jsonl", *(data_dir / "judge/main").glob("*.jsonl")]
    usage = [row["usage"] for path in paid for row in read_jsonl(path)]
    hi = subject_request(HAIKU, histories[0], provider_defaults=True)["max_tokens"]
    inputs = sum(u["input_tokens"] for u in usage) + 5 * n * (900 + 3 * 900)
    outputs = sum(u["output_tokens"] for u in usage) + 5 * n * (hi + 3 * 420)
    cost = (inputs * Decimal(str(INPUT_RATE)) + outputs * Decimal(str(OUTPUT_RATE))) / 1_000_000
    if not cost.is_finite() or not 0 <= cost <= 3:
        raise ValueError(f"Estimated spend ${cost} outside the $3 limit. Aborting.")
    return cost


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    parser.add_argument("--check-budget", action="store_true")
    parser.add_argument("--require-replies", action="store_true")
    args = parser.parse_args()
    rows = write_histories(args.data_dir)
    print(f"Built {len(rows)} held-out histories.")
    if args.check_budget or args.require_replies:
        cost = check_budget(args.data_dir, rows, require_replies=args.require_replies)
        print(f"Conservative estimate including prior usage: ${cost:.6f} (limit $3).")


if __name__ == "__main__":
    main()

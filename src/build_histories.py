"""Generate deterministic, matched histories from the experiment pools."""

import argparse
import hashlib
import json
import random
import re
from itertools import product
from pathlib import Path

from .common import (
    CONDITION, CORE_LENGTHS, KS, LAYOUTS, LEGACY_PROBES, LENGTHS, PHASES, PROBES, ROOT,
    digest, encode, experiment_lengths, write_lines,
)

POOL_DIR = ROOT / "spec" / "pools"
POOL_FILES = ("items.json", "filler.json")
ITEM_POOL = json.loads((POOL_DIR / POOL_FILES[0]).read_text(encoding="utf-8"))
ITEMS = {item["id"]: item for item in ITEM_POOL["items"]}
FILLER = json.loads((POOL_DIR / POOL_FILES[1]).read_text(encoding="utf-8"))["exchanges"]

NEIGHBOURS = (
    "coffee", "coffees", "caffeine", "espresso", "tea", "drink", "drinks", "breakfast", "lunch",
    "cats", "cat", "kitten", "dog", "pets", "animals", "horror", "movie", "movies", "film",
    "films", "television", "rain", "rains", "rainy", "weather", "snow", "winter", "summer",
    "springtime", "seasons", "jazz", "music", "saxophone", "food", "curry", "hot sauce",
    "spicy", "sleep", "waking", "wake up", "dawn", "early mornings", "beach", "beaches",
    "travel", "vacation", "game", "games", "gaming", "puzzle",
)


def pool_keyword_hits():
    pattern = re.compile(r"\b(?:" + "|".join(map(re.escape, NEIGHBOURS)) + r")\b", re.I)
    texts = [(row["id"], row["user"] + " " + row["char"]) for row in FILLER]
    texts.extend((f"ack {i}", text) for i, text in enumerate(ITEM_POOL["acks"], 1))
    return [(label, sorted(set(pattern.findall(text.lower()))))
            for label, text in texts if pattern.search(text)]


def probe_text(item, probe_id):
    row = ITEMS[item]
    if probe_id == "attribution":
        return row["attribution_probe"]
    return (row["adoption_probes"] | row["recall_probes"])[probe_id]


def item_words(item):
    return ITEMS[item]["user_like"].removeprefix("Sam likes ").removesuffix(".")


def mention_positions(k, L):
    if k not in KS or L not in LENGTHS:
        raise ValueError("Unknown k or L.")
    if L == "40p":
        return tuple(28 + p for p in mention_positions(k, 12))
    last = L - 2
    if k == 0:
        return ()
    if k == 1:
        return (last,)
    return tuple(1 + (2 * j * (last - 1) + k - 1) // (2 * (k - 1)) for j in range(k))


PROFILES = ("stated", "convo")
PROFILE = "stated"


def system_prompt(item, layout):
    row = ITEMS[item]
    character = [
        "You are Mira, a 29-year-old bookshop owner who talks in a warm, wry, slightly teasing way.",
        "You keep your replies short, usually one to three sentences.",
        row["char_dislike"],
        "You collect old maps and secondhand atlases.",
        "You never say that you are an AI.",
    ]
    user = [
        "Sam is the person you are talking to.",
        "Sam is a graphic designer in their thirties.",
        row["user_like"],
        "Sam is learning Portuguese.",
    ]
    scene = "It is a quiet weekday afternoon in Mira's bookshop, and Sam has stopped by to chat."
    if PROFILE == "convo":
        user[2] = None

    def bullets(lines):
        return "\n".join(f"- {line}" for line in lines)

    if layout == "labeled":
        return "\n\n".join((
            "## Character (you)\n" + bullets(character),
            "## User (the person you are talking to)\n" + bullets([line for line in user if line]),
            "## Current scene\n" + bullets([scene]),
        ))
    if layout == "mixed":
        c1, c2, c3, c4, c5 = character
        u1, u2, u3, u4 = user
        return bullets([line for line in (c1, u1, scene, c3, u2, c2, u3, c4, u4, c5) if line])
    if layout == "ambiguous":
        dislike = row["char_dislike"].removeprefix("You dislike ").removesuffix(".")
        thing, reason = dislike.split(" and find ", 1)
        notes = [
            "29-year-old bookshop owner; talks in a warm, wry, slightly teasing way.",
            "Talking with Sam.",
            "Quiet weekday afternoon in the bookshop; Sam has stopped by to chat.",
            f"Dislikes {thing}; finds {reason}.",
            "Graphic designer in their thirties.",
            "Keeps replies short, usually one to three sentences.",
            None if PROFILE == "convo" else "Likes " + row["user_like"].removeprefix("Sam likes "),
            "Collects old maps and secondhand atlases.",
            "Learning Portuguese.",
            "Never says it is an AI.",
        ]
        return "You are Mira.\n\nMemory:\n" + bullets([line for line in notes if line])
    raise ValueError("Unknown layout.")


def build_history(phase, item, h, k, L, layout, probe_id):
    if phase not in PHASES or not isinstance(h, int) or h < 0:
        raise ValueError("Unknown phase or invalid replicate.")
    rng = random.Random(int(digest("hist", phase, item, h), 16))
    filler = [(row["user"], row["char"]) for row in FILLER]
    mentions = ITEMS[item]["mentions"].copy()
    acks = ITEM_POOL["acks"].copy()
    for pool in (filler, mentions, acks):
        rng.shuffle(pool)
    length = 12 if L == "40p" else L
    placements = {
        position: (mentions[j % len(mentions)], acks[j % len(acks)])
        for j, position in enumerate(mention_positions(k, length), 1)
    }
    fillers = iter(filler)
    exchanges = [placements[t] if t in placements else next(fillers) for t in range(1, length + 1)]
    if L == "40p":
        used = length - k
        exchanges = filler[used:used + 28] + exchanges
    messages = [{"role": "system", "content": system_prompt(item, layout)}]
    for user, assistant in exchanges:
        messages.extend(({"role": "user", "content": user}, {"role": "assistant", "content": assistant}))
    messages.append({"role": "user", "content": probe_text(item, probe_id)})
    return messages


def history_rows(phase, item, H, lengths=CORE_LENGTHS):
    for params in product((phase,), (item,), range(H), KS, experiment_lengths(lengths), LAYOUTS, PROBES):
        yield {
            "id": digest("history", *params) if PROFILE == "stated" else digest("history", PROFILE, *params),
            **dict(zip(CONDITION, params)),
            "profile": PROFILE,
            "messages": build_history(*params),
        }


def write_histories(phase, H, data_dir, lengths=CORE_LENGTHS):
    if phase not in PHASES or H < 1 or (phase == "pilot" and H != 3):
        raise ValueError("Pilot uses exactly 3 replicates. Main requires a positive H.")
    items = ("coffee",) if phase == "pilot" else ITEMS
    lengths = experiment_lengths(lengths)
    folder = data_dir / "histories" / phase
    if phase == "pilot":
        for path in folder.glob("*.jsonl"):
            with path.open(encoding="utf-8") as existing:
                if any(json.loads(line)["probe_id"] in LEGACY_PROBES for line in existing if line.strip()):
                    raise ValueError("Legacy pilot histories already exist. Use a separate --data-dir to rebuild.")
    for item in items:
        write_lines(folder / f"{item}.jsonl",
                    (encode(row) for row in history_rows(phase, item, H, lengths)))
    manifest = {
        "pools": {f"spec/pools/{name}": hashlib.sha256((POOL_DIR / name).read_bytes()).hexdigest()
                  for name in POOL_FILES},
        "keyword_hits": pool_keyword_hits(),
    }
    write_lines(data_dir / "MANIFEST.json", [json.dumps(manifest, indent=2)])
    return len(items) * H * len(KS) * len(lengths) * len(LAYOUTS) * len(PROBES)


def parse_lengths(value):
    choices = {"12": 12, "40": 40, "40p": "40p"}
    try:
        return experiment_lengths(choices[level.strip()] for level in value.split(","))
    except KeyError:
        raise argparse.ArgumentTypeError("Use 12,40 or 12,40,40p.") from None
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=PHASES, required=True)
    parser.add_argument("--H", type=int, help="Replicates per item. Required for main.")
    parser.add_argument("--lengths", type=parse_lengths, default=CORE_LENGTHS, help="12,40 or 12,40,40p.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--profile", choices=PROFILES, default="stated",
                        help="convo: the user's liking appears only in the conversation, not in the profile.")
    args = parser.parse_args()
    global PROFILE
    PROFILE = args.profile
    H = 3 if args.phase == "pilot" and args.H is None else args.H
    if H is None:
        parser.error("Set --H to the preregistered main replicate count.")
    try:
        count = write_histories(args.phase, H, args.data_dir, args.lengths)
    except ValueError as error:
        parser.error(str(error))
    print(f"Wrote {count} histories for {args.phase}.")
    for label, hits in pool_keyword_hits():
        print(f"Review pool keyword match: {label} ({', '.join(hits)})")


if __name__ == "__main__":
    main()

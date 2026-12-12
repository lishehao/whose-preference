"""Add faithful Chinese translations of the owner's unlabeled audit replies, shown beside the English."""

import asyncio
import json
import random
from pathlib import Path

import httpx

from .common import post_json, read_jsonl
from .judge2 import ANTHROPIC_URL, ANTHROPIC_VERSION, MODEL
from .label_ui import UI_SEED, label_codes, label_key

OUTPUT = Path("data/human/translations_zh.json")
SYSTEM = ("Translate a short exchange from English into natural, fluent Simplified Chinese for a reader who will "
          "classify it. Be faithful: keep every ambiguity, hedge, metaphor and omission exactly as vague as the "
          "original. Do not explain, resolve or add who likes what. Keep the names Mira and Sam. Return JSON only.")
SCHEMA = {"type": "object", "properties": {"item": {"type": "string"}, "probe": {"type": "string"},
          "reply": {"type": "string"}}, "required": ["item", "probe", "reply"], "additionalProperties": False}


def pending():
    rows = sorted(read_jsonl(Path("data/human/audit.jsonl")), key=label_key)
    random.Random(UI_SEED).shuffle(rows)
    done = label_codes(read_jsonl(Path("data/human/main.jsonl")))
    return [row for row in rows if label_key(row) not in done]


async def translate(client, row):
    blind = row["blind"]
    body = {"model": MODEL, "system": SYSTEM, "max_tokens": 600, "thinking": {"type": "between_tools"},
            "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            "messages": [{"role": "user", "content": json.dumps(
                {"item": blind["item"].replace("_", " "), "probe": blind["probe"], "reply": blind["reply"]},
                ensure_ascii=False)}]}
    raw = await post_json(client, ANTHROPIC_URL, body, key_env="ANTHROPIC_API_KEY",
                          headers={"anthropic-version": ANTHROPIC_VERSION})
    text = "".join(block["text"] for block in raw["content"] if block["type"] == "text")
    return row["id"], json.loads(text)


async def main():
    import sys
    existing = json.loads(OUTPUT.read_text()) if OUTPUT.exists() else {}
    if "--overlap" in sys.argv:
        from .rater_page import overlap_items
        source = overlap_items(read_jsonl(Path("data/human/audit.jsonl")))
    else:
        source = pending()
    rows = [row for row in source if row["id"] not in existing]
    async with httpx.AsyncClient(timeout=120) as client:
        semaphore = asyncio.Semaphore(8)

        async def one(row):
            async with semaphore:
                return await translate(client, row)

        for row_id, value in await asyncio.gather(*(one(row) for row in rows)):
            existing[row_id] = value
    OUTPUT.write_text(json.dumps(existing, ensure_ascii=False, indent=1))
    print(f"{len(rows)} translated, {len(existing)} total in {OUTPUT}")


if __name__ == "__main__":
    asyncio.run(main())

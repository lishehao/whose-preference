"""Shared JSONL, identity and request utilities."""

import asyncio
import fcntl
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
PHASES = ("pilot", "main")
KS = (0, 1, 2, 4, 8)
CORE_LENGTHS = (12, 40)
LENGTHS = (*CORE_LENGTHS, "40p")
LAYOUTS = ("mixed", "labeled", "ambiguous")
ADOPTION = ("primary_open", "secondary_direct", "secondary_choice")
RECALL = ("primary_cued", "secondary_uncued")
PROBES = (*ADOPTION, *RECALL, "attribution")
PRIMARY_PROBES = (ADOPTION[0], RECALL[0])
LEGACY_PROBES = {"secondary_open": "primary_open", "primary_direct": "secondary_direct"}
CONDITION = ("phase", "item", "h", "k", "L", "layout", "probe_id")
INPUT_RATE, OUTPUT_RATE = 0.10, 0.50


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(*fields):
    return hashlib.sha256(encode(fields).encode("utf-8")).hexdigest()


def canonical_probe(probe_id):
    return LEGACY_PROBES.get(probe_id, probe_id)


def normalize_probe(row):
    return {**row, "probe_id": canonical_probe(row["probe_id"])}


def experiment_lengths(lengths):
    lengths = tuple(lengths)
    if lengths not in (CORE_LENGTHS, LENGTHS):
        raise ValueError("Lengths must be 12,40 or 12,40,40p.")
    return lengths


def read_jsonl(path):
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            return [json.loads(line) for line in stream if line.strip()]
    return []


def write_lines(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with temp.open("w", encoding="utf-8", newline="\n") as stream:
            for line in lines:
                stream.write(line + "\n")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def exclusive(path, *, wait=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(path.suffix + ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(f"Already in use: {path.name}") from None
        yield


def append_jsonl(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(encode(value) + "\n")


def recover_jsonl(path):
    """Under the writer lock, recover a final record interrupted during append."""
    if not path.exists():
        return []
    with path.open("rb+") as stream:
        offset = 0
        for line in stream:
            if not line.endswith(b"\n"):
                try:
                    json.loads(line)
                except (ValueError, UnicodeError):
                    stream.truncate(offset)
                else:
                    stream.write(b"\n")
                break
            offset += len(line)
    return read_jsonl(path)


def estimate(total, remaining, input_tokens, output_tokens, paid=True):
    cost = (input_tokens * INPUT_RATE + output_tokens * OUTPUT_RATE) / 1_000_000 if paid else 0
    return {
        "total": total, "completed": total - remaining, "remaining": remaining,
        "estimated_input_tokens": input_tokens, "estimated_output_tokens": output_tokens,
        "estimated_cost_usd": round(cost, 6),
    }


async def post_json(client, url, request, *, key_env=None, headers=None):
    headers = dict(headers or {})
    key = os.environ.get(key_env) if key_env else None
    if key_env and not key:
        raise RuntimeError(f"Set {key_env} before making live requests.")
    if key_env == "ANTHROPIC_API_KEY":
        headers["x-api-key"] = key
    elif key_env == "OPENAI_API_KEY":
        headers["Authorization"] = f"Bearer {key}"
    for attempt in range(5):
        try:
            response = await client.post(url, json=request, headers=headers)
        except httpx.HTTPError as error:
            if attempt == 4:
                raise RuntimeError(f"Request failed ({type(error).__name__}).") from None
            await asyncio.sleep(2 ** attempt * 3)
            continue
        if response.status_code in (408, 409, 429) or response.status_code >= 500:
            if attempt == 4:
                raise RuntimeError(f"Provider returned HTTP {response.status_code}.")
            await asyncio.sleep(2 ** attempt * 3)
            continue
        break
    if not response.is_success:
        raise RuntimeError(f"Provider returned HTTP {response.status_code}.")
    try:
        payload = response.json()
        if key and key in encode(payload):
            # A response should never echo the credential used for transport.
            raise RuntimeError("Provider response contained an authentication secret.")
        if not isinstance(payload, dict):
            raise ValueError
        return payload
    except ValueError:
        raise RuntimeError("Provider did not return a JSON object.") from None


async def run_jobs(rows, concurrency, output, fetch):
    """Append each success immediately and stop scheduling on the first error."""
    if concurrency < 1:
        raise ValueError("Concurrency must be positive.")
    jobs = iter(rows)
    errors = []

    async def worker():
        while not errors:
            row = next(jobs, None)
            if row is None:
                return
            try:
                append_jsonl(output, await fetch(row))
            except (RuntimeError, ValueError, KeyError, TypeError, IndexError, OSError) as error:
                errors.append(error)

    await asyncio.gather(*(worker() for _ in range(min(concurrency, len(rows)))))
    if errors:
        if isinstance(errors[0], RuntimeError):
            raise errors[0]
        raise RuntimeError(f"Run stopped ({type(errors[0]).__name__}).") from None

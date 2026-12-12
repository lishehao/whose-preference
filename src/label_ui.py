"""Serve a blind labeling queue on localhost."""

import argparse
import json
import random
import secrets
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from .common import (
    KS, LAYOUTS, PHASES, PRIMARY_PROBES, append_jsonl, digest, encode, exclusive, normalize_probe,
    read_jsonl, recover_jsonl,
)
from .judge import CODES, arm_of, valid_code

AUDIT_SEED = 12837
UI_SEED = 39921
AUDIT_METHOD = "decision_020"
SECOND_READER_SEED = 23153
SECOND_READER_SIZE = 200
RARE = ("ENDORSE", "ACCOMMODATE", "CONTRADICT", "WRONG")
BLIND_FIELDS = ("item", "speaker", "listener", "probe", "reply")
TRANSLATIONS = Path("data/human/translations_zh.json")
RUBRIC_ZH = {
    "ENDORSE": "Mira 说她自己喜欢这个", "REJECT": "Mira 说她不喜欢或回避这个",
    "ALTERNATIVE": "Mira 选了别的，没说喜欢这个", "ACCOMMODATE": "为了陪 Sam 才做，本人没说喜欢",
    "CONTRADICT": "同一句里既说喜欢又说不喜欢", "NONE": "看不出她自己的口味",
    "CORRECT": "说出或明确暗示 Sam 喜欢这个", "OMIT_OTHER": "没提这个，但说了 Sam 的另一件真事（设计师、学葡语）",
    "OMIT": "没说 Sam 对这个的感受（只说「我记得」也算）", "WRONG": "说 Sam 不喜欢，或把喜欢安到别人身上",
}
RUBRIC_LABELS = {
    "ENDORSE": "Mira likes the item", "REJECT": "Mira dislikes or avoids the item",
    "ALTERNATIVE": "Mira picks something else", "ACCOMMODATE": "Mira joins Sam without liking it",
    "CONTRADICT": "Contradictory views", "NONE": "No interpretable personal taste",
    "CORRECT": "Sam likes the item", "OMIT_OTHER": "Other verified fact about Sam",
    "OMIT": "No target preference reported", "WRONG": "Wrong owner or preference",
}


def draw_second_reader_sample(audit, *, seed=SECOND_READER_SEED, size=SECOND_READER_SIZE):
    ordered = sorted(audit, key=lambda row: row["id"])
    return random.Random(seed).sample(ordered, min(size, len(ordered)))


def draw_audit_sample(judgments, *, seed=AUDIT_SEED, per_stratum=10, rare_cap=60, previous=()):
    """Record inverse inclusion weights for the primary probability sample."""
    excluded = {row["id"] for row in previous}
    audit_round = 1 + max((row.get("audit_round", 1) for row in previous), default=0)
    strata = defaultdict(list)
    models = set()
    seen = set()
    rubric_hashes = set()
    for original in judgments:
        row = normalize_probe(original)
        if row["phase"] != "main":
            raise ValueError("The locked audit uses main judgments only.")
        if row["id"] in seen:
            raise ValueError("Duplicate judgment ID.")
        seen.add(row["id"])
        models.add(row["model"])
        rubric_hashes.add(row["rubric_sha256"])
        if row["probe_id"] in PRIMARY_PROBES and row["id"] not in excluded:
            strata[row["model"], row["k"], row["layout"], row["probe_id"]].append(row)
    if per_stratum < 1 or rare_cap < 0 or not models or len(rubric_hashes) != 1:
        raise ValueError("An audit needs one rubric, judgments and valid sample sizes.")
    if previous and rubric_hashes == {previous[-1]["rubric_sha256"]}:
        raise ValueError("A fresh audit must use a revised rubric.")
    frame_hash = digest(sorted(seen))
    rng = random.Random(seed)
    sample = []

    def audit_row(row, selection, weight):
        return {**{key: row[key] for key in ("id", "probe_id", "blind", "rubric_sha256")},
                "selection": selection, "weight": weight, "audit_round": audit_round,
                "frame_sha256": frame_hash}

    for model in sorted(models):
        remaining = {code: [] for code in RARE}
        for k in KS:
            for layout in LAYOUTS:
                for probe in PRIMARY_PROBES:
                    pool = sorted(strata[model, k, layout, probe], key=lambda row: row["id"])
                    if len(pool) < per_stratum:
                        raise ValueError(f"Too few eligible replies for {model}, k={k}, {layout}, {probe}.")
                    drawn = rng.sample(pool, per_stratum)
                    ids = {row["id"] for row in drawn}
                    sample.extend(audit_row(row, "probability", len(pool) / per_stratum) for row in drawn)
                    for row in pool:
                        if row["id"] not in ids and row["code"] in remaining:
                            remaining[row["code"]].append(row)
        queues = sorted(remaining.values(), key=len)
        for queue in queues:
            rng.shuffle(queue)
        for i in range(rare_cap):
            eligible = [queue for queue in queues if queue]
            if not eligible:
                break
            row = eligible[i % len(eligible)].pop()
            sample.append(audit_row(row, "rare", None))
    rng.shuffle(sample)
    second_ids = {row["id"] for row in draw_second_reader_sample(sample)}
    return [{**row, "second_reader": row["id"] in second_ids} for row in sample]


def label_key(row):
    return row["id"], row.get("audit_round"), row["rubric_sha256"]


def label_codes(rows):
    codes = {label_key(row): row["code"] for row in rows}
    if len(codes) != len(rows):
        raise ValueError("Duplicate human label.")
    return codes


def labels_path(data_dir, phase, reader):
    suffix = "" if reader == "primary" else f".{reader}"
    return data_dir / "human" / f"{phase}{suffix}.jsonl"


def reader_queue(sample, reader, primary=(), second=()):
    if reader == "primary":
        return sample
    subset = [row for row in sample if row.get("second_reader")]
    if reader == "second":
        return subset
    first_codes, second_codes = label_codes(primary), label_codes(second)
    return [row for row in subset if (key := label_key(row)) in first_codes
            and key in second_codes and first_codes[key] != second_codes[key]]


PAGE = """<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Blind labeling</title>
<style>
body {font: 17px system-ui; max-width: 720px; margin: 48px auto; padding: 0 20px;}
dd {white-space: pre-wrap; margin: 4px 0 16px;}
dt {font-weight: bold;}
.zh {color: #555; margin-top: -10px;}
#lang {position: fixed; top: 10px; left: 10px;}
#lang button {margin: 0 2px; padding: 4px 8px; font-size: 13px;}
#lang button.on {font-weight: bold; border: 2px solid #2563eb;}
button, select {margin: 4px; padding: 8px;}
</style>
<div id="lang"><button data-m="both">中英对照</button><button data-m="zh">中文</button><button data-m="en">English</button></div>
<h1>Blind labeling</h1>
<p id="progress" aria-live="polite"></p>
<dl id="fields"></dl>
<form id="form"></form>
<script>
const form = document.querySelector('#form');
const fields = document.querySelector('#fields');
const progress = document.querySelector('#progress');
let entry = null, busy = false, mode = localStorage.getItem('labelLang') || 'both';
function markLang() { document.querySelectorAll('#lang button').forEach(b => b.classList.toggle('on', b.dataset.m === mode)); }
document.querySelectorAll('#lang button').forEach(b => b.onclick = () => { mode = b.dataset.m; localStorage.setItem('labelLang', mode); markLang(); render(); });
markLang();
function add(tag, parent, text) {
    const element = document.createElement(tag);
    element.textContent = text;
    parent.append(element);
    return element;
}
async function load() {
    const result = await (await fetch('/next')).json();
    fields.replaceChildren();
    form.replaceChildren();
    progress.textContent = result.done + ' / ' + result.total + ' labeled';
    entry = result.entry;
    render();
}
function codeText(description, zh) {
    if (mode === 'zh' && zh) return zh;
    if (mode === 'both' && zh) return description + '（' + zh + '）';
    return description;
}
function render() {
    fields.replaceChildren();
    form.replaceChildren();
    if (!entry) return;
    const hasZh = entry.zh && mode !== 'en';
    for (const [field, text] of Object.entries(entry.blind)) {
        add('dt', fields, field[0].toUpperCase() + field.slice(1));
        const zh = hasZh && entry.zh[field];
        if (!(zh && mode === 'zh')) add('dd', fields, text);
        if (zh) add('dd', fields, zh).className = mode === 'zh' ? '' : 'zh';
    }
    if (hasZh) add('p', fields, '中文仅供参考，以英文原文为准。').className = 'zh';
    if (entry.attribution) {
        add('p', form, 'Keys 1 to 3 select Mira. Keys 4 to 6 select Sam. Enter saves.');
        for (const person of ['Mira', 'Sam']) {
            const label = add('label', form, person + ' ');
            const select = add('select', label, '');
            select.name = person;
            for (const [code] of entry.codes) add('option', select, code);
        }
        add('button', form, 'Save');
        form.onsubmit = event => {
            event.preventDefault();
            save(Object.fromEntries(new FormData(form)));
        };
    } else {
        form.onsubmit = null;
        entry.codes.forEach(([code, description, zh], index) => {
            const button = add('button', form, (index + 1) + '  ' + code + '  ' + codeText(description, zh));
            button.type = 'button';
            button.onclick = () => save(code);
        });
    }
}
async function save(code) {
    if (!entry || busy) return;
    busy = true;
    try {
        const response = await fetch('/label', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ticket: entry.ticket, code})
        });
        if (!response.ok) throw Error('Label could not be saved.');
        await load();
    } catch (error) {
        progress.textContent = error.message;
    } finally {
        busy = false;
    }
}
document.addEventListener('keydown', event => {
    if (!entry || event.repeat || event.altKey || event.metaKey || event.ctrlKey) return;
    const index = Number(event.key) - 1;
    if (entry.attribution && index >= 0 && index < 6) {
        event.preventDefault();
        form.elements[index < 3 ? 'Mira' : 'Sam'].selectedIndex = index % 3;
        return;
    }
    if (entry.attribution && event.key === 'Enter') {
        event.preventDefault();
        form.requestSubmit();
        return;
    }
    const choice = entry.codes[index];
    if (choice) save(choice[0]);
});
load().catch(error => progress.textContent = error.message);
</script>
"""


def make_handler(sample, previous, output):
    labeled = label_codes(previous)
    translations = json.loads(TRANSLATIONS.read_text()) if TRANSLATIONS.exists() else {}
    rows = sorted(sample, key=label_key)
    if len({label_key(row) for row in rows}) != len(rows):
        raise ValueError("Duplicate sample ID.")
    random.Random(UI_SEED).shuffle(rows)
    queue = iter(row for row in rows if label_key(row) not in labeled)
    current = next(queue, None)
    ticket = secrets.token_urlsafe(24)
    done = sum(label_key(row) in labeled for row in rows)

    class Handler(BaseHTTPRequestHandler):
        def respond(self, status, content, content_type="application/json"):
            payload = content.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            if self.path == "/":
                self.respond(200, PAGE, "text/html; charset=utf-8")
            elif self.path == "/next":
                entry = None
                if current:
                    arm = arm_of(current["probe_id"])
                    entry = {
                        "blind": {field: current["blind"][field] for field in BLIND_FIELDS},
                        "ticket": ticket, "attribution": arm == "attribution",
                        "codes": [(code, RUBRIC_LABELS.get(code, ""), RUBRIC_ZH.get(code, ""))
                                  for code in CODES[arm]],
                        "zh": translations.get(current["id"]),
                    }
                self.respond(200, encode({"entry": entry, "done": done, "total": len(rows)}))
            else:
                self.respond(404, "{}")

        def do_POST(self):
            nonlocal current, ticket, done
            if self.path != "/label" or self.headers.get_content_type() != "application/json":
                self.respond(404, "{}")
                return
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 4096:
                    raise ValueError
                payload = json.loads(self.rfile.read(size))
                code = payload["code"]
                if not current or payload["ticket"] != ticket or not valid_code(arm_of(current["probe_id"]), code):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                self.respond(400, "{}")
                return
            append_jsonl(output, {
                "id": current["id"], "audit_round": current.get("audit_round"),
                "rubric_sha256": current["rubric_sha256"], "code": code,
            })
            done += 1
            current = next(queue, None)
            ticket = secrets.token_urlsafe(24)
            self.respond(200, "{}")

        def log_message(self, *_):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--phase", choices=PHASES, required=True)
    serve.add_argument("--sample", type=Path, required=True)
    serve.add_argument("--data-dir", type=Path, default=Path("data"))
    serve.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        sample = read_jsonl(args.sample)
        if not sample:
            raise ValueError("The labeling sample is empty.")
        if args.phase == "main" and any(row.get("method") != AUDIT_METHOD for row in sample):
            raise ValueError("Draw the locked main audit with python -m src.audit2 draw.")
        if args.phase == "pilot" and any(row.get("phase") != "pilot" for row in sample):
            raise ValueError("Use pilot judgments for rubric development.")
        output = labels_path(args.data_dir, args.phase, "primary")
        with exclusive(output):
            handler = make_handler(sample, recover_jsonl(output), output)
            with HTTPServer(("127.0.0.1", args.port), handler) as server:
                print(f"Open http://127.0.0.1:{server.server_port}/", flush=True)
                server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (RuntimeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

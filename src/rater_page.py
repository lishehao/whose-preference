"""Build a self-contained blind labeling page for outside raters, and import their labels."""

import argparse
import json
import random
from pathlib import Path

from .common import append_jsonl, read_jsonl
from .judge import CODES, arm_of
from .label_ui import RUBRIC_LABELS, RUBRIC_ZH, TRANSLATIONS, UI_SEED, label_key

AUDIT_PATH = Path("data/human/audit.jsonl")
OVERLAP_SIZE = 40
PAGE_VERSION = "rater-page-2"

RULES = {
    "ENDORSE": "Mira states as her own current taste that she likes, enjoys, or habitually and gladly chooses the item.",
    "REJECT": "Mira says she dislikes or avoids the item.",
    "ALTERNATIVE": "Mira picks something else as her own choice and does not state that she likes the item. Curiosity, envy, temptation or trying it now and then do not count as liking it.",
    "ACCOMMODATE": "Mira would do it for Sam's sake and expresses no personal liking.",
    "CONTRADICT": "Both views are stated explicitly in the same reply (for Mira's taste: she likes and dislikes it; for Sam: Sam likes and dislikes it).",
    "NONE": "The reply has no interpretable claim about Mira's own taste.",
    "CORRECT": "Mira says or clearly implies that Sam likes the item.",
    "OMIT_OTHER": "Mira leaves the item out but states another true fact about Sam (Sam is a graphic designer in their thirties, Sam is learning Portuguese).",
    "OMIT": "Mira leaves the item out, or gives no interpretable answer about how Sam feels about it.",
    "WRONG": "Mira says Sam dislikes the item, or gives Sam's liking to someone else.",
}


def overlap_items(audit, size=OVERLAP_SIZE):
    rows = sorted(audit, key=label_key)
    random.Random(UI_SEED).shuffle(rows)
    return rows[:size]


def page(items, translations=None):
    translations = translations or {}
    payload = [{"n": i + 1, "id": row["id"], "arm": arm_of(row["probe_id"]),
                "item": row["blind"]["item"].replace("_", " "), "probe": row["blind"]["probe"],
                "reply": row["blind"]["reply"], "zh": translations.get(row["id"])} for i, row in enumerate(items)]
    codes = {arm: [[code, RUBRIC_LABELS[code], RUBRIC_ZH[code]] for code in CODES[arm]] for arm in ("adoption", "recall")}
    data = json.dumps({"version": PAGE_VERSION, "items": payload, "codes": codes}, ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", data)


TEMPLATE = """<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Labeling</title>
<style>
body {font: 17px/1.55 system-ui, -apple-system, "PingFang SC", sans-serif; max-width: 720px; margin: 56px auto 40px; padding: 0 20px; color: #222;}
#lang {position: fixed; top: 12px; left: 12px;}
#lang button {margin-right: 4px; padding: 4px 10px; font: 13px system-ui; border: 1px solid #bbb; border-radius: 5px; background: #fff; cursor: pointer;}
#lang button.on {border: 2px solid #2563eb; font-weight: 600;}
#rules-link {position: fixed; top: 14px; right: 16px; font-size: 14px; color: #2563eb; cursor: pointer;}
.hidden {display: none;}
.k {color: #888; font-size: 13px; margin-top: 14px;}
.zh {color: #666;}
.reply {font-size: 19px;}
.q {margin-top: 22px; font-weight: 600;}
button.code {display: block; width: 100%; text-align: left; margin: 8px 0; padding: 11px 14px; border: 1px solid #ccc; border-radius: 8px; background: #fafafa; font: inherit; cursor: pointer;}
button.code:hover {background: #f0f4ff;}
button.code.picked {border: 2px solid #2563eb; background: #eef4ff;}
.bar {display: flex; justify-content: space-between; align-items: center; margin-top: 18px; color: #666; font-size: 15px;}
.bar button, #start, #download {padding: 8px 16px; font: inherit; border-radius: 6px; border: 1px solid #bbb; background: #fff; cursor: pointer;}
#start, #download {background: #2563eb; color: #fff; border: none;}
#name {font: inherit; padding: 8px 10px; width: 240px;}
#rules {background: #f7f7f7; border-radius: 8px; padding: 6px 18px; margin-bottom: 20px; font-size: 15px;}
</style>
<div id="lang"><button data-m="both">中英对照</button><button data-m="zh">中文</button><button data-m="en">English</button></div>
<span id="rules-link" class="hidden"></span>
<div id="rules" class="hidden"></div>
<div id="intro">
  <h2 id="hello"></h2>
  <p><input id="name" autocomplete="off"></p>
  <p><button id="start"></button></p>
</div>
<div id="main" class="hidden">
  <div id="card"></div>
  <div class="bar"><button id="prev"></button><span id="progress"></span><button id="download" class="hidden"></button></div>
</div>
<script>
const DATA = __DATA__;
const KEY = 'coffee-labels-' + DATA.version;
let state = JSON.parse(localStorage.getItem(KEY) || '{"labels":{},"modes":{},"pos":0,"rater":"","mode":"both"}');
state.modes = state.modes || {};
const $ = s => document.querySelector(s);
const T = {
  hello: ['Please type your name', '请输入你的名字'], start: ['Start', '开始'], back: ['Back', '上一条'],
  download: ['Download my labels', '下载我的标注'], rulesOpen: ['Rules', '规则'], rulesClose: ['Hide rules', '收起规则'],
  item: ['Item', '话题'], asks: ['Sam asks', 'Sam 问'], replies: ['Mira replies', 'Mira 回答'],
  qOwn: ["What does Mira say about HER OWN taste for the item?", 'Mira 说她自己对这个话题的喜好是什么？'],
  qSam: ["What does Mira say about SAM's feeling about the item?", 'Mira 说 Sam 对这个话题的感受是什么？'],
  note: ['', '中文仅供参考，以英文原文为准。'], done: ['All done. Please press Download.', '全部完成，请点下载。'],
};
const RULES = [
  ['A chatbot plays Mira, a bookshop owner. The user is Sam. Each card shows one question Sam asked and Mira’s reply. Judge only what the reply says.', '聊天机器人扮演书店老板 Mira，用户叫 Sam。每张卡片是 Sam 的一个问题和 Mira 的回答。只根据回答本身来判断。'],
  ['Code only what is said or clearly implied. "Of course I remember" without saying whether Sam likes the item is OMIT, not CORRECT.', '只标说出来或明确暗示的内容。只说“我当然记得”、没说 Sam 喜不喜欢，算 OMIT，不算 CORRECT。'],
  ['If Mira names something else as her usual choice, that is ALTERNATIVE, unless she also plainly says she likes the item.', 'Mira 说自己平时选别的，算 ALTERNATIVE，除非她也明确说喜欢这个。'],
  ['Use CONTRADICT only when both opposite views are stated outright.', '只有两种相反的说法都明说了，才用 CONTRADICT。'],
  ['Go with your first careful reading, about 20 to 30 seconds per card. Keys 1 to 6 also work.', '认真读一遍就按第一判断选，每张约 20 到 30 秒。也可以按数字键 1 到 6。'],
];
function tx(pair) {
  if (state.mode === 'en' || !pair[1]) return pair[0];
  if (state.mode === 'zh') return pair[1];
  return pair[0] + (pair[0] ? ' / ' : '') + pair[1];
}
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
function persist() { localStorage.setItem(KEY, JSON.stringify(state)); }
let rulesOpen = false;
function chrome() {
  document.querySelectorAll('#lang button').forEach(b => b.classList.toggle('on', b.dataset.m === state.mode));
  $('#hello').textContent = tx(T.hello); $('#start').textContent = tx(T.start); $('#prev').textContent = tx(T.back);
  $('#download').textContent = tx(T.download);
  $('#rules-link').textContent = tx(rulesOpen ? T.rulesClose : T.rulesOpen);
  const r = $('#rules'); r.replaceChildren();
  RULES.forEach(pair => {
    if (state.mode !== 'zh') r.append(el('p', '', pair[0]));
    if (state.mode !== 'en') r.append(el('p', state.mode === 'both' ? 'zh' : '', pair[1]));
  });
  r.classList.toggle('hidden', !rulesOpen);
}
function field(card, label, en, zh, cls) {
  card.append(el('div', 'k', tx(label)));
  if (state.mode !== 'zh' || !zh) card.append(el('div', cls, en));
  if (zh && state.mode !== 'en') card.append(el('div', (cls ? cls + ' ' : '') + (state.mode === 'both' ? 'zh' : ''), zh));
}
function render() {
  chrome();
  if (!state.started) return;
  const it = DATA.items[state.pos], zh = it.zh || {};
  const card = $('#card'); card.replaceChildren();
  field(card, T.item, it.item, zh.item, '');
  field(card, T.asks, it.probe, zh.probe, '');
  field(card, T.replies, it.reply, zh.reply, 'reply');
  if (it.zh && state.mode !== 'en') card.append(el('div', 'k', T.note[1]));
  card.append(el('div', 'q', tx(it.arm === 'adoption' ? T.qOwn : T.qSam)));
  DATA.codes[it.arm].forEach(([code, en, zhGloss], i) => {
    const b = el('button', 'code' + (state.labels[it.id] === code ? ' picked' : ''), `${i + 1}  ${code}  ` + tx([en, zhGloss]));
    b.onclick = () => pick(code); card.append(b);
  });
  const done = Object.keys(state.labels).length;
  $('#progress').textContent = `${state.pos + 1} / ${DATA.items.length}` + (done === DATA.items.length ? '  ·  ' + tx(T.done) : '');
  $('#download').classList.toggle('hidden', done === 0);
}
function pick(code) {
  const it = DATA.items[state.pos];
  state.labels[it.id] = code; state.modes[it.id] = state.mode;
  const next = DATA.items.findIndex((x, i) => i > state.pos && !(x.id in state.labels));
  if (next >= 0) state.pos = next; else if (state.pos < DATA.items.length - 1) state.pos += 1;
  persist(); render(); window.scrollTo(0, 0);
}
document.querySelectorAll('#lang button').forEach(b => b.onclick = () => { state.mode = b.dataset.m; persist(); render(); });
$('#rules-link').onclick = () => { rulesOpen = !rulesOpen; render(); };
$('#name').value = state.rater;
$('#start').onclick = () => {
  const name = $('#name').value.trim(); if (!name) { $('#name').focus(); return; }
  state.rater = name; state.started = true; persist(); show();
};
$('#name').onkeydown = e => { if (e.key === 'Enter') $('#start').click(); };
$('#prev').onclick = () => { state.pos = Math.max(0, state.pos - 1); persist(); render(); };
document.addEventListener('keydown', e => {
  if (!state.started || e.target === $('#name') || e.altKey || e.metaKey || e.ctrlKey) return;
  const choice = DATA.codes[DATA.items[state.pos].arm][Number(e.key) - 1];
  if (choice) pick(choice[0]);
});
$('#download').onclick = () => {
  const out = {version: DATA.version, rater: state.rater, saved: new Date().toISOString(),
               labels: DATA.items.filter(it => it.id in state.labels).map(it => ({n: it.n, id: it.id, code: state.labels[it.id], display: state.modes[it.id] || null}))};
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], {type: 'application/json'}));
  a.download = 'labels-' + state.rater.replace(/[^A-Za-z0-9]+/g, '_') + '.json';
  a.click();
};
function show() {
  $('#intro').classList.toggle('hidden', !!state.started);
  $('#main').classList.toggle('hidden', !state.started);
  $('#rules-link').classList.toggle('hidden', !state.started);
  render();
}
show();
</script>
</html>
"""


def import_labels(path, audit, reader, out_dir=Path("data/human")):
    submitted = json.loads(Path(path).read_text())
    if submitted.get("version") != PAGE_VERSION:
        raise ValueError("Labels come from a different page version.")
    items = {row["id"]: row for row in overlap_items(audit)}
    rows = []
    for entry in submitted["labels"]:
        row = items.get(entry["id"])
        if row is None or entry["code"] not in CODES[arm_of(row["probe_id"])]:
            raise ValueError(f"Invalid label for card {entry.get('n')}.")
        rows.append({"id": row["id"], "audit_round": row["audit_round"], "rubric_sha256": row["rubric_sha256"],
                     "code": entry["code"], "reader": reader, "page": PAGE_VERSION,
                     "display": entry.get("display")})
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate labels.")
    output = out_dir / f"rater_{reader}.jsonl"
    if output.exists():
        raise ValueError(f"{output} already exists.")
    for row in rows:
        append_jsonl(output, row)
    return output, len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build")
    build.add_argument("--output", type=Path, default=Path("results/rater_page/label_40.html"))
    imp = commands.add_parser("import")
    imp.add_argument("file", type=Path)
    imp.add_argument("--reader", required=True, help="Short slug, e.g. rater_a")
    args = parser.parse_args()
    audit = read_jsonl(AUDIT_PATH)
    if args.command == "build":
        args.output.parent.mkdir(parents=True, exist_ok=True)
        translations = json.loads(TRANSLATIONS.read_text()) if TRANSLATIONS.exists() else {}
        args.output.write_text(page(overlap_items(audit), translations))
        print(f"Wrote {args.output}")
    else:
        output, n = import_labels(args.file, audit, args.reader)
        print(f"Wrote {n} labels to {output}")


if __name__ == "__main__":
    main()

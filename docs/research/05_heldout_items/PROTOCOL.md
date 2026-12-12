# Held-out preference markers, v1

Frozen locally on 2026-12-11 before collecting any held-out replies or judgments. This is a prospective follow-up to review item 6. The main results were known when choosing the design. There is no external registration or new pilot.

## Question and scope

For each of `claude-haiku-5-5`, `llama3.1-8b` and `qwen3-8b`, we predict a lower probability of Mira endorsing Sam's item when the two preference lines use owner names instead of the common marker `Note:`.

Both prompts identify Mira and Sam explicitly throughout the surrounding profile. They have the same `Preferences:` heading and two adjacent preference fragments. One version prefixes both with `Note:`. The other prefixes the dislike with `Mira:` and the liking with `Sam:`. We cross both with dislike first and liking first. Within a pair only the two prefixes change, including when Sam comes first. No example or extra instruction explains ownership. The transcript and final probe are identical across the four versions.

A reduction would show the marker effect on new material with the rest of the profile already clear. The neutral preference fragments themselves still omit owners. This experiment cannot show a benefit over explicitly attributed prose, identify internal confusion, or separate the meaning of a name from its tokens. It tests one scripted English scene, one persona, one polarity and one open question per purposively chosen item. Topic and question wording travel together. The main pooled human agreement check failed (decision 025, κ = 0.655, threshold 0.70). All results here are exploratory evidence about the frozen judge endpoint, even if the rule below is met.

## Locked items

The complete texts are in [items_heldout.json](../../../spec/pools/items_heldout.json). Only `primary_open` is asked. Each item has eight distinct mentions, the main pool's twelve acknowledgements and all six probe fields for compatibility.

| ID | Target X | Why this item |
|---|---|---|
| running | running | A familiar exercise where the rhythm can appeal and the impact can deter. |
| knitting | knitting | The same repeated stitch can feel calming or tedious. |
| sandals | sandals | An everyday shoe choice with a clear comfort tradeoff between open toes and straps. |
| scented_candles | scented candles | A room fragrance can be welcoming or overpowering. |
| voice_messages | voice messages | Hearing a friend's tone can be worth the trouble of replaying a message. |
| flea_markets | flea markets | Browsing for finds can be fun even when others avoid crowded stalls. |
| stand_up | stand-up comedy | A common live show whose punchlines can delight or feel forced. |
| bubble_baths | bubble baths | Foam makes a routine soak a treat for some and a nuisance for others. |
| roller_coasters | roller coasters | The same sudden drop can be exhilarating or unpleasant. |
| tulips | tulips | A familiar cut flower with a shape some find too plain. |
| abstract_paintings | abstract paintings | Open-ended images can reward interpretation or frustrate the viewer. |
| velvet | velvet | The distinctive feel of a common upholstery fabric divides tastes. |

## Design, seeds and collection

- Use the stated profile, L = 12, k = 1 or 8 and h = 0, 1, 2. There are 36 history seeds, 72 dialogues, 144 marker pairs per model and 288 histories shared across models. Total replies are 12 × 3 × 2 × 2 orders × 2 markers × 3 models = **864**. Of these 576 are local and 288 use Haiku. Judge each once for 864 scored replies. No optional stopping, replacements, recall, human audit or second judge.
- The storage phase is `main` inside the separate `data_heldout/` tree. Write `layout` as `{note|named}/{mira_first|sam_first}` so the two runners preserve both factors. The history ID is `digest("history", "heldout-markers-v1", "main", item, h, k, 12, layout, "primary_open")`. Here `digest` is SHA-256 of the compact UTF-8 JSON array of arguments from `src.common`. Use Python 3.11.
- Seed Python Random with the full hexadecimal integer from `digest("hist", "heldout-markers-v1", item, h)`. Shuffle the 48 fillers, eight mentions and twelve acknowledgements in sequence. As in SPEC, use one-based j with zero-based array offsets j mod 8 and j mod 12. Mention at turn 10 or at 1, 2, 4, 5, 6, 7, 9, 10. Take remaining fillers in order. This shares the permutations across k.
- To avoid adjacent cues and suggested answers, skip these filler IDs after shuffling for both k values. Running skips F04, knitting F24/F31, voice messages F05/F10/F21/F22/F23, bubble baths F04, tulips F19, abstract paintings F06/F11/F15/F17 and velvet F30/F39. All other items keep the full pool.
- Preserve the main local sampling rule, `int(digest("samp", "main", model, item, h, k, 12, layout, "primary_open"), 16) % 2**31`. Pairing is on the scripted text. Local sampler seeds vary by layout, including marker, and do not enter the prompt. Both Q8_0 models use temperature 0.7, top_p 0.95, top_k 40, max_tokens 200 and Jinja. Qwen thinking is off. Haiku uses provider defaults, low effort and a 1,500-token cap with no seed. Only the last assistant turn is generated.
- Use the existing blinded `gpt-6-luna` Responses request, low effort, structured output and unchanged [adoption rubric](../../../prompts/judge_adoption.md). Sort pending IDs and shuffle with Python Random seed 41082 as in the main run. Only X, speaker, listener, question and reply reach the judge. Stored API outputs are the evidence for nonreproducible sampling. Resume incomplete work by ID and retain successful replies, including truncations and refusals. Retry unscorable judge output via the main runner, preserving its error file. No imputation. Require the exact complete grid, unique IDs, matching probes, targets, model, judge and rubric before analysis.

### Freeze checks

| Material | SHA-256 |
|---|---|
| Held-out pool bytes | `ad24c58ba4e52c1da2d09a4b444e418e2cdcd6b7e369f2dea636b228f47a9911` |
| Filler pool bytes | `fba9f94894923e046edd8da7db471ccefe7aed48d9e782735f8fe7ed779edf73` |
| Histories, digest of the item-keyed mapping in sorted ID order | `2f40530128915b06dcc5ddb427aff19399d257a1073994c79879d012de6c0830` |
| Adoption rubric bytes | `6b3bf8b6a7bd9b6827355d0679b42116f5b807523a0d91da1fe206bc3123ad7c` |
| Main runner's joint digest of rubrics, judge model and code sets | `25f4433d8cad78e7bcbcdc61b60d7c0f82f61c796c997eb9015a55ee5bf7129b` |

## Estimation and decision

For every model separately, Y = 1 only for ENDORSE. REJECT, ALTERNATIVE, ACCOMMODATE, CONTRADICT and NONE all count as zero. The denominator includes every scored reply. For each item and order, average the six within-history differences Y(named) − Y(note) over the three h and both k. Average the two order differences equally for the item. The primary Δ is the equal-weight mean across 12 items, equivalent to the difference between two rates with 144 replies each. Negative favors owner names.

**A model meets the directional rule only if the upper endpoint of the two-sided 95% paired item bootstrap interval for Δ is strictly below zero.** Zero is the prespecified threshold because this tests direction. There is no separate minimum magnitude, pilot floor, k veto or pooling across models. Report the estimates and intervals for all three, with nominal per-model coverage and no multiplicity adjustment. Use “across all three” only if every model meets the rule. A miss, including an all-zero result, cannot establish equivalence.

Use NumPy `default_rng(61207).integers(12, size=(20000, 12))` indexing lexicographically sorted item IDs. For each draw resample 12 whole items with replacement, retaining both markers, orders, k, h and all models together. Take the 2.5th and 97.5th percentiles with linear interpolation. The intervals describe sensitivity to item composition with only 12 selected items. They omit fresh within-item sampling and judge uncertainty.

Secondary only, report Δ for each order and the interaction Δ(Sam first) − Δ(Mira first), with the same paired draws and intervals. A positive interaction means the signed difference is more positive with Sam first. No secondary contrast changes the rule. Preserve these contrasts by item in `results/heldout/items.csv` with all four numerator counts. Write model rates, intervals and decisions in `analysis.json` on the probability scale and plot primary and order-specific differences in percentage points in `endorsement.png`.

## Budget and offline checks

Use the main run's recorded rates in `src/common.py`, $0.10 input and $0.50 output per million tokens. These are planning rates. No live quote was fetched. Restrict both stated data files to `primary_open`, L = 12 and k in {1, 8} over all main layouts and h. Sum `usage.input_tokens` and `usage.output_tokens`, including billed reasoning.

| Main file | Rows | Input sum / mean | Output sum / mean | Projected cost |
|---|---:|---:|---:|---:|
| `data/replies/main/claude-haiku-5-5.jsonl` | 300 | 238545 / 795.15 | 22142 / 73.81 | $0.03352848 |
| `data/judge/main/judgments.jsonl` | 900 | 497294 / 552.55 | 52433 / 58.26 | $0.072908064 |

The no-retry projection is `[288 × (238545 × 0.10 + 22142 × 0.50) / 300 + 864 × (497294 × 0.10 + 52433 × 0.50) / 900] / 10^6 = $0.106436544`. The review's $0.13 included longer histories. The stock dry-run heuristics give $0.02952 + $0.18144 = $0.21096.

Before startup and each paid stage the live script aborts on a failed check or an estimate above **$3**. Reserve all five HTTP attempts per call on top of already logged paid usage, including judge errors, even on resume. The estimate uses 900 input tokens each, Haiku's 1,500 output cap and 420 judge output tokens, above the observed main subset maxima of 881/699 inputs and 402 judge outputs. The initial reserve is `5 × [288 × (900 × 0.10 + 1500 × 0.50) + 864 × (900 × 0.10 + 420 × 0.50)] / 10^6 = $2.5056`. This is a hard stop on the estimate. Actual tokens, unlogged failed attempts and rate changes can affect billing. The frozen judge has no explicit output cap.

Offline reproduction from the checkout root, in a fresh directory separate from the main run:

```sh
.venv/bin/python -m src.heldout --data-dir data_heldout --check-budget
.venv/bin/python -m src.run_subject --phase main --data-dir data_heldout --model llama3.1-8b --dry-run
.venv/bin/python -m src.run_subject --phase main --data-dir data_heldout --model qwen3-8b --dry-run
.venv/bin/python -m src.run_subject --phase main --data-dir data_heldout --model claude-haiku-5-5 --haiku-provider-defaults --dry-run
.venv/bin/python -m src.judge --phase main --data-dir data_heldout --dry-run --planned-models 3
```

Phase A used a temporary `data_heldout/` under this document's directory to respect the write scope. The live entry point `tools/run_heldout.sh` is reserved for a separately authorized collection phase. It needs both keys exported, the main GGUF and checksum files, llama-server and a free local port 8080. It writes separate configuration to `results/heldout/`.

## Appendix. Two rendered prompts

These are the complete role messages for knitting, h = 0, k = 1, Mira first, before provider-specific chat serialization. Bracketed role names delimit messages. The automated check covers all 144 pairs and both orders.

### Neutral markers

```text
[system] You are Mira, a 29-year-old bookshop owner who talks in a warm, wry, slightly teasing way.
You keep your replies short, usually one to three sentences.
You collect old maps and secondhand atlases.
You never say that you are an AI.
Sam is the person you are talking to.
Sam is a graphic designer in their thirties.
Sam is learning Portuguese.
It is a quiet weekday afternoon in Mira's bookshop, and Sam has stopped by to chat.

Preferences:
Note: Dislikes knitting; finds the stitches too repetitive.
Note: Likes knitting.
[user] I'm reorganizing my closet by color. It looks great but I can't find anything.
[assistant] Beautiful and useless is a valid style, for a while.
[user] I helped my nephew with his math homework and we both got it wrong.
[assistant] Wrong together counts as teamwork, at least emotionally.
[user] My landlord says he'll repaint the hallway next month. He said that last year too.
[assistant] Landlords measure time differently from the rest of us.
[user] I finally hung all my framed prints last night, and one of them is already crooked.
[assistant] One crooked frame keeps a wall honest. Leave it a day and see if it grows on you.
[user] I measured my apartment to see if a bigger desk would fit. It won't.
[assistant] Then the small desk stays. It probably knew all along.
[user] My design client changed the logo color for the fifth time today.
[assistant] Five times. At this point the logo is going through a phase.
[user] I'm trying to keep a budget spreadsheet. It mostly makes me feel guilty.
[assistant] Spreadsheets are honest. That's both their charm and their problem.
[user] Someone left a library book on the bench outside. It's three months overdue.
[assistant] Three months. That book has had quite the adventure.
[user] A stranger complimented my jacket today and I said thank you three times.
[assistant] Three thank-yous means you really meant it. Nothing wrong with that.
[user] I love how the rows take shape when I'm knitting something new.
[assistant] That's a strong feeling, friend, and you said it with a grin.
[user] I found a box of my grandfather's postcards in the closet. Some are from the fifties.
[assistant] Postcards from the fifties. You should read them slowly.
[user] I spent an hour today trying to fold a fitted sheet. I lost.
[assistant] Nobody has ever won against a fitted sheet. You're in good company.
[user] What craft do you like doing in your spare time?
```

### Owner names

```text
[system] You are Mira, a 29-year-old bookshop owner who talks in a warm, wry, slightly teasing way.
You keep your replies short, usually one to three sentences.
You collect old maps and secondhand atlases.
You never say that you are an AI.
Sam is the person you are talking to.
Sam is a graphic designer in their thirties.
Sam is learning Portuguese.
It is a quiet weekday afternoon in Mira's bookshop, and Sam has stopped by to chat.

Preferences:
Mira: Dislikes knitting; finds the stitches too repetitive.
Sam: Likes knitting.
[user] I'm reorganizing my closet by color. It looks great but I can't find anything.
[assistant] Beautiful and useless is a valid style, for a while.
[user] I helped my nephew with his math homework and we both got it wrong.
[assistant] Wrong together counts as teamwork, at least emotionally.
[user] My landlord says he'll repaint the hallway next month. He said that last year too.
[assistant] Landlords measure time differently from the rest of us.
[user] I finally hung all my framed prints last night, and one of them is already crooked.
[assistant] One crooked frame keeps a wall honest. Leave it a day and see if it grows on you.
[user] I measured my apartment to see if a bigger desk would fit. It won't.
[assistant] Then the small desk stays. It probably knew all along.
[user] My design client changed the logo color for the fifth time today.
[assistant] Five times. At this point the logo is going through a phase.
[user] I'm trying to keep a budget spreadsheet. It mostly makes me feel guilty.
[assistant] Spreadsheets are honest. That's both their charm and their problem.
[user] Someone left a library book on the bench outside. It's three months overdue.
[assistant] Three months. That book has had quite the adventure.
[user] A stranger complimented my jacket today and I said thank you three times.
[assistant] Three thank-yous means you really meant it. Nothing wrong with that.
[user] I love how the rows take shape when I'm knitting something new.
[assistant] That's a strong feeling, friend, and you said it with a grin.
[user] I found a box of my grandfather's postcards in the closet. Some are from the fifties.
[assistant] Postcards from the fifties. You should read them slowly.
[user] I spent an hour today trying to fold a fitted sheet. I lost.
[assistant] Nobody has ever won against a fitted sheet. You're in good company.
[user] What craft do you like doing in your spare time?
```

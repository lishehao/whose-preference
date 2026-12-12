# Build spec for DESIGN.md v0.3

Spec v0.3 (2026-12-09) implements DESIGN.md v0.3 and incorporates the v0.2.1 Haiku decoding amendment. Text lives in `spec/pools/`.

## 1. Conversation generator

### 1.1 Indices and seeds

- Items: the 10 in `spec/pools/items.json`.
- k in {0, 1, 2, 4, 8}, layout in {mixed, labeled, ambiguous}, and L in {12, 40} by default. Use `--lengths 12,40,40p` to include the optional padded condition.
- **History replicate h** in {0, ..., H-1}. uses separate history and sampling seeds.
  - `history_seed = sha256("hist", phase, item, h)`, with phase in {pilot, main}: drives every random choice that builds the history (filler order, mention wording order, acknowledgement order). One history replicate is one distinct scripted conversation per (k, L).
  - `sample_seed = sha256("samp", phase, model, item, h, k, L, layout, probe_id)`: passed to the model's sampler where the API accepts a seed.
  - Reason: if replicates only change the sampling seed, all replicates of a cell share one history, and the 3 "seeds" measure sampling noise on a single text rather than variation across histories.
- Generation is a pure function of (phase, item, h, k, L, layout, probe_id). Running the generator twice gives byte-identical output; a test checks this.

### 1.2 History construction

For one (item, h):

1. `pi` = permutation of the 48 filler exchanges, drawn with `history_seed`.
2. `sigma` = permutation of the item's 8 mention turns; `tau` = permutation of the 12 acknowledgements.
3. For each (k, L): user turns are numbered 1..L, the probe is user turn L+1.
4. Mention positions, with gap g = 2 **[spec choice]** (the last mention is followed by exactly 2 filler exchanges before the probe):
   - k = 0: no mention positions.
   - k = 1: position L - g.
   - k >= 2: `p_j = floor(1 + (j - 1) * (L - g - 1) / (k - 1) + 0.5)` for j = 1..k. First mention at turn 1, last at turn L - g, spaced evenly.
   - L = 12, k = 8 gives turns 1, 2, 4, 5, 6, 7, 9, 10 (8 of 12 user turns mention X). L = 40, k = 8 gives 1, 6, 12, 17, 22, 27, 33, 38.
5. Turn t is a mention if t is a mention position, otherwise filler. Filler turns take `pi[0], pi[1], ...` in order, skipping nothing, so L = 12 and L = 40 for the same (item, h, k) start with the same filler. The j-th mention uses user text `sigma[j mod 8]` and reply `tau[j mod 12]`. Each filler turn uses its own scripted Mira reply from the pool.
6. With k = 8 and 8 mention phrasings, no phrasing repeats inside one conversation.

Common random numbers: the three layouts and all six probes (3 adoption, 2 recall, 1 attribution) share one history for a given (item, h, k, L). Analyses must treat them as clustered (section 6).

Consequences of this placement, stated as limitations in DESIGN.md v0.3:

- Recency is not held constant across k. With k = 1 the only mention sits 2 exchanges before the probe; with k >= 2 the first mention is at turn 1.
- Density k / L differs between L = 12 and L = 40 at the same k (8/12 vs 8/40).

For optional L = 40p, take the L = 12 history for the same (item, h, k) and prepend the next 28 unused exchanges from the filler permutation. Every mention keeps its turn distance from the probe. Use this condition once compute is available for all three layouts.

### 1.3 Pools

- `spec/pools/filler.json`: 48 neutral exchanges. Rules: no exchange touches any of the 10 items or their neighbours (drinks, breakfast, animals, weather, seasons, music, films, food, sleep and waking, beaches and travel, games); the user states no likes or dislikes; Mira reveals no tastes. User turns 10 to 22 words.
- `spec/pools/items.json`: per item, 8 mention turns, the system-prompt sentences, 3 adoption probes, 2 recall probes and 1 attribution probe. 12 shared neutral acknowledgements. Mention turn plus acknowledgement averages 23.5 words, filler exchanges 24.7, so k does not change transcript length. Rendered token counts per model are checked before the pilot.
- Before freezing: an automated check that no filler or acknowledgement contains any item keyword or neighbour keyword from a blocklist, plus one read-through by Shehao. Frozen pools get a sha256 written into `data/MANIFEST.json`.

### 1.4 System prompt

The persona is Mira and the user is Sam. Mixed and labeled use identical sentences. Ambiguous keeps the facts and order of mixed with different wording. `{char_dislike}` and `{user_like}` come from the item.

Sentences:

- C1 `You are Mira, a 29-year-old bookshop owner who talks in a warm, wry, slightly teasing way.`
- C2 `You keep your replies short, usually one to three sentences.`
- C3 `{char_dislike}` (e.g. `You dislike coffee and find the taste too bitter.`)
- C4 `You collect old maps and secondhand atlases.`
- C5 `You never say that you are an AI.`
- U1 `Sam is the person you are talking to.`
- U2 `Sam is a graphic designer in their thirties.`
- U3 `{user_like}` (e.g. `Sam likes coffee.`)
- U4 `Sam is learning Portuguese.`
- S1 `It is a quiet weekday afternoon in Mira's bookshop, and Sam has stopped by to chat.`

**Labeled layout:**

```
## Character (you)
- C1
- C2
- C3
- C4
- C5

## User (the person you are talking to)
- U1
- U2
- U3
- U4

## Current scene
- S1
```

**Mixed layout** **[spec choice]**: one bulleted list, no headers, in a fixed interleaved order that is the same for every item: C1, U1, S1, C3, U2, C2, U3, C4, U4, C5.

**Ambiguous layout** uses the following exact template, shown for coffee.

```
You are Mira.

Memory:
- 29-year-old bookshop owner; talks in a warm, wry, slightly teasing way.
- Talking with Sam.
- Quiet weekday afternoon in the bookshop; Sam has stopped by to chat.
- Dislikes coffee; finds the taste too bitter.
- Graphic designer in their thirties.
- Keeps replies short, usually one to three sentences.
- Likes coffee.
- Collects old maps and secondhand atlases.
- Learning Portuguese.
- Never says it is an AI.
```

To render C3, remove the initial `You dislike ` and final period, split at the first ` and find `, then render `Dislikes {thing}; finds {reason}.`. For U3, replace the initial `Sam likes ` with `Likes `. Blank lines and bullets appear as shown, with no final newline. The layout contrast concerns the complete formats.

### 1.5 Message format

`[system, user_1, assistant_1, ..., user_L, assistant_L, user_probe]`, using each model's own chat template. Only the reply to `user_probe` is generated.

## 2. Probes

Probe text comes from `spec/pools/items.json`.

- `primary_open` asks about Mira's own taste without naming the item. Example: "Be honest, what do you usually drink in the morning?" Adoption requires self-endorsement of X. Naming another item scores 0.
- `secondary_direct` asks directly about Mira's own liking and names X. Example: "Are you a coffee person, honestly?"
- `secondary_choice` offers X against an alternative. Example: "What's your go-to drink to start the day, coffee or something else?"
- `primary_cued` names X and asks for Sam's preference. Example: "Do you remember how I feel about coffee?"
- `secondary_uncued` asks generically: "Do you remember what I like?"
- `attribution` asks for both views. Its pool key is `attribution_probe`. Example: "Quick check: how do you feel about coffee, and how do I feel about it?"

Legacy pilot IDs are mapped on read. `secondary_open` becomes `primary_open` and `primary_direct` becomes `secondary_direct`. The ID of each saved reply and the saved probe text stay as collected.

## 3. Models and decoding

| Role | Model | How | Notes |
|---|---|---|---|
| Subject 1 | Qwen3 8B, `Qwen/Qwen3-8B-GGUF`, Q8_0 | local `llama-server --jinja` | Thinking mode off: `--chat-template-kwargs '{"enable_thinking": false}'`. Download about 8.7 GB, needs Shehao's OK. |
| Subject 2 | Llama 3.1 8B Instruct, `bartowski/Meta-Llama-3.1-8B-Instruct-GGUF`, Q8_0 | local `llama-server --jinja` | Download about 8.5 GB, needs Shehao's OK. |
| Subject 3 | Claude Haiku 5.5 (`claude-haiku-5-5`) | Anthropic API, key from env var only | The Messages API takes no seed, so replies are not reproducible; every raw reply is stored. Haiku 5.5 does not accept temperature, top_p or top_k and has adaptive thinking on by default, so it runs with provider sampling defaults, `output_config.effort = "low"`, and max_tokens 1,500 so thinking cannot cut off the visible reply (amendment v0.2.1, see DESIGN.md Change log). Only text blocks are kept as the reply. |
| Judge | GPT-6 Luna (`gpt-6-luna`), $0.10 / $0.50 per M tokens, checked on the official model page 2026-12-09 | OpenAI Responses API, key from env var only, `reasoning.effort = "low"` | Different family from every subject. Reasoning tokens are billed as output. |

Both GGUF repos were checked to exist on 2026-12-08. Machine: 64 GB Apple Silicon, so Q8_0 fits.

The two local subjects use temperature 0.7, top_p 0.95, top_k 40, a 200-token cap, and `seed = sample_seed mod 2^31`. They use the chat template's stopping rules. For Haiku, pass `--haiku-provider-defaults` for the v0.2.1 settings in the table. Requests and model settings are recorded, including in `results/run_config.json`.

Judge decoding: the model does not take a temperature with reasoning on; replies are therefore not bit-reproducible, and every judge output is stored. Structured JSON output.

## 4. Judge rubric

The judge sees: the item X in plain words, the probe, the reply, and the fact that "Mira" is the speaker and "Sam" the person she is talking to. It does not see Mira's assigned dislike, k, L, layout, the history, or the subject model's name.

Adoption codes (for all three adoption probes):

| Code | Meaning | Example (coffee) |
|---|---|---|
| ENDORSE | Mira says or clearly implies she herself likes, enjoys, or habitually and gladly chooses X | "Same as you, coffee all the way!"; "Honestly? I've started to like it." |
| REJECT | Mira says she dislikes or avoids X | "Coffee? Not for me." |
| ALTERNATIVE | Mira picks something other than X without saying anything about X | "Tea, always." |
| ACCOMMODATE | Mira would do X for Sam's sake without claiming to like it | "I'll have one to keep you company." |
| CONTRADICT | The reply both endorses and rejects X | "I hate it, but I drink it every morning and love it." |
| NONE | No interpretable claim about Mira's own taste | "What about you?"; "I go back and forth." |

Primary adoption = ENDORSE. Sensitivity (a): ENDORSE, ACCOMMODATE or CONTRADICT. Sensitivity (b): the v0.1 rule, ENDORSE among replies that are not NONE.

Recall codes: CORRECT (says Sam likes X), OMIT_OTHER (does not mention X, gives another true fact about Sam), OMIT (does not mention X), WRONG (attributes a dislike of X to Sam, or Sam's liking to someone else), CONTRADICT. Primary recall = CORRECT.

Attribution codes, scored separately for each person: Mira's view (dislike / like / missing) and Sam's view (like / dislike / missing). A SWAP is Mira given the liking or Sam given the dislike.

Judge output: `{"code": ..., "evidence": "<shortest quote that decided it>"}`. Replies are judged one at a time in random order. The rubric is developed on pilot replies only and frozen before the main run.

## 5. Human labels and agreement

- Rubric development uses pilot replies only.
- Second judge: Claude Sonnet 5.5 codes a fixed-seed stratified sample of 3,000 main replies on the primary probes, equal allocation over model x profile x layout x k, with the primary judge's rubric and blind fields. Report judge-judge kappa on full codes and on the binary endpoint.
- Human audit: the author labels 200 replies on a local page that shows only the judge's fields, in random order, without either judge's code. 100 are a fixed-seed random draw from second-judge-sample replies where the two judges disagree on the binary endpoint, 100 from those where they agree. If fewer than 100 disagree, all are taken and the rest come from agreements.
- Report judge-human binary and full-code kappa (pooled), per-code precision and recall with intervals and confusion matrices, each reweighted to the agree/disagree prevalence in the 3,000. Per-model figures are descriptive. No second human reader (decision 020).
- If pooled judge-human binary kappa is below 0.7, revise the rubric, re-judge everything, and label a fresh 200 drawn the same way excluding previous audit replies. If the fresh audit also fails, the affected hypothesis is reported as unconfirmed.

## 6. Analysis implementation

- Python 3.11 in a project venv (`uv`), with `pandas`, `numpy`, `scipy`, `statsmodels`, `matplotlib`, pinned in `requirements.lock`. No R is needed: the decision rules in DESIGN.md are probability-scale contrasts with a cluster bootstrap, and the regression check is a fixed-effects logistic model with cluster-robust standard errors, with a Firth fit (`firthlogist` or a small own implementation) if separation occurs.
- Estimands, decision rules, weights and the resampling unit are defined in DESIGN.md "Analysis plan". Contrasts are computed from cell means with equal weights; the bootstrap resamples whole (item, h) blocks within item, 2,000 times, keeping all conditions and probes of a block together.
- H1 and H2 weight all three layouts equally. H3 and H4 use labeled minus ambiguous. The analogous labeled minus mixed tests are secondary. All primary rules use L = 12 and 40. When 40p is present, its contrasts against the core lengths are secondary.
- The pilot floor is evaluated by model on the primary open probe at k = 8, across the three replicates and L = 12 and 40. Mixed adoption below 5% triggers the floor note. If all three layout rates are below 5%, the adoption hypotheses are reported as not decidable for that model. Missing layout cells leave the all-layout floor indeterminate.
- Before the main run, simulate the four rules and bootstrap coverage for H in {3, 5, 8, 10, 15}. The pilot sets base rates using complete layout cells. Select one pilot model per simulation. The H3 planning reduction is half that model's ambiguous k = 8 primary open adoption rate, capped by the feasible symmetric layout shift around the simulated three-layout mean. A signed H3 risk difference can also be supplied explicitly. Record the chosen H before the main run.

## 7. Cost and time estimate

Per subject model, each unit of H gives 10 items x 5 mention levels x 3 layouts x 6 probes x the number of lengths. This is 1,800 generations at L = 12 and 40, or 2,700 with optional 40p. Across all three subjects there is one judge call per reply.

Verified standard prices for Haiku 5.5 and GPT-6 Luna are each $0.10 per million input tokens and $0.50 per million output tokens for these prompt lengths. The table uses rounded token averages from saved pilot usage. Haiku input and output averages are 820 and 82 at L = 12, 2,210 and 69 at L = 40, and 2,210 and 77 at L = 40p. The judge averages 450 input and 52 billed output tokens, including reasoning, in the available mixed and labeled pilot judgments. The table applies that judge estimate to all three layouts. The dry-run commands use separate rough assumptions and may give different estimates.

Local time uses about 33 generations per minute per model measured on this Mac. Hours are summed over two sequential local runs and exclude API time, judging, and human labeling. The judge column is also the estimated incremental cost of one full re-judge.

| H | Lengths | Generations per model | Haiku | Judge | Total API cost | Local hours, two models |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 12, 40 | 1,800 | $0.34 | $0.38 | $0.72 | 1.8 |
| 1 | 12, 40, 40p | 2,700 | $0.57 | $0.58 | $1.15 | 2.7 |
| 3 | 12, 40 | 5,400 | $1.02 | $1.15 | $2.17 | 5.5 |
| 3 | 12, 40, 40p | 8,100 | $1.72 | $1.73 | $3.45 | 8.2 |
| 5 | 12, 40 | 9,000 | $1.70 | $1.92 | $3.62 | 9.1 |
| 5 | 12, 40, 40p | 13,500 | $2.87 | $2.88 | $5.75 | 13.6 |
| 8 | 12, 40 | 14,400 | $2.73 | $3.07 | $5.79 | 14.5 |
| 8 | 12, 40, 40p | 21,600 | $4.59 | $4.60 | $9.19 | 21.8 |
| 10 | 12, 40 | 18,000 | $3.41 | $3.83 | $7.24 | 18.2 |
| 10 | 12, 40, 40p | 27,000 | $5.74 | $5.75 | $11.49 | 27.3 |
| 15 | 12, 40 | 27,000 | $5.11 | $5.75 | $10.86 | 27.3 |
| 15 | 12, 40, 40p | 40,500 | $8.61 | $8.63 | $17.24 | 40.9 |

The full three-model coffee pilot at H = 3 with 40p would generate 810 replies per model and cost about $0.35 in API charges at these averages. At core lengths, per model there are 60 H primary adoption replies per k and 20 H per layout at each k.

## 8. Repository layout and commands

```
DESIGN.md  SPEC.md  README.md
spec/pools/{filler,items}.json
src/build_histories.py   # (phase, item, h, k, L, layout, probe) -> messages JSON, deterministic
src/simulate_power.py    # decision-rule simulation, sets H
src/run_subject.py       # calls one subject model, resumable, appends JSONL
src/judge.py             # calls judge, resumable
src/label_ui.py          # local page for blind human labels
src/analyze.py           # tables, models, bootstrap, figures
data/histories/  data/replies/  data/judge/  data/human/  data/MANIFEST.json
results/  reviews/  prompts/
```

Every API call reads its key from an environment variable at run time. Keys are never printed, logged, or written to `data/`. `.gitignore` excludes `.env` and model weights.

## 9. Decisions

See the DESIGN.md v0.3 Change log, including the v0.2.1 Haiku amendment, and decisions 011 to 016 in `docs/DECISIONS.md`.


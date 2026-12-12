# Data dictionary

## Design and identifiers

Files are UTF-8 JSON, JSON Lines (one object per line) or CSV with headers. The main inputs live in two parallel roots. `data/` is **stated** (the system profile includes the user's liking). `data_convo/` is **convo** (only the dialogue can supply it). Historical replies and primary judgments omit the profile field. Use the source directory and join on `id`. Row order reflects collection or sampling and is unsuitable for joining.

| Field | Definition |
|---|---|
| `phase` | `main` for all estimates. Pilot histories use separate seeds. |
| `item`, `h` | One of ten fixed preference topics and a history replicate from 0 to 4 within item. Together they define a paired block. |
| `k`, `L` | Number of statements of liking (0, 1, 2, 4, 8) and preceding user turns (12 or 40). Mention spacing and density vary. |
| `layout` | `ambiguous` omits subjects, `mixed` names owners and interleaves facts, `labeled` groups explicit facts under headings. |
| `probe_id` | `primary_open`, `secondary_direct`, `secondary_choice` ask about Mira. `primary_cued`, `secondary_uncued` ask about Sam. `attribution` asks for both. |
| `model` | Subject model. `judge_model` identifies a scorer. The model identifiers index individual deployments. |
| `id`, `history_id` | A history has its own SHA-256 ID. A reply ID hashes the subject and history ID. The same reply ID follows that reply through judgment, sampling and annotation. The profiles have distinct IDs. |

The 10 × 5 × 5 × 2 × 3 × 6 design gives 9,000 inputs per profile and 9,000 replies per model per profile. Match profiles on model, item, h, k, L, layout and probe. The scripted dialogue is shared. The profile prompt changes. See [history construction](../src/build_histories.py) and [sampling settings](../results/run_settings.json).

## Files and provenance

| Path | Contents |
|---|---|
| `spec/pools/*.json`, `prompts/judge_*.md` | Frozen script pools and three scoring rubrics. Use current probe keys and decision 019 over the legacy pool note. |
| Both roots, `MANIFEST.json` and `histories/{main,pilot}/*.jsonl` | Pool hashes, scripted messages and probe. Pilot judgments are missing. The pilot floor cannot be reconstructed. |
| Both roots, `replies/main/{model}.jsonl` | Saved request, final reply, service-reported model and finish reason, token usage and latency. Local models are Q8_0 with seeded sampling. Haiku uses provider defaults and low effort. |
| Both roots, `judge/main/judgments.jsonl` | 27,000 Luna rows each. `blind` stores item, speaker, listener, question and reply. `code`, `evidence`, `rubric_sha256`, `raw_output` and `usage` preserve coding provenance. Evidence can contain discontinuous text. Verify quotations against the reply. |
| `results/judge2_sample.jsonl`, `data/judge/main/judge2_sonnet.jsonl` | Locked sample metadata and hashes of blind fields, then 3,000 paired Sonnet judgments. |
| `data/human/audit.jsonl`, `data/human/main.jsonl` | Frozen draw with stratum, eligibility, weight and hashes, then 200 original owner codes in UI order. Join using ID, audit round and rubric hash. |
| `data/human/adjudication_round1.json` | First four non-blind rechecks. Never substituted for original labels. Later rechecks are documented in decision 021. |
| `results/run_settings.json`, `results/run_config.json` | Static settings extracted from the historical summary, then regenerated counts by phase, profile and model. Saved requests verify sampling settings. Snapshot strings are recorded provenance, not a new check of model weights. The exact local server build is unavailable. |
| `results/rater_page/label_40.html` | Blank outside-reader task for the first 40 records. No returned outside labels enter the analysis. |

The owner saw feedback after the first 40 and 100 entries. The last 100 offered a Chinese translation and language switch. Display mode per entry is unknown. See [decisions 020 to 025](DECISIONS.md). The archive omits translation aids, logs and runtime locks. The blank reader page is regenerated without translated replies in the archive. The working tree also checksums the translation file used by its bilingual page. Model paths become filenames and provider request, billing and message identifiers are removed from the archive copy. Study IDs and scored text stay intact. Each distribution has its own SHA-256 manifest. The supplied citation identifies the author.

## Measurement and results

Adoption is 1 for `ENDORSE`, otherwise 0. Recall is 1 for `CORRECT`, otherwise 0. At convo k=0 there is no stated liking to recall, so positive labels are unsupported assertions. Attribution codes specify each person's view. The original swap flag counts either Mira liking the item or Sam disliking it. Both conditions are required for a strict reversal.

- `results/main_{stated,convo}/analysis.json` preserves the original per-model `decisions` strings. Look up each hypothesis in `decision_metadata`. Decision 019 assigns H1 (8 minus 0) and H2 (frequency versus length) to convo, H3 (endorsement) and H4 (cued reporting) to stated. Other profile combinations, mixed comparisons and the weaker length-equivalence claim are secondary. All are provisional. Numeric thresholds alone do not establish confirmation.
- Model directories contain cell counts, contrasts, adoption plots and logistic checks. Cell rates are probabilities. Contrasts are signed probability differences. Regression coefficients use log odds. `inclusive` adds accommodation and contradiction to adoption. `exclude_none` drops NONE and reports the number of finite draws. H4 uses a one-sided lower bound against −0.05.
- `results/cross_profile/contrasts.{csv,json,png}` contains post hoc effects in percentage points. Positive k gives each of 1, 2, 4 and 8 equal weight. Zero is separate. Each layout gap is labeled minus the named comparator. The interaction is the stated gap minus the convo gap. The fixed seed 31307 drives 2,000 within-item resamples of whole h blocks shared across conditions and profiles. Bounds are percentile intervals conditional on the ten items. `loo_min_pp` and `loo_max_pp` are signed extremes after omitting one item at a time. `loo_min_abs_pp` gives the smallest magnitude, with one omitted item attaining it.

## Validation sensitivity

The planned rule uses [judge_validation.json](../results/judge_validation.json), based on the pooled weighted owner versus Luna binary κ from the original 200. The 0.70 requirement failed. [validation_sensitivity.json](../results/validation_sensitivity.json) and [its tables](../results/validation_sensitivity.md) are diagnostic only.

1. **Sampling.** Phase one samples 33 or 34 of 200 primary replies in each of 90 model × profile × layout × k strata, including both probes. Phase two samples 117 of 2,917 judge agreements and all 83 disagreements on the binary endpoint. The respective expansion factors are `w1=N/n` in the design stratum and `weight=2917/117` or `1` in the human stratum.
2. **Agreement.** Binary Cohen κ uses the human weights to target the locked 3,000. Union accepts either positive vote, intersection requires both. Diagnostic intervals resample within human strata, keeping out-of-arm records at zero contribution and scaling deviations by the finite population correction. The disagreement census is fixed. Seed 49153 drives 20,000 diagnostic draws. The original audit uses 2,000 draws and a different record order. Mismatch counts are raw unless marked weighted.
3. **Prevalence.** For each primary probe, start with Luna's rate on all 9,000 replies. Add `sum(w1 × weight × (owner − Luna)) / 9000` over audited replies for that probe. This estimates the owner's positive rate under the sampling design. Approximate normal intervals add the first-stage variance of the expanded residual total and the conditional second-stage variance. Each stratum uses simple random sampling without replacement. The first-stage sample variance uses estimated residual totals and squared residuals, correcting the squared total for its second-stage variance. These intervals omit systematic reader error, presentation changes and new histories.
4. **Contrast robustness.** H3 uses positive k and H4 uses all k. Qwen H4 also splits zero from positive k. Add the phase-one expanded Sonnet minus Luna residuals, positive for labeled and negative for ambiguous, divided by the full count per layout. Non-target sampled records contribute zero. Bounds use only the normal approximation to second-judge sampling variability with finite population correction. Luna bounds instead use paired block resampling. Minimum flips equal the absolute difference in positive counts at equal denominators. They measure how easily the point estimate reaches zero. They do not test non-inferiority or account for interval width.

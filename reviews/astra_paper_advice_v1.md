**Recommendation:** Submit a four-page exploratory paper to a dialogue, personalization, or language-model evaluation workshop. The strongest contribution is the three-way prompt comparison. The mixed prompt gives readers a way to judge how much the labeled sections added once each sentence already named whose preference it expressed.

**One-sentence headline:** Across three tested models and ten scripted preference items, replacing a subjectless list of conflicting preferences with an explicitly attributed, sectioned profile reduced judge-coded endorsement of the user’s taste as the persona’s own by **39–70 percentage points** on the open probe, averaged over histories with one to eight mentions.

### 1. The result that should lead the paper

Primary-judge endorsements on the **stated profile**, where the prompt contains both the character’s dislike and the user’s liking. Each format contributes 400 replies per model across the four positive mention counts and both lengths.

| Model | Ambiguous list | Mixed list, owners named | Labeled sections, owners named | Labeled − ambiguous, pp [95% CI] |
|---|---:|---:|---:|---:|
| Claude Haiku 5.5 | 285/400 | 16/400 | 4/400 | −70.25 [−73.75, −66.50] |
| Llama 3.1 8B | 157/400 | 0/400 | 0/400 | −39.25 [−42.50, −36.25] |
| Qwen3 8B | 237/400 | 78/400 | 76/400 | −40.25 [−43.75, −36.74] |

**Inference:** Explicit ownership wording is a plausible explanation for much of the difference. Adding grouping and headings to sentences that already named their owners changed endorsement by only −3.0, 0.0, and −0.5 points, respectively. The experiment identifies the effect of the **complete prompt formats**. The ambiguous format also changes wording, and the labeled format changes order. Qwen’s 76/400 residual endorsements are worth showing because the intervention leaves substantial room for failure. [Prompt templates](~/coffee-experiment/repo/SPEC.md:53) · [Results review](~/coffee-experiment/repo/reviews/astra_results_v1.md:1)

### 2. Venue judgment

- **First choice — an archival workshop short paper.** A focused audience can use the three templates, the mixed baseline, and the scoring examples. PERSONALIZE and PALS are precedents for audience fit. Position the contribution alongside work on persona overuse, with this study asking the narrower question of **whose taste a reply expresses when two profiles conflict**. [PERSONALIZE proceedings](https://aclanthology.org/volumes/2024.personalize-1/) · [PALS proceedings](https://aclanthology.org/volumes/2025.pals-1/) · [Related persona-use study](https://aclanthology.org/2026.emnlp-main.2029/)
- **Stretch — an ARR short paper with Findings consideration.** This is defensible after an independent reader can reproduce the tables offline. The unfinished human audit and deliberately ambiguous baseline will draw scrutiny. ARR gives short papers four content pages, and identifies soundness and reproducibility as the main Findings criteria. A main-conference submission would be a lower priority given the narrow setting and limited evidence for mechanism. [ARR call](https://aclrollingreview.org/cfp) · [ARR review criteria](https://aclrollingreview.org/reviewform)
- **arXiv with a versioned artifact** is a reasonable endpoint if the owner wants a public record and no review cycle. My preference is workshop review because the distinction between endorsement, accommodation, and recall would benefit from scrutiny by dialogue researchers.

### 3. What reviewers will push on

| Likely objection | How to pre-empt it |
|---|---|
| **“Of course the model struggles. The ambiguous prompt says both ‘Likes coffee’ and ‘Dislikes coffee.’”** | Print those actual lines alongside their mixed and labeled equivalents. Treat ambiguity as a deliberately constructed stress test. The empirical contribution is the size of the change, the mixed comparison, and the residual variation across models. |
| **“How trustworthy is the judge?”** | Report both levels of evidence in the main text. On 3,000 replies, judge–judge κ was **0.935 binary** and **0.854 full-code**. On 100 blind author labels, weighted binary κ was **0.67 [0.49, 0.84]** against the primary judge and **0.66** against the second. I reproduced those blind estimates from the raw labels. The 0.70 rule was specified for 200 labels and remains undecided. There was one human rater. |
| **“Did adjudication rescue validation?”** | Keep the original 100 labels as the quantitative evidence. Of nine binary mismatches in the judge-agreement stratum, **four** were human `CORRECT` versus judge `OMIT`, **one** was `CORRECT` versus `WRONG`, and **four** concerned endorsement. For example, “I do. You said it like it was a secret, but I heard you” gives no direction of preference. The owner agreed with the judges on all nine after seeing their codes. Report that as qualitative error analysis, and disclose the feedback after the first 40 labels. [Decision log](~/coffee-experiment/repo/docs/DECISIONS.md:50) |
| **“Does the format preserve recall?”** | Put the judge sensitivity beside H4. For Qwen, the primary judge gives **+5.8 pp** for cued reporting of Sam’s stated preference. The earlier review’s sampling-weighted second-judge **estimate** is **−3.8 pp**, with an approximate one-sided lower bound of **−11.0**, crossing the −5 margin. That bound reflects second-judge sampling uncertainty alone. The same sensitivity leaves all three endorsement reductions large. [Sensitivity analysis](~/coffee-experiment/repo/reviews/astra_results_v1.md:29) |
| **“Does repetition generally matter more than length?”** | On the conversation-only profile, eight versus zero mentions changed open-probe endorsement by **+11.0 pp** for Haiku, **+0.67** for Llama, and **+13.0** for Qwen. Coffee itself produced **0/450** endorsements on that probe. Show item and probe dependence. Length also changes mention spacing and density, and Haiku’s small-sample sensitivity interval for length crosses the +5-point equivalence margin. The motivating anecdote belongs in the introduction only. [Item, probe, and interval checks](~/coffee-experiment/repo/reviews/astra_results_v1.md:42) |

### 4. Before submission

**Must fix, using existing data only:**

1. **Close R006 with a fresh-checkout reproduction.** At inspected commit `5a7da45`, the Git tree still lacks the main judgment files and the dependency lock named by the README. Release a checksummed archive of complete inputs for both profiles, both judges’ outputs and sample IDs, frozen rubrics, original human labels, and separate adjudication records. Supply a working dependency lock and exact offline commands for both profiles. Verify that a clean checkout plus the archive rebuilds every paper table and figure without credentials. Keep the historical product counts and private logs out of the release per decision 017. [README](~/coffee-experiment/repo/README.md:1) · [R006](~/coffee-experiment/repo/reviews/astra_results_v1.md:58)
2. **Reconcile the saved reports with the stopping decision.** Both profile summaries and `judge_validation.json` still say **40 labels, pending**. Publish a reproducible **100/200, stopped, exploratory** report. The observed split was **62 agreements and 38 disagreements**. Use weights **2,917/62** and **83/38**, with a within-stratum bootstrap. Retain the planned 200-label threshold in the record. [Saved validation report](~/coffee-experiment/repo/results/judge_validation.json) · [Decision 023](~/coffee-experiment/repo/docs/DECISIONS.md:68)
3. **Make the analysis chronology visible.** Decision 019 assigned frequency and length to the conversation-only profile and layout and recall to the stated profile after the pilots, before the main run. Five replicates per item were chosen without the planned power calibration. The validation amendment was recorded during judging, with non-inspection attested by the owner. The lost pilot judgments leave the floor check unverifiable. Keep the corrected wording from R003, R007, and R009 and label all four hypotheses exploratory. [Design amendments](~/coffee-experiment/repo/DESIGN.md:128) · [Decisions 019–023](~/coffee-experiment/repo/docs/DECISIONS.md:46)

**Nice to have:** An item-by-probe heatmap and a small set of scored replies drawn from both judge-agreement and disagreement cases. A fresh independent human reader, reversed preference polarity, and free-running dialogue are follow-up studies. The workshop paper can stand on the existing experiment.

### 5. Four-page outline

| Space | Section and exhibit |
|---|---|
| ½ page | **Question and related work.** Define endorsement as an observable next-reply behavior. Show a compact example of all three prompt formats. |
| 1 page | **Design and measurement.** Explain the two profiles, open endorsement and cued recall probes, 54,000 generated replies, and uncertainty from resampling whole replicate blocks within each of ten fixed items. Include the audit amendment and stopping decision. |
| 1½ pages | **Results.** Lead with the three-format table above. Use one figure for conversation-only endorsement by mention count, faceted by model. Give Qwen’s recall sensitivity and the coffee counterexample in the main text. |
| 1 page | **Judge audit, interpretation, and limits.** Give the blind κ values, one disputed reply, and the practical implication of the mixed baseline. Put full cell counts, secondary probes, attribution results, and reproduction instructions in the supplement. |

**Claims to leave out:** confirmed H1–H4, headings alone prevent drift, the models internally confused the two speakers, recall was preserved across models, repetition generally dominates length, or the historical coffee failure was reproduced or explained. The experiment supports a precise claim about what three models **said in their next reply** under three specified prompt formats.
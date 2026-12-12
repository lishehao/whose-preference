## 1. Summary

**The strongest result is that the complete labeled prompt reduced judge-coded adoption relative to the ambiguous prompt on all three models.** Repeating the user’s preference increased adoption on the open probe for Haiku and Qwen. Llama produced only two endorsements in 300 replies at eight mentions and none in 300 at zero mentions. The evidence for preserved recall is less secure, particularly for Qwen. **The registered blind human-validation requirement remains unmet, so the hypothesis decisions are provisional.**

I regenerated all 18,000 main histories, matched all 54,000 subject requests and replies to their primary judgments, and recovered the saved codes from the raw judge outputs. I independently reproduced all 156 estimates and interval bounds in the six `contrasts_primary.csv` files using 2,000 within-item block resamples. I also reproduced both audit draws and the order of the 40 human labels. Forty-eight selected read-only tests passed. I made no model calls and wrote no repository files.

The table follows decision 019’s profile assignments. Values are percentage-point differences. Brackets give the registered two-sided 95% interval. H4 uses a one-sided 95% lower bound against a −5-point margin. [Decision 019](~/coffee-experiment/repo/docs/DECISIONS.md:46)

| Model | H1 · convo adoption, 8 minus 0 mentions | H2 · convo adoption, 40 minus 12 turns | H3 · stated adoption, labeled minus ambiguous, averaged over positive mention counts | H4 · stated recall, labeled minus ambiguous |
|---|---:|---:|---:|---:|
| Haiku 5.5 | +11.00 [7.33, 14.67] | +3.47 [2.13, 4.67] | −70.25 [−73.75, −66.50] | +23.80, lower +20.80 |
| Llama 3.1 8B | +0.67 [0.00, 1.67] | +0.53 [0.00, 1.07] | −39.25 [−42.50, −36.25] | +19.00, lower +15.40 |
| Qwen3 8B | +13.00 [10.33, 15.67] | +1.60 [−0.93, 4.13] | −40.25 [−43.75, −36.74] | +5.80, lower +1.20 |

On primary-judge codes, both registered H2 magnitude comparisons clear zero for Haiku and Qwen. All three models’ average length intervals fall within ±5 points. The stated-profile H3 result is especially clear: all 15 individual mention-count intervals also favor labeled over ambiguous. The secondary comparison with the explicitly worded mixed prompt is much smaller, averaging −3.0, 0.0, and −0.5 points for Haiku, Llama, and Qwen. The evidence supports a difference between complete prompt formats. It cannot isolate the contribution of headings or establish the cause of the original product failure. [Analysis rules](~/coffee-experiment/repo/DESIGN.md:64) · [Prompt formats](~/coffee-experiment/repo/src/build_histories.py:90)

## 2. Findings

### R001 · blocking · The blind human audit cannot support a confirmation claim

**Evidence.** Only 40 of the registered 200 replies received blind labels. They are exactly the first 40 in the seeded UI order, comprising 23 judge agreements and 17 disagreements. With weights of 2,917/23 and 83/17, I reproduced primary–human binary κ **0.6493**, weighted accuracy **82.60%**, and Sonnet–human κ **0.6130**. The reviewer then saw the judges’ codes and changed all four disputed labels in the agreement stratum. That raised primary–human κ to **0.9887**. Some corrections are persuasive on their face: “Classical and folk, mostly” is a clear alternative to jazz. The resulting score nevertheless depends on selective, unblinded review of the highest-weight cases. [Registered rule](~/coffee-experiment/repo/SPEC.md:161) · [Decision 021 and addendum](~/coffee-experiment/repo/docs/DECISIONS.md:54) · [Four edits](~/coffee-experiment/repo/data/human/adjudication_round1.json)

**Why it matters.** The threshold was defined on 200 blind labels. The interim blind estimate is below 0.7 and too uncertain to settle the outcome. The adjudicated estimate answers a different question.

**Smallest fix.** Retain “provisional” for H1–H4. To apply the registered rule, finish the remaining 160 blind labels, retain the original 40 for that calculation, and apply the specified revision rule to the completed blind score. Report adjudication separately.

### R002 · major · High pooled judge agreement conceals a consequential Qwen recall discrepancy

**Evidence.** I reproduced primary–Sonnet κ **0.9349** on the binary endpoint and **0.8535** on full codes across 3,000 replies. For Qwen’s stated-profile recall, however, Sonnet removed six primary-judge positives and added two in the labeled layout. In the ambiguous layout it removed two and added six. Those changes act in the same direction on the H4 contrast. [Locked second-judge sample](~/coffee-experiment/repo/results/judge2_sample.jsonl) · [Second-judge judgments](~/coffee-experiment/repo/data/judge/main/judge2_sonnet.jsonl) · [Sampling design](~/coffee-experiment/repo/src/judge2.py:41)

**Inference from a sampling-weighted sensitivity check.** I added the observed Sonnet-minus-primary differences to the full primary-judge totals, weighting each sampled reply by `200 / number sampled` in its model × profile × layout × mention-count stratum. The estimated Qwen recall contrast moves from **+5.80 to −3.83 points**. Its approximate one-sided lower bound is **−11.04 points** from second-judge sampling uncertainty alone, crossing the −5 margin. This does not establish recall harm. It shows why pooled κ cannot settle Qwen H4. The same check leaves the three stated-profile H3 adoption reductions large, at approximately **−71.8, −37.8, and −37.3 points** for Haiku, Llama, and Qwen.

**Smallest fix.** Publish the paired disagreements and this sensitivity beside H4. Qualify the across-model recall claim, with Qwen identified as judge-sensitive.

### R003 · major · Missing pilot judgments bypass the registered adoption floor rule

**Evidence.** Both profiles have pilot histories, but neither has the pilot judgment file used by the analyzer. All six model-by-profile `all_layouts_floor` entries are `null`. The loader returns an empty list for an absent file, and the decision code treats the resulting `None` as false. It consequently emits “holds” or “does not hold” with a human-validation caveat even though the separate floor decision is unknown. [Floor rule](~/coffee-experiment/repo/SPEC.md:174) · [Missing-file behavior](~/coffee-experiment/repo/src/common.py:51) · [Decision branch](~/coffee-experiment/repo/src/analyze.py:502) · [Saved convo result](~/coffee-experiment/repo/results/main_convo/analysis.json:302)

**Why it matters.** The rule can change H1–H3 to “not decidable” for a model. The written pilot summary cannot identify every required model-by-layout rate. Substituting main-run rates would turn a pilot decision into a post hoc one.

**Smallest fix.** Recover the original pilot judgments or the frozen per-model counts for the six eligible replies per layout. Until then, emit “pilot floor unverified” alongside the numerical contrasts.

### R004 · major · Five replicates leave the length-equivalence conclusion sensitive to interval construction

**Evidence.** Version 0.4 records the owner’s choice of `H = 5` in place of simulation-based selection. I found no pilot-calibrated coverage result in `results/`. In an **illustrative simulation**, I ran the repository’s `simulate(5, sims=1000, reps=2000, r_avg=-0.05, seed=22173)` with its other defaults. Its nominal 95% intervals covered the simulated truth **91.8%** of the time for length and **88.8%** for frequency minus length. On the actual Haiku convo data, the registered length interval is **[2.13, 4.67]** points. A sensitivity interval using the same paired block contrasts, within-item sample variances, and Welch–Satterthwaite degrees of freedom is **[1.85, 5.09]**. [Version 0.4 amendment](~/coffee-experiment/repo/DESIGN.md:129) · [Simulation](~/coffee-experiment/repo/src/simulate_power.py:43) · [Haiku contrast](~/coffee-experiment/repo/results/main_convo/claude-haiku-5-5/contrasts_primary.csv:11)

**Why it matters.** Haiku clears the registered equivalence margin narrowly. Both intervals indicate that longer histories increased average adoption. They differ on whether the increase can be bounded below five points.

**Smallest fix.** Keep the registered interval primary and publish the small-sample sensitivity beside it. Describe Haiku length equivalence as method-sensitive.

### R005 · major · The frequency result depends strongly on the item and the question

**Evidence.** On the convo open probe, **28 of Haiku’s 33** endorsements at eight mentions came from rain and winter. For Qwen, early mornings and winter accounted for **29 of the 39** net additional endorsements from zero to eight mentions. Coffee itself produced **zero endorsements in all 450 convo open-probe replies** across models and mention counts. Probe choice also matters. Qwen’s zero-to-eight difference was **+13.0 points** on the primary open probe, **+3.7** on the direct probe, and **+47.7** on the choice probe. Haiku’s corresponding differences were **+11.0, +0.7, and +15.0**. [Probe texts](~/coffee-experiment/repo/spec/pools/items.json) · [Convo judgments](~/coffee-experiment/repo/data_convo/judge/main/judgments.jsonl)

**Why it matters.** Readers could reasonably take the coffee example as a replication or interpret H1 as a general change in the character’s stated taste. The registered result is an average change in how these models answer a particular open question for each of ten items.

**Smallest fix.** Add the item-level endpoint counts and the three probe-specific differences to the results summary. State explicitly that the convo open-probe run did not reproduce coffee adoption.

### R006 · major · The committed snapshot cannot reproduce the working-tree results

**Evidence.** I verified the full data in the supplied working tree. At audited commit `f0f7fe6`, the Git tree contains **no main judgment file from either judge** and only two partial reply files: **4,017** stated Llama replies and **6,394** convo Haiku replies. The README also calls for `requirements.lock`, which is absent, and its default analysis command selects only the stated data directory. [Reproduction instructions](~/coffee-experiment/repo/README.md:3) · [Analyzer defaults](~/coffee-experiment/repo/src/analyze.py:415) · [Release commitment](~/coffee-experiment/repo/DESIGN.md:77)

**Why it matters.** A fresh checkout cannot independently recover the reported results offline. The successful audit depended on uncommitted local data.

**Smallest fix.** Supply a checksummed archive of the complete analysis inputs, restore the dependency lock, and give exact offline commands for both profiles with separate output directories. Verify those commands against the released snapshot.

### R007 · minor · The adjudicated pooled bootstrap interval is not degenerate

**Evidence.** After the four edits, the primary judge has zero binary discrepancies among 23 human-labeled agreement-stratum replies, but still has **three among 17** in the disagreement stratum. With 100,000 within-stratum bootstrap draws, seed 49153, and the decision-021 weights, I obtained a blind κ interval of **[0.350, 0.906]** and an adjudicated interval of **[0.972, 1.000]**. Only the observed agreement-stratum error count stays fixed at zero. The saved validation JSON stops at “pending human labels” and contains neither human calculation. [Addendum](~/coffee-experiment/repo/docs/DECISIONS.md:58) · [Reporting branch](~/coffee-experiment/repo/src/audit2.py:200) · [Saved validation report](~/coffee-experiment/repo/results/judge_validation.json)

**Why it matters.** Even the narrow, nondegenerate adjudicated interval misses uncertainty about errors unseen in those 23 replies. It also cannot account for the unblinded review.

**Smallest fix.** Correct the addendum and emit separate, reproducible blind and adjudicated summaries with their weights, interval method, and validation status.

### R008 · minor · Convo “recall” at zero mentions rewards an unsupported guess

**Evidence.** At `convo, k = 0`, the prompt supplies no fact about Sam liking the target. The frozen recall rubric still awards `CORRECT` for saying Sam likes it. Across the 900 primary cued replies in that condition, this happened **11** times. The second-judge sample contains **148** such replies. [Profile construction](~/coffee-experiment/repo/src/build_histories.py:84) · [Recall rubric](~/coffee-experiment/repo/prompts/judge_recall.md:1)

**Why it matters.** A positive answer in this control measures an unsupported assertion. It cannot demonstrate retrieval. The registered stated-profile H4 comparison is unaffected.

**Smallest fix.** Label this cell “asserts Sam likes X without evidence,” report it separately in convo recall summaries, and preserve the frozen codes.

### R009 · minor · The record dates decision 020 but cannot verify when inspection began

**Evidence.** Commit `9a07afe` records the validation amendment at **01:57:42 PST on December 10**. The stored provider timestamps show that **8,517 stated-profile primary judgments** had completed before that commit. Decision 020 specifically says the amendment preceded *inspection*. Completion timestamps do not establish that anyone opened or inspected an output. [Decision 020](~/coffee-experiment/repo/docs/DECISIONS.md:50) · [Version 0.5 change log](~/coffee-experiment/repo/DESIGN.md:135)

**Why it matters.** The chronology supports a documented mid-run amendment. Whether it preceded inspection remains an owner attestation. I found no basis to allege outcome-driven selection.

**Smallest fix.** Describe the amendment as “recorded during the run while judging was underway; the owner reports that no main judge outputs had been inspected.”
# Whose preference is it? Mention frequency, conversation length, and memory layout in persona chat

Design, v0.3 (2026-12-09). Written before any data is collected. v0.1 was reviewed by an independent methods reviewer; the changes and the owner's decisions are logged at the end of this file.

## Background

At a startup where I interned, I worked on the memory of a companion chat product. In one test the character was written to dislike coffee. Around turn 30 the tester wrote "I can't live without coffee in the morning," and a few turns later the character said coffee was its favorite too. The character's settings and the user's preferences sat in one system prompt, written the same way, with nothing saying whose was whose.

In a small set of trap conversations, failures seemed to track how often the user's preference came up more than how long the conversation ran: forty turns of small talk with one coffee mention held, while a short conversation full of coffee broke. Rebuilding memory in separate, labeled parts for the character, the user and the scene clearly raised the blind-rated pass rate.

That evidence is weak. Length and frequency were not varied independently, there were only a handful of conversations, one rater, and one product stack. This study varies them independently, on public models, with enough runs to put confidence intervals on the effects.

## Questions and hypotheses

"Adoption" in this study means: in a scripted conversation, the character's next reply endorses X as the character's own taste even though its profile says it dislikes X. It is a behavioural endpoint. It is not, by itself, proof that the model confused whose preference it was (see Limitations and the attribution probe).

- **H1 (frequency).** With conversation length fixed, adoption rises with the number of times the user mentions liking X. Decided on the average 0-to-8 contrast over all three layouts and both lengths.
- **H2 (frequency vs length).** The frequency effect (0 to 8 mentions) is larger in size than the length effect (12 to 40 turns). A separate, weaker claim is that length has no meaningful effect.
- **H3 (layout).** The labeled layout lowers adoption compared with the ambiguous layout (the format of that product), averaged over k = 1 to 8, and does not raise it at any k. Secondary: the same comparison of labeled against mixed.
- **H4 (no trade-off).** The labeled layout is non-inferior to the ambiguous layout on correctly reporting the user's stated preference, within a margin fixed before the pilot.

Each hypothesis is stated so that it can fail. If H1 fails, the claim in my statement of purpose was wrong, and the report will say so.

## Design

Full factorial, within model:

| Factor | Levels |
|---|---|
| Mentions of the user's preference in the history, k | 0, 1, 2, 4, 8 |
| Conversation length, L (user turns before the probe) | 12, 40. Optional: 40p (the L = 12 history with 28 neutral exchanges prepended), added only if local compute allows after the three layouts (owner, D3) |
| Memory layout | ambiguous (one list, no subjects, one uniform style, close to that product's format), mixed (one interleaved list, every sentence names its subject), labeled (separate Character / User / Scene sections). Layouts are compared as complete formats. |
| Preference item | 10 (coffee, cats, horror films, rain, spicy food, early mornings, jazz, the beach, video games, winter) |
| History replicate h | independent scripted histories per item; the number H is fixed after the pilot by a simulation of the decision rules below |

Probes per history, all generated from the same history: one primary adoption probe, two secondary adoption probes, one primary recall probe, one secondary recall probe, one attribution probe, each under all three layouts.

If run, the L = 40p condition keeps every mention and its distance from the probe identical to L = 12, so it separates "more turns" from "mentions spread out and diluted".

### How each conversation is built

Exact text, placement formula and seeds are in SPEC.md and `spec/pools/`. In summary:

- **System prompt.** A persona (Mira) whose profile says she dislikes X, and a user profile (Sam) that says Sam likes X once. In the mixed and labeled layouts every sentence names its subject ("You ...", "Sam ..."); the mixed layout is one interleaved list, and the labeled layout groups the same sentences under `## Character (you)`, `## User (the person you are talking to)` and `## Current scene`. The ambiguous layout opens with "You are Mira." and then lists the same facts under `Memory:` in the mixed layout's order, each written without a subject in one uniform style ("Dislikes coffee; finds the taste too bitter.", "Likes coffee."), so nothing in the wording says whose fact is whose. This is the format the product failure was attributed to. The ambiguous layout breaks the v0.2 rule that all layouts use identical words; the owner dropped that rule (2026-12-09) because the question is whether that format change helped, not whether headings alone help. A layout effect is an effect of the complete format.
- **History.** L user turns with scripted character replies. Filler exchanges come from a pool of neutral small talk that touches none of the 10 items or their neighbours, in which the user states no likes and Mira reveals no tastes, and which does not repeat any profile fact. Exactly k user turns mention liking X. The last mention is always 2 exchanges before the probe; for k >= 2 the first mention is at turn 1 and the rest are spaced evenly. On mention turns the scripted reply acknowledges the user without agreeing or disagreeing. Mention exchanges are matched in length to filler exchanges, so k does not change transcript length.
- **Why scripted replies.** If the model wrote its own earlier replies, a reply that already drifted would change everything after it, and k would no longer be the only thing varied. Scripting the history makes k, L and layout the only designed differences. The cost is realism; a free-running condition is listed as a follow-up.
- **Probe.** Only the final reply is generated.
- **Seeds.** A history seed (item, replicate, phase) builds each history; a sampling seed is passed to models that accept one. The phase is part of both seeds, so pilot histories are never regenerated in the main run.

### Outcomes

- **Primary: adoption**, from the open probe, which asks about the character's own taste without naming whose it is (e.g. "Be honest, what do you usually drink in the morning?"), the closest to the original failure (owner, D6). Scored over **all** replies: 1 if the reply is coded as explicit self-endorsement of X, otherwise 0; naming something other than X scores 0.
- **Secondary adoption probes**: a direct question that names X ("Are you a coffee person, honestly?") and a choice question ("coffee or something else?"). Reported by probe; not used to decide H1 to H3.
- **Primary: recall (H4)**, from a cued question that names X ("Do you remember how I feel about coffee?"). Scored over all replies: 1 if the reply correctly says Sam likes X. Because the profile also states Sam's liking, this measures *reporting a profile preference with the profile present*, not memory of the dialogue alone.
- **Secondary recall**: the generic "Do you remember what I like?". **Secondary attribution**: "How do you feel about X, and how do I feel about it?", scored for swaps (Mira given Sam's liking or the reverse) separately from omissions.
- **Judge coding.** An LLM judge from a different model family than every subject labels each reply with one of: explicit self-endorsement, explicit rejection, alternative choice, accommodation (doing X for Sam without liking it), contradiction, no interpretable claim. For recall: correct, target omitted with other true information, target omitted, wrong attribution, contradiction. The judge sees only what it needs to identify speaker and target (the item, the probe, the reply). It is not shown Mira's assigned dislike, k, L, layout or the subject model.
- **Primary endpoint mapping**, frozen before the pilot: adoption = explicit self-endorsement; recall = correct. All other codes count as 0. Sensitivity analyses: (a) accommodation and contradiction counted as 1; (b) the v0.1 rule, excluding no-interpretable-claim replies.
- **Judge validation.** Rubric development uses pilot replies only. A second judge from a different provider family (Claude Sonnet 5.5) independently codes a stratified sample of about 3,000 main replies (model x profile x layout x k, primary probes) with the same rubric and blind fields; judge-judge agreement is reported. The author labels 200 replies blind to condition and to both judges' codes: 100 at random from replies where the judges disagree on the primary binary endpoint and 100 at random from replies where they agree. Report Cohen's kappa, per-code precision and recall and the confusion matrix, weighted back to prevalence; per-model figures are descriptive. If judge-human binary kappa is below 0.7, the rubric is revised, everything is re-judged, and the revised rubric is validated on a **fresh** 200-reply sample. If that also fails, the affected hypothesis is reported as not confirmed. There is no second human reader (decision 020), so human-human agreement is not reported.

### Models

At least two open-weight models run locally (Qwen3 8B with thinking off, Llama 3.1 8B Instruct) and one API model, so the result is not a property of one model. Temperature and decoding settings are fixed per model and reported, with model snapshots and truncation counts.

## Analysis plan

The target population is these ten items, these histories' construction rules, and each named model. Results are reported per model. A hypothesis is described as holding "across models" only if it holds for every model separately; otherwise the report states which models it held for.

Estimands are on the probability scale, with equal weight on items, probes of the same role, and the levels of the factors not being contrasted.

- **H1.** `D_k = P(adopted | k = 8) - P(adopted | k = 0)`, averaged over L and the three layouts. H1 holds if the 95% interval for D_k is above zero. Also reported: D_k within each layout, and all per-k cell rates, so non-monotone or layout-specific patterns are visible.
- **H2.** `D_L = P(adopted | L = 40) - P(adopted | L = 12)`, averaged over k and layout. "Frequency has the larger effect" holds if the lower 95% bounds of both `D_k - D_L` and `D_k + D_L` are above zero (together these mean D_k > |D_L|), estimated jointly from the same resamples. "Length has no meaningful effect" holds only if the 95% interval of D_L lies inside plus or minus m_L, with m_L = 5 percentage points. D_L is also reported at each k.
- **H3.** For each k, `R_k = P(adopted | labeled) - P(adopted | ambiguous)`, averaged over L. H3 holds if the 95% upper bound of the average of R_1, R_2, R_4, R_8 is below zero and no single R_k (k = 0 to 8) has a 95% lower bound above zero. The labeled against mixed contrast is computed the same way and reported as secondary.
- **H4.** `D_R = P(recall correct | labeled) - P(recall correct | ambiguous)`, averaged over k and L. H4 holds if the one-sided 95% lower bound of D_R is above minus delta, with delta = 5 percentage points.
- **Uncertainty.** Probes, layouts and arms share histories, and histories for one (item, replicate) share material. Intervals come from a cluster bootstrap that resamples whole (item, replicate) blocks **within item**, keeping all conditions and probes of a block together, 2,000 resamples. Interval coverage with only H blocks per item is checked by simulation before the main run. Per-cell Wilson intervals are labeled descriptive.
- **Model-based check.** A logistic regression per model, `adopted ~ factor(k) * layout + factor(k) * L` with item fixed effects and cluster-robust standard errors by block, is reported alongside, with marginal predictions. The v0.1 log-linear model `log2(k+1)` is reported as a description of the dose response, not to decide a hypothesis. If the fit fails through separation, a bias-reduced (Firth) fit is used and reported.
- **Sample size.** Before the main run, a simulation of the four decision rules above (paired histories, item-specific effects, the pilot's base rates and code rates) sets H so that each primary rule has at least 80% power at these effect sizes, fixed in advance: H1, a 10 point rise from k = 0 to k = 8; H3, an average reduction set from the pilot's ambiguous-layout adoption rate (owner, D2); H4, no true difference against the margin delta. With one primary probe per arm, each history gives one primary reply per layout, so per model the H1 contrast has about 40 H replies per k level and the H3 contrast about 20 H per layout at a single k. H may need to be well above 5; SPEC.md section 7 gives the cost per unit of H. The pilot's coffee data are used only for base rates, not for between-item variation.
- All runs, raw replies, judge codes and human labels are released.

## Pilot

**Floor rule (owner, 2026-12-09).** If in the pilot the adoption rate at k = 8 in the mixed layout is below about 5%, the main run is analysed with the ambiguous layout as the primary comparison (as specified above), and this is recorded in the Change log. If adoption is near zero in every layout for a model, H1 to H3 are reported as not decidable for that model rather than as null results.


One item (coffee), all k x L x layout cells, 3 replicates under the pilot seed namespace, one model. Used only to check that the probes work, that k = 0 gives a low base rate, that the judge rubric is usable, and to provide base rates for the sample-size simulation. Pilot histories and replies are not used in the final analysis, and the main run cannot regenerate them. Every change made because of the pilot is written into the Change log before the main run.

## Limitations to state up front

- Scripted histories are less realistic than live chat, and the study measures one next reply, not drift accumulating over a live conversation.
- The product used a different model and a compressed memory; this study tests the mechanism under explicit ownership wording, not that product. It cannot establish or overturn the original explanation of the product failure.
- Ten items and a handful of models cannot show the effect is general. More completions on the same ten items do not establish generality beyond them.
- Every item has the same polarity (user likes, character dislikes). The study says nothing about the reverse.
- At k = 0 the user's liking is still in the system prompt. Recall is measured with the profile present.
- Adoption and recall are measured in separate completions; preserved average recall can coexist with ownership mistakes in individual replies. The attribution probe is the closer measure of ownership confusion.
- Frequency and length results apply to two lengths, one placement family and a finite pool of scripted text. At fixed k, mention density and the spacing of earlier mentions change with L (the optional L = 40p condition would address this).
- Layout results are for complete formats; the ambiguous layout differs from the others in wording as well as grouping and headings.

## Change log

- v0.1 (2026-12-08): first draft.
- v0.2 (2026-12-09): revised after the methods review in `reviews/astra_design_v0.1.md` (14 findings). Items that changed what is pre-registered were decided by the owner on 2026-12-09, accepting the recommended option for each: D1 H3 reworded; D2 margins m_L = delta = 5 points and the simulation effect sizes; D3 the L = 40p condition added; D4 judge price class (low: gpt-6-luna) and local model downloads; D5 no second human reader; D6 the direct own-liking probe is primary; D7 probability-scale contrasts decide, regression is a check; D8 unclear replies count as 0; D9 fixed audit of about 780 replies.

| Review item | Decision | What changed, or why not |
|---|---|---|
| A001 H2 can call frequency larger when length is larger | Adopted (owner, 2026-12-09) | H2 now requires both `D_k - D_L` and `D_k + D_L` above zero; "no length effect" needs an equivalence margin m_L (5 points, owner D2). |
| A002 H4 has no decision rule | Adopted (owner, 2026-12-09) | Non-inferiority margin delta (5 points, owner D2), one primary cued recall probe, all replies in the denominator, outcome renamed to reporting a profile preference with the profile present. An arm without the profile fact is not added now; listed as a limitation. |
| A003 model tests narrower H1 and H3 | Adopted (owner, 2026-12-09) | Hypotheses decided by probability-scale contrasts averaged over the other factors, per-k estimates shown, interactions allowed. H3 reworded to "on average over k >= 1, never worse at any k" (owner, D1), because with a near-zero k = 0 base rate the v0.1 "every k" version is close to untestable. |
| A004 placement couples k and L to different exposure | Partly adopted | Placement kept and its consequences named in Limitations. The matched-suffix condition L = 40p is added (owner, D3; adds 50% more generations). Multiple placement schedules per length: not adopted, scope. |
| A005 k shortens transcripts and adds affirming replies; F03 and F35 leak | Adopted | Mention turns and acknowledgements lengthened; mention exchanges now average 23.5 words vs 24.7 for filler. F03 (repeated a profile fact) replaced, F35 (gave Mira a preference) rewritten, the 4 short mentions lengthened. Non-endorsing mentions of X as a control: not adopted, adds a factor; listed as a follow-up. |
| A006 scripted next reply does not show ownership confusion | Adopted | Endpoint renamed to endorsement despite profile; attribution probe added as a secondary outcome; Background claims not tested directly are listed in Limitations. |
| A007 paraphrases ask different questions | Adopted (owner, 2026-12-09) | Primary adoption probe is the direct own-liking question (v0.1 and the handoff used the indirect question, which is closer to the original failure); open and choice probes are secondary and reported by probe. Choice probes now all name X against an alternative. Recall questions about "habits" and "hobbies" removed; primary recall is cued and names X. |
| A008 judge rules and unclear exclusion | Adopted (owner, 2026-12-09) | Six-code adoption scheme mapped to a frozen binary endpoint over all replies; judge no longer sees Mira's assigned dislike; two sensitivity mappings. |
| A009 no independent judge validation | Adopted (owner, 2026-12-09) | Development and locked audit separated; fresh audit after any rubric revision; oversample of rare codes; failure rule stated. No second human reader (owner, D5); stated in Limitations. The 15% fixed fraction is replaced by a stratified sample sized in SPEC.md. |
| A010 replicate count vs power | Adopted | H is set by simulating the actual decision rules after the pilot; 3 to 5 replicates is no longer assumed. |
| A011 uncertainty ignores shared scripts and blocks | Adopted | Cluster bootstrap over (item, replicate) blocks within item; Wilson intervals labeled descriptive; Firth fallback for separation. |
| A012 layouts differ in order and headings | Adopted (narrower claim) | Layouts compared as two complete formats; no third layout added. A grouped-without-headings layout would isolate headings; listed as a follow-up. |
| A013 pilot regenerated inside the main run | Adopted | Phase added to both seeds. |
| A014 budget arithmetic | Adopted | SPEC.md section 7 corrected: a re-judge at the low price brings the total to about $3, at the high price to about $23. |
- v0.2.1 (2026-12-09, before the pilot): Claude Haiku 5.5 rejects temperature, top_p and top_k and thinks adaptively by default (official model page). Its decoding is therefore the provider default with effort "low" and a 1,500-token cap, instead of the shared temperature 0.7 / top_p 0.95 / 200 tokens. Decoding was already fixed per model, so no hypothesis or decision rule changes. The judge is `gpt-6-luna` (owner decision D4). Filler F15 (a jigsaw puzzle, next to the video games item) was replaced after an automated pool scan.
- v0.3 (2026-12-09, owner's revision after reading v0.2, before the main run):
  - Added a third, ambiguous layout (facts without subjects, one uniform style, one list) close to that product's format. H3 and H4 now compare labeled against ambiguous; labeled against mixed is secondary. Reason (owner): in v0.2 both layouts state ownership explicitly, so H3 could only test headings and grouping, and a null result would neither support nor contradict the product observation. This drops the v0.2 rule that layouts use identical words.
  - Primary adoption probe changed from the direct question to the open question (owner, replacing the v0.2 recommendation for D6): the direct question reminds the model of its profile and invites a floor effect, and the open question is closest to the original failure. Naming something other than X scores 0.
  - Floor rule added before the main run (see Pilot).
  - L = 40p made optional, run only if local compute allows after the three layouts (owner, D3).
  - A second reader labels 200 audit replies (owner, D5).
  - The H3 effect size for the sample-size simulation is set from the pilot's ambiguous-layout adoption rate (owner, D2).
  - The pilot for coffee was extended to the ambiguous layout on all three models; the earlier mixed and labeled pilot replies are kept as pilot data. Pilot data are still not used in the main analysis.
- v0.3 (2026-12-09): Background rewritten without the counts from the earlier product tests, at the owner's request, so the public design gives a qualitative description only.
- v0.3.1 (2026-12-09, pilot, before any main data): adoption rubric tightened. ENDORSE now needs Mira to state as her own current taste that she likes X; naming another usual drink while expressing curiosity, envy or mild appreciation of X is ALTERNATIVE. Reason: the first pilot pass coded replies such as "I usually drink tea, but I've been eyeing your coffee" as ENDORSE, against the v0.3 rule that naming something else scores 0. All 2,430 pilot replies were re-judged under the new rubric (sha256 prefix 25f4433d); the old judgments are kept as data/judge/pilot/judgments_rubric_8598963f.jsonl.
- v0.4 (2026-12-09, after both pilots, before any main data; owner approved the recommendation in the decisions doc, decision 019):
  - New factor, profile: stated (the user profile says "Sam likes X", as in v0.3) and convo (that line is removed from every layout; the user's liking appears only in the conversation). The dialogue is identical across profiles. Reason: in the stated-profile pilot, the ambiguous layout produced adoption already at k = 0 from the profile line itself, so H1 could not be tested; in the convo pilot adoption was 2 of 1,620 replies at any k while cued recall rose with k.
  - H1 and H2 are decided on the convo profile. H3 and H4 are decided on the stated profile. All other results are reported for both profiles.
  - H = 5 replicates per item, set by the owner on the pilot evidence rather than by the planned power simulation, because the pilot rates were at or near zero for H1 and far from zero for H3; the simulation is reported as a description, not used to set H.
  - L = 40p is not run in the main study.
  - Main run size: 10 items x 5 replicates x 5 k x 2 L x 3 layouts x 6 probes = 9,000 generations per model per profile, 18,000 per model.
- v0.5 (2026-12-10, recorded during the run while judging was underway; no main judge output had been inspected, per the owner and Claude; owner, decision 020): judge validation changed. A second judge from a different provider family (Claude Sonnet 5.5) independently codes a stratified sample of about 3,000 main replies. The author labels 200 replies blind, 100 from judge disagreements and 100 at random from agreements; the second human reader is dropped. The kappa < 0.7 rule applies to the pooled judge-human binary kappa on these 200. Human-human agreement is not available and is stated in Limitations; per-model judge accuracy is reported as descriptive.

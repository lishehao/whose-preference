# Decisions

## 001 to 009 (2026-12-09): DESIGN v0.2 pending items

Superseded in part by 011 to 016 below, after the owner's detailed revision the same evening.

Source: the owner's reply "没问题 可以开始" to the decision list in the doc "Memory · 待你拍板", accepting the recommended option for each item. Background: methods review `reviews/astra_design_v0.1.md`.

| # | Decision | Reason | How to roll back |
|---|---|---|---|
| 001 (D1) | H3: labeled lowers adoption on average over k = 1 to 8, and is not worse at any k | k = 0 base rate is near zero, so "lower at every k" is close to untestable | Restore v0.1 H3 text; rule becomes all five upper bounds below zero |
| 002 (D2) | m_L = delta = 5 points; simulation effect sizes H1 +10 points (k 0 to 8), H3 -5 points average | Fixes "no length effect" and H4 non-inferiority rules before data | Change margins before the main run only |
| 003 (D3) | Add L = 40p (L = 12 history with 28 neutral exchanges prepended) | Separates turn count from dilution of mentions | Drop the condition; 50% fewer generations |
| 004 (D4) | Judge `gpt-6-luna` ($0.10 / $0.50); download Qwen3 8B and Llama 3.1 8B Q8_0 GGUF | Keeps total cost under $10 even with a re-judge | Switch judge before the main run; re-judge all |
| 005 (D5) | One human rater, no second reader | Cost of a second person | Add a 200-reply second-reader subset |
| 006 (D6) | Primary adoption probe is the direct own-liking question | Cleanest coding, most power | Promote the open probe; recompute power |
| 007 (D7) | Probability-scale contrasts with block bootstrap decide H1 to H4; regression is a check | v0.1 coefficients tested narrower claims | Report v0.1 coefficients as primary |
| 008 (D8) | Unclear replies count as 0 | Excluding them creates spurious differences | v0.1 rule kept as a sensitivity analysis |
| 009 (D9) | Fixed stratified audit of about 780 replies plus rare-code oversample, instead of 15% | Half the work, every stratum covered | Return to a 15% sample |

## 010 (2026-12-09): HANDOFF.md stays out of the public repo

It is a task note that mentions a past product. Kept locally, untracked.

## 011 to 016 (2026-12-09): owner's revision, DESIGN v0.3

Source: the owner's message in the project chat, 2026-12-09 07:32 UTC ("我认为最大的问题：现在的「混合布局」测不到你文书里说的那件事。").

| # | Decision | Reason (owner) | How to roll back |
|---|---|---|---|
| 011 | Add an ambiguous layout; H3 and H4 compare labeled vs ambiguous, labeled vs mixed is secondary | v0.2 mixed layout states ownership explicitly, so it cannot test the product failure | Drop the layout; H3 back to labeled vs mixed |
| 012 | Primary adoption probe is the open question (replaces 006) | Direct question reminds the model of its profile, invites a floor effect; open question is closest to the original failure | Promote the direct probe back |
| 013 | Floor rule: if pilot adoption at k = 8 in mixed is below about 5%, ambiguous layout is the primary comparison | Avoid four undecidable hypotheses | Remove the rule before the main run |
| 014 | L = 40p optional, after the three layouts (replaces 003) | Ambiguous layout has higher priority for compute | Re-add 40p |
| 015 | Second reader labels 200 audit replies (replaces 005) | Much more credible judge validation | Drop the second reader |
| 016 | H3 simulation effect size set from the pilot's ambiguous-layout rate (amends 002) | Base rate unknown before the pilot | Use a fixed 5 points |

## 017 (2026-12-09): no internal product numbers in the public repo

Source: owner, first "没有保密" (no confidentiality agreement), then "不过还是别放公开吧" (still, don't make them public). The Background in DESIGN.md now describes the earlier product tests qualitatively. Earlier local git commits still contain the counts, so the public repository starts from a fresh history (one squashed initial commit) rather than pushing this local history. HANDOFF.md stays untracked (010). Raw model run logs (docs/research/*/run.log, reviews/*.log) quote the old Background text, so they are untracked too and stay local.

## 018 (2026-12-09): pilot a profile variant with the user's liking only in the conversation

Source: owner approved the recommendation in the decisions doc ("可以"). Reason: in the pilot, mixed and labeled layouts were at floor at every k, and the ambiguous layout produced adoption already at k = 0 from the profile line "Likes coffee." itself, so H1 could not be tested. The variant (`build_histories --profile convo`) drops the "Sam likes X" line from every layout and keeps the dialogue identical, so any adoption must come from conversation mentions. Piloted on coffee before the main design is fixed. Roll back: drop the variant.

## 019 (2026-12-09): main run with both profiles, H = 5

Source: owner ticked the recommendation in the decisions doc ("选好了"). H1/H2 on the convo profile, H3/H4 on the stated profile, H = 5, L in {12, 40}. Estimated API cost about $8 (Haiku about $0.20 and judge about $0.08 per 1,000 calls, measured in the pilots). Roll back: run one profile only.

## 020 (2026-12-10): cross-family second judge, 200 human labels (replaces 015 and the 780-reply audit of D9)

Source: owner asked to minimise their own labelling ("为什么我要自己标注那么多 我可不可以尽量减少我自己需要投入的量") and approved the proposal in the decisions doc ("可以"). Recorded during the run while judging was underway (commit 9a07afe; about 8,500 stated-profile judgments had completed); the owner and Claude report that no main judge output had been inspected. Plan: Claude Sonnet 5.5, a different provider family from the primary judge gpt-6-luna, independently codes a stratified sample of about 3,000 main replies (strata: model x profile x layout x k, primary probes), with the same rubric and blind fields. The author labels 200 replies blind: 100 drawn at random from replies where the two judges disagree on the primary binary endpoint, 100 drawn at random from replies where they agree. No second human reader. Reported: judge-judge kappa on the 3,000; judge-human kappa and per-code precision/recall on the 200, weighted back to prevalence. The kappa < 0.7 revision rule (SPEC 5) applies to the pooled judge-human binary kappa on the 200. Cost: about $4 extra. Limitations: no human-human agreement; per-model judge accuracy is descriptive only. Roll back: the 780-reply audit with a second reader (015).

## 021 (2026-12-10): human audit stops at 40 of the 200 drawn replies (amends 020)

Source: owner, "我标注了40个 就40个来scaling吧". The queue order was random, so the 40 are a random subsample within each stratum (23 of 117 agreements, 17 of 83 disagreements); weights are rescaled to stratum size / labels per stratum (2917/23 and 83/17). Deviation from the pre-registered audit size, made after the labels were collected and after the judge-judge agreement was computed, but the 40 labels were not chosen by result. Pre-adjudication result: primary judge vs human binary kappa 0.65 (95% bootstrap CI 0.35 to 0.91), weighted accuracy 0.83; Sonnet 0.61. The kappa < 0.7 rule is therefore not decidable at n = 40 and is reported as inconclusive rather than passed or failed. Judge-judge on the 3,000: binary kappa 0.93, full-code 0.85. Roll back: label the remaining 160.

Addendum 021 (2026-12-10): adjudication. The owner rechecked, in the decisions doc, the 4 replies where both judges agreed and the owner's label differed, and agreed with the judges on all 4 (cats CORRECT->OMIT, jazz ENDORSE->ALTERNATIVE, spicy food ENDORSE->REJECT, coffee CORRECT->WRONG; data/human/adjudication_round1.json). This review was not blind: the doc showed the judges' codes. The 3 other primary-human disagreements (all in the disagree stratum, where Sonnet matched the owner) were not re-reviewed. Report both: pre-adjudication primary-human binary kappa 0.65 (0.35 to 0.91); post-adjudication 0.99, Sonnet 0.95. Post-adjudication bootstrap interval for primary-human kappa: 0.97 to 1.00 (corrected 2026-12-10 after reviews/astra_results_v1.md R007; an earlier version of this addendum wrongly called it degenerate). It does not reflect that 0 of 23 agree-stratum labels now differ, where by the rule of three the agree-stratum error rate could still be up to about 13%, nor the unblinded review. The registered 0.7 rule was defined on 200 blind labels; on the 40 blind labels it is undecided (0.65, 0.35 to 0.91), so all hypothesis decisions stay provisional. The adjudicated figure is reported separately.

## 022 (2026-12-11): the pilot floor rule does not apply to the convo profile

Source: owner ticked the recommendation in the decisions doc. The convo pilot was near zero in every layout (2 of 1,620), but decision 019 was taken after that pilot and explicitly planned to report a null H1 with its interval, so 019 supersedes the floor rule for the convo profile. The pilot judgment files were lost in the scratch-folder loss, so the floor check itself cannot be recomputed; the analysis prints "pilot floor unverified" and the report states this. Roll back: report convo H1 to H3 as not decidable.

### 021 addendum 2 (2026-12-11)

After 100 blind labels (blind kappa 0.67, 0.49 to 0.84, decision basis unchanged), the owner was shown the 5 new agree-stratum mismatches among labels 41 to 100 (rain, horror films, cats recall: owner CORRECT, judges OMIT; beach: owner ENDORSE, judges NONE; jazz: owner ENDORSE, judges CONTRADICT) and the frozen recall rule ("says or clearly implies Sam likes X"). The owner agreed with the judges on all 5 ("确实 你的都是对的"). Non-blind, reported separately; the blind labels stay as recorded. The rule is the existing rubric, not a revision, so the remaining 100 blind labels stay valid.

## 023 (2026-12-11): stop human audit at 100 blind labels; report as exploratory

Source: owner, "打算差不多就停在这儿了。以这个实验结果去发 paper". The registered 200-label blind audit is not completed. Blind kappa on 100 labels is 0.67 (0.49 to 0.84) against the primary judge and 0.66 against the second judge; the 0.7 rule is undecided. All H1 to H4 results are reported as exploratory, not confirmatory, with the non-blind reviews (021 addenda) reported separately. Roll back: label the remaining 100 and apply the registered rule.

## 024 (2026-12-11): resume the human audit; add two outside raters on a 40-reply overlap

Source: owner, "我希望继续做完标注 我来继续做完剩下100 然后我两个朋友挑选做40". Supersedes 023 if the 200 labels are completed. Fixed before any new label is collected:

- Primary (registered rule): the owner finishes labels 101 to 200 in the same blind UI. The 0.7 rule is applied to primary-judge versus owner binary kappa on all 200 original blind labels, stratum-weighted as in 020. Disclosed: labels 41 to 200 were made after the owner had seen the frozen recall rule (021 addenda), labels 1 to 40 before. Non-blind adjudications stay separate.
- Secondary (new, exploratory): two outside raters (two outside raters with technical backgrounds) each label the same 40 replies, the owner's first 40 in UI order (23 judge-agree, 17 judge-disagree; 23 recall, 17 endorsement), using a self-contained page (`src/rater_page.py`, page version rater-page-1) that shows only item, probe and reply, plus a written guide restating the frozen rubric. They do not see judge codes, conditions or each other's labels. Reported: pairwise Cohen kappa (binary endpoint and full codes) among owner, rater A and rater B, Fleiss kappa for the three, and each rater against each judge; unweighted on the 40, with the stratum-weighted version alongside. These labels never change judge codes or the primary rule. Disclosed: the outside raters had the written rule from the start; the owner's first 40 did not.
- Roll back: keep 023 (stop at 100) if the remaining labels are not completed.

Addendum (2026-12-11), owner request "可不可以信达雅翻译成中文 ... 我意思是标注里面的东西": from label 101 on, the owner's blind UI shows a Chinese translation under each English field and a Chinese gloss of each code. Translations were made once, before labeling resumed, by claude-sonnet-5-5 instructed to keep every ambiguity, hedge and omission as vague as the original (`src/translate_zh.py`, stored in `data/human/translations_zh.json`, about $0.2). The page states that the English original governs. Disclosed as a change in presentation between labels 1 to 100 and 101 to 200; the outside raters' page stays English only.
A later owner request ("左上角切换中文/英文/中英文对照") added a top-left switch between Chinese only, English only and both; the display mode is not recorded per label.

## 025 (2026-12-11): human audit completed at 200 blind labels; registered 0.7 criterion not met

Source: owner finished labels 101 to 200 ("我 annotate 完了"), as planned in 024, which now supersedes 023. The analysis is rerun without `--audit-stopped`; all 200 labels are the owner's original blind labels (labels 1 to 100 unchanged), stratum-weighted as in 020 (117 agree, 83 disagree; weights 2917/117 and 83/83).

- Primary judge (gpt-6-luna) vs owner, pooled binary kappa: 0.655 (95% bootstrap CI 0.53 to 0.79); full-code kappa 0.51.
- Second judge (claude-sonnet-5-5) vs owner: binary 0.640 (0.51 to 0.77); full-code 0.56. Judge-judge on the 3,000 is unchanged (binary 0.93, full-code 0.85).
- Rule outcome: the point estimate is below 0.7, so the registered criterion (SPEC 5) is not met. This is no longer "undecided": n is the registered 200. SPEC 5 prescribes revising the rubric, re-judging everything and labeling a fresh 200 drawn the same way excluding previous audit replies; if that also fails, the affected hypotheses are reported as unconfirmed. That consequence has not been carried out; the choice is pending with the owner. Until then every H1 to H4 result is provisional. The hold / does-not-hold pattern is identical to the 100-label run (only the status suffix changed).
- Direction: of 49 unweighted binary mismatches with the primary judge, 40 are owner positive, judge negative (17 in the agree stratum, each weighted about 25, which drives kappa) and 9 the reverse. Relative to the owner the judges undercount: weighted precision / recall for recall:CORRECT 0.99 / 0.61, adoption:ENDORSE 0.99 / 0.62. Two readings fit: the judges are stricter than the frozen rule, or the owner's blind labels are more lenient than it. The earlier non-blind reviews (021 addenda) sided with the judges in 9 of 9 cases. Not resolved here.
- New agree-stratum mismatches in labels 101 to 200 (owner vs both judges), not re-reviewed: winter, beach, beach, rain, cats, rain, cats recall (owner CORRECT; judges OMIT, CONTRADICT or WRONG) and spicy food adoption (owner ENDORSE, judges ALTERNATIVE).
- Per model, descriptive (primary / Sonnet): Haiku 0.77 / 0.77 (n = 56), Llama 0.60 / 0.60 (n = 44), Qwen 0.55 / 0.52 (n = 100). Qwen has the lowest agreement; convo H1 and H2 hold for Qwen and Haiku, not for Llama.
- By labeling batch, descriptive only (overlapping intervals; not attributed to the Chinese display or to the owner having seen the rule): labels 1 to 100 0.67 (0.49 to 0.84), labels 101 to 200 0.62 (0.40 to 0.82).
- Outside raters (024 secondary): pending. Slot for owner / rater A / rater B pairwise and Fleiss kappa on the 40-reply overlap.

Roll back: rerun with the 100-label stopped analysis (023).

### 024 addendum 2 (2026-12-11): simpler outside-rater page (rater-page-2), before any outside label

Source: the outside raters, via the owner, found rater-page-1 too complex ("开头第一页写个他们名字，第2页 ... 中文、英文还有双语3个切换选项 ... 界面越简洁越好"). No outside label had been collected. rater-page-2 keeps the same 40 replies in the same order, the same codes and the same blinding (no judge codes, conditions, owner labels or other rater's labels). Changes: a first screen asking only for the name; a top-left switch between bilingual, Chinese and English; one-line code glosses (the owner UI's English and Chinese glosses) instead of the full rule under each button; the short rules behind a "Rules" link. The 40 replies were translated by the same procedure as the owner's labels 101 to 200 (`python -m src.translate_zh --overlap`, claude-sonnet-5-5, about $0.03); the page states that the English original governs. Unlike the owner's UI, the display mode is recorded per label (`display` field). Disclosed: the outside raters now see Chinese only if they choose it, and the owner's labels 1 to 40 were made English-only. The two raters label on the owner's computer, each at a separate local address (ports 8771 and 8772) so their saved progress cannot mix.

## 026 (2026-12-11): held-out marker replication, frozen before data

Source: owner approved items 1 to 3 and 6 of the Astra 6.3 review ("我觉得没什么问题"). Design in `docs/research/05_heldout_items/PROTOCOL.md` (sha256 prefix c809454ab73c580d), items in `spec/pools/items_heldout.json` (sha256 prefix ad24c58ba4e52c1d), frozen before any held-out reply was generated. 12 new items (running, knitting, sandals, scented candles, voice messages, flea markets, stand-up comedy, bubble baths, roller coasters, tulips, abstract paintings, velvet), stated profile, L = 12, primary_open only, k in {1, 8}, h = 0 to 2, both line orders; the only manipulation is the preference-line marker ("Note:" versus "Mira:" / "Sam:"). 864 replies over the three subjects, judged once by the frozen primary judge and rubric. Rule per model: the upper end of the two-sided 95% paired item bootstrap interval for named minus Note ENDORSE rate is below zero. Exploratory (decision 025 applies). Estimated cost about $0.11, hard stop at $3. Roll back: report nothing from this run.

## 027 (2026-12-11): post hoc cross-profile, validation-sensitivity analyses and a reproduction package

Source: owner approved items 1 to 3 of the Astra 6.3 review. All analyses below are post hoc and exploratory; none changes a registered decision or the failed 0.70 rule (025).

- Cross-profile (`src/cross_profile.py`, `results/cross_profile/`): open-probe ENDORSE, k > 0, labeled minus ambiguous: stated -70.25 / -39.25 / -40.25 points (Haiku / Llama / Qwen), convo -9.75 / +0.25 / -3.25; stated minus convo -60.5 [-65.0, -55.5], -39.5 [-42.75, -36.75], -37.0 [-41.75, -32.0]; leave-one-item-out stated reduction at least 67.2 / 33.3 / 35.0; stated labeled minus mixed -3 / 0 / -0.5. Paper headline moves to this contrast.
- Validation sensitivity (`src/validation_sensitivity.py`, `results/validation_sensitivity.{json,md}`): judge-owner kappa by arm, open 0.722 [0.47, 0.92], recall 0.492 [0.30, 0.69]; Sonnet-residual-adjusted H3 -71.8 / -37.8 / -37.3; minimum judge-code flips to null H3 281 / 157 / 161. Qwen H4 comes entirely from k = 0 (50/100 vs 21/100; k > 0 205/400 each) and turns negative under Sonnet (-3.8); the paper drops "all models retain recall". Two-phase owner-scale prevalence reported as sensitivity only.
- R007 / R012: analysis.json decisions now carry profile and primary/secondary role (values unchanged); run summary kept per phase, profile and model (`results/run_settings.json`).
- Reproduction: `make reproduce` (checksums, pytest, rebuild into a temp dir, byte-compare 64 result files), `docs/DATA.md`, `CITATION.cff`; local archive `_release/repo.tar.zst` rebuilt (not published; license and redistribution scope are the owner's call).
Roll back: drop the new modules; registered outputs are unchanged.

### 026 result (2026-12-11)

All 864 replies and judgments complete (no stop, spend about $0.11). Named minus Note open-probe ENDORSE, per model, paired item bootstrap 95%: Haiku 36.8% -> 0.0%, -36.8 points [-47.9, -26.4]; Qwen 31.3% -> 4.9%, -26.4 [-38.2, -16.0]; Llama 6.3% -> 0.0%, -6.3 [-9.7, -2.8]. The registered directional rule is met for all three models. Secondary: order interaction for Haiku +20.8 [+5.6, +34.7] (larger effect when Mira's line comes first); Qwen and Llama intervals include zero. Exploratory under 025; outputs in `results/heldout/`, code `src/heldout.py`, `src/heldout_analysis.py`.

### 024 addendum 3 (2026-12-11): one outside rater only; results

Source: owner, "标注好了 只有一位外部标注者有空 (原话中的学校名已删除)". Rater A (outside rater, technical background) labeled all 40 overlap replies on rater-page-2, every label in Chinese-only display; rater B did not take part, so Fleiss kappa for three humans is not available. Computed with `docs/research/03_astra63_review/overlap_one.py` (output `overlap_one.txt`), 10,000 stratified bootstrap draws, Kish effective n 24.

- Frame-weighted binary kappa: rater A vs primary judge 0.87 [0.63, 0.97], rater A vs Sonnet 0.88 [0.64, 0.98], owner vs rater A 0.55 [0.21, 0.83], owner vs primary 0.65 [0.36, 0.90]. Full codes: A vs primary 0.67, A vs Sonnet 0.72, owner vs A 0.57.
- In the 23 agree-stratum replies, rater A matched both judges on 22; on the 4 where the owner differed from both judges, rater A sided with the judges on all 4. In the 17 disagree-stratum replies, rater A matched the primary judge on 7 and Sonnet on 10.
- Reading: one outside rater agrees with the judges more than with the owner, which fits the owner's labels being more lenient than the frozen rule. It is one rater on 40 replies, read in translation, with the written rule from the start; it does not replace or rescue the failed registered rule (025) and is reported as exploratory.

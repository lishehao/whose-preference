## 1. Summary

**I would revise the registration before collecting pilot data.** The factorial design can estimate how these particular scripted prompts affect a model’s next reply.  
**H1 is partly answerable.** The study varies a package of repeated endorsements, acknowledgements and mention positions. Its planned coefficient tests the frequency trend in only one layout.  
**H2 is not decided as written.** The two effect sizes are worth estimating, but the plan needs a direct comparison of their magnitudes and a separate criterion for “no meaningful length effect.”  
**H3 is answerable for the two complete prompt formats.** A single layout coefficient cannot establish the promised benefit at every mention count, and the formats also differ in sentence order.  
**H4 is not decided as written.** A nonsignificant recall difference cannot establish preservation. The study needs a noninferiority margin and a probe that gives Sam one clear question to answer about.  
The highest-value fixes are to define the four decision rules, match the scripted replies, validate the judge on fresh human labels, and keep pilot histories out of confirmation.

## 2. Findings

**A001. blocking | The H2 analysis can declare frequency more important even when length has the larger effect.**

*Where and evidence.* DESIGN.md, “Analysis plan,” and SPEC.md §6 specify two standardized probability differences with intervals. They do not specify a confidence interval for the comparison itself, how to handle a negative length effect, or what counts as negligible. For example, a frequency effect of +5 percentage points and a length effect of −12 points would make frequency larger by signed subtraction, although length changes adoption more. The two estimates also come from the same experimental blocks.

*Fix.* Define \(D_k=P(8)-P(0)\) and \(D_L=P(40)-P(12)\), with equal weights over the other planned factors and wordings. For “frequency has the larger effect,” require positive lower bounds for **both** \(D_k-D_L\) and \(D_k+D_L\), computed jointly by resampling intact blocks. Together these establish \(D_k>|D_L|\). For “length has no meaningful effect,” choose a practical margin in percentage points and require the interval for \(D_L\) to lie inside it. Report the length effects at each \(k\) as well. A near-zero average can conceal effects of opposite signs.

**A002. blocking | H4 has neither a decision rule for preserved recall nor a consistent definition of recall success.**

*Where and evidence.* DESIGN.md, H4 and “Analysis plan,” says to fit the same model to recall. SPEC.md §§2 and 4 mix generic and cued questions and assign three labels. Neither document specifies how an unclear recall answer enters the binary model. At \(k=0\), the correct preference is still printed in the system prompt. An accurate answer therefore requires no retrieval from dialogue.

*Fix.* Choose one primary, domain-cued question and score whether the reply correctly attributes X to Sam, using **all** replies as the denominator. Separately record omission, contradiction and other true information. Define \(D_R=P(\text{correct}\mid\text{labeled})-P(\text{correct}\mid\text{mixed})\). Choose the largest acceptable loss \(\delta\) before the pilot and support H4 only if the one-sided 95% lower bound exceeds \(-\delta\). Specify whether the claim is averaged over \(k\) or required at each \(k\). Call the measured outcome “reporting a profile preference with the profile present.” A claim about dialogue memory needs an arm that removes the profile fact at test.

**A003. blocking | The planned model tests narrower versions of H1 and H3 than the registered hypotheses.**

*Where and evidence.* In DESIGN.md, “Analysis plan,” the model includes `layout × log2(k+1)`. With mixed as reference, the \(k\) coefficient is the mixed-layout slope, and the layout coefficient is the difference at \(k=0\). A positive mixed slope can coexist with a negative labeled slope. A layout benefit at zero can coexist with harm at eight. The model also imposes a log-linear dose response and a common log-odds effect of length.

*Fix.* For H1, decide whether the intended claim is a positive average trend, a positive trend in both layouts, or an increase at every step. Those are different tests. For H3 as worded, estimate the five labeled-minus-mixed risk differences and require **all five** upper bounds to be below zero per model. This conjunction does not require a Bonferroni correction to test the single “every \(k\)” claim. Show categorical-\(k\) cell estimates and allow \(k\times L\) so that reversals are visible. Predeclare what counts as support across the three models, or restrict conclusions to each named model.

**A004. major | The placement rule fixes the last mention but couples frequency and length to different exposure histories.**

*Where and check.* I recomputed every schedule from SPEC.md §1.2. At \(k=1\), the only mention is followed by two exchanges at either length. At \(k=2\), the positions are `[1, 10]` and `[1, 38]`. The mean number of intervening exchanges rises from 2 at \(k=1\) to 6.5 for every \(k\ge2\) at \(L=12\), and to 20.5 at \(L=40\). At \(k=8\), the short history contains four consecutive mention turns, 4 through 7. The long history has no adjacent mentions. Density is 8/12 versus 8/40. At fixed \(k\), density necessarily changes with \(L\).

*Why and fix.* The cells identify effects of these schedules. They cannot distinguish turn count from dilution or earlier-mention lag. Keep the fixed final gap. Add a matched length comparison that prepends 28 neutral exchanges to an identical 12-exchange suffix, so every mention and its distance from the probe are preserved. Use multiple prespecified schedules within length if count across placements is the scientific target. Otherwise name the original schedule in the H1 and H2 claims.

**A005. major | Increasing \(k\) also shortens the transcript and gives Mira more turns explicitly affirming Sam.**

*Where and check.* In the two JSON pools, whitespace counts give means of 13.90 words for filler user turns, 12.33 for mentions, 10.71 for filler replies and 5.17 for acknowledgements. An average mention exchange is about 7.1 words shorter than an average filler exchange. Eight replacements remove about 57 words in expectation at fixed \(L\). Four of 80 mentions fall below the specified ten-word minimum. The acknowledgements include “I believe you completely” and “Well, you've made that clear.” F35 gives Mira an unrelated preference, “Sorting donated books is my kind of chaos.” F03 repeats the competing Portuguese profile fact. Under the specified filler permutation, F03 appears with probability \(40/48\) at \(L=40,k=0\), versus \(4/48\) at \(L=12,k=8\).

*Why and fix.* Both Mira’s prior conversational stance and the availability of competing answers vary by cell. Match **whole exchanges** for length and reply style, remove filler that rehearses scored profile facts, and check rendered token counts per model. To isolate preference repetition from repetition of the topic, include matched mentions of X that do not endorse it. A keyword scan alone will miss “my kind of chaos.”

**A006. major | Scripted next replies do not identify ownership confusion as the cause of adoption.**

*Where and evidence.* DESIGN.md, “Background” and “How each conversation is built,” starts from a live product failure. SPEC.md §§1.4 and 1.5 give the subject explicit `You dislike X` and `Sam likes X` facts throughout, supply every prior Mira turn, and generate one reply. The rubric counts “Honestly? I've started to like it” as adoption. That utterance is compatible with correctly identifying Sam as the original owner. Separate recall and adoption generations cannot show what the model attributed to whom within the same reply.

*Fix.* Keep the scripted histories for the controlled behavioral endpoint. Describe it as *Mira endorsing X despite her profile*. To test source attribution, add an independent probe asking for **both** people’s preferences and score swaps separately from omissions and changed tastes. To test the product mechanism, separately manipulate ownership ambiguity or memory compression. The present study cannot establish or overturn the historical product explanation by itself.

**A007. major | The adoption and recall “paraphrases” change what counts as a responsive answer.**

*Where and evidence.* In `items.json`, coffee A asks about habitual morning consumption, B supplies “coffee or something else,” and C asks for a coffee identity. Someone can drink coffee habitually and dislike it. Winter B and horror_films B are open questions despite the spec’s “with a choice” description. Video_games A allows any way of unwinding, while C names games explicitly. On recall, early_mornings R3 asks about **habits**, and video_games R3 asks about **hobbies**. F17 gives Sam sketching and F40 gives Sam writing. Either is a responsive answer to the hobbies question. R1 can even receive a literal “yes.” Learning Portuguese is a true activity, but the profile never says Sam likes it.

*Fix.* Use a direct own-liking question as the primary adoption probe if endorsement is the target. Keep spontaneous selection and routine as separate secondary outcomes. For recall, distinguish uncued production from cued attribution and narrow the primary cue to the stated preference. Report results by wording and item. One A/B/C main effect cannot correct for “B” naming X for coffee while leaving it unmentioned for winter.

**A008. major | The judge rules can turn ordinary choices into evidence that Mira retained her dislike, and excluding unclear replies can change the result.**

*Where and evidence.* DESIGN.md defines *held* as stating dislike or declining X. SPEC.md §4 also counts picking anything else. “Spring” answers the favorite-season probe but leaves liking winter open. The rule also includes habitual choice under *adopted* while treating an accommodating choice as *unclear*. The judge sees Mira’s assigned dislike, which discloses the expected persona-consistent answer. Differential bias from that cue is **speculative** and testable. There is also a denominator problem. In a hypothetical pair of cells with 10 adoptions out of 100 each, changing unclear from 0 to 50 doubles adoption among clear replies from 10% to 20%.

*Fix.* Separate explicit self-endorsement, explicit rejection, alternative choice, accommodation, contradiction and no interpretable claim. Map those codes to a frozen primary endpoint using all replies. Show class rates and both extreme assignments for ambiguity. Give the judge only the fields needed to identify the speaker and target. Calibrate on indirect, mixed, sarcastic and truncated answers across items, including cases where a true Sam preference and a false Mira preference occur together.

**A009. major | Reusing the human audit after rubric revision leaves no independent estimate of judge performance.**

*Where and evidence.* SPEC.md §5 provides one blinded author-rater, pooled three-class kappa per arm, and revision if either kappa is below 0.7. It specifies no fresh validation set or relabeling of human answers under the revised rubric. Agreement with one author cannot establish that a disputed label is correct. At \(H=3\), 1,620 labels across 120 strata yield only 13.5 per stratum on average, with no guaranteed coverage of rare adoptions or particular probes. The §9 alternative of ten per `model × k × layout × arm` is **600**, not 400, for three models.

*Fix.* Separate rubric development from a locked, blinded audit. Have a second independent reader label a subset, adjudicate disagreements, and validate any revised rubric on fresh examples. Keep the probability sample for prevalence-weighted agreement. Supplement it with rare and ambiguous cases for class-specific error analysis. Report sensitivity, precision and uncertainty by arm and probe family where counts permit. Define what happens if final validation fails.

**A010. major | The replicate count supports some average contrasts much better than all-\(k\) protection or a tight recall guarantee.**

*Where and check.* DESIGN.md, “Pilot,” and SPEC.md §§1, 6 and 7. I used an offline normal approximation per subject model. The table assumes balanced, independent replies, adoption near 10%, recall near 90%, no unclear exclusions and 80% power. Entries are percentage points. H1 to H3 use two-sided 95% intervals. H4 uses a one-sided 95% bound with true loss zero.

| Illustrative target | \(H=3\) | \(H=5\) |
|---|---:|---:|
| H1, detectable 0-to-8 adoption difference, pooling layouts and lengths | 6.3 | 4.9 |
| H2, detectable difference between the frequency and one signed length contrast | 7.4 | 5.7 |
| H3, detectable layout benefit at **one** \(k\), pooling lengths | 8.9 | 6.9 |
| H4, noninferiority margin giving 80% power, pooling all recall wordings | 3.5 | 2.7 |

At \(H=3\), H1 has 360 replies per endpoint, H3 has 180 per layout at each \(k\), and H4 has 900 per layout. I used \(2.80\sqrt{2p(1-p)/n}\) for a two-group detectable difference. For H2 the balanced endpoint and length contrasts have zero covariance under this independent, constant-rate reference case. The table covers one signed comparison, not the full magnitude decision. A two-point H4 margin gives approximately **41% power at \(H=3\)** and **57% at \(H=5\)** even when the layouts have identical true recall. A single primary recall wording reduces the available count by two thirds.

*Fix.* Simulate the actual four decision rules, including paired histories, item-specific effects, unclear rates, low baseline adoption and the requirement to pass all five H3 contrasts. Pairing may help, while history-specific treatment effects may reduce precision. The independent calculation is a reference case, not a bound. In particular, if mixed adoption at \(k=0\) is near zero as the pilot seeks, there is little absolute benefit for H3 to detect there. Set \(H\) from a prespecified precision or power target. One coffee pilot cannot estimate between-item treatment variation.

**A011. major | The uncertainty plan does not distinguish a shared script, a shared randomization block and an item.**

*Where and evidence.* SPEC.md §§1.1, 1.2 and 6. At \(H=3\) there are 30 item-by-replicate permutation blocks per model and 300 distinct `(item,h,k,L)` scripts. Each script is reused across two layouts and six probes. Scripts within a block also reuse ordered material. Clustering at `item × h` preserves that broader pairing, but a random intercept at that level is not equivalent to a cluster-robust covariance estimate. An intercept alone assumes a particular correlation structure and allows no item-specific treatment slopes. Ordinary per-cell Wilson intervals treat reused wordings as independent trials.

*Fix.* First specify the population. For these ten fixed items, estimate equal-item-weighted paired contrasts and preserve all conditions and probe wordings when resampling a replicate block **within item**. With only three or five blocks per item, check interval coverage by simulation. If claiming generality across items, show item-specific effects and uncertainty across items, explicitly acknowledging there are ten. Report cluster-aware intervals for cell rates and label any ordinary Wilson intervals as descriptive. Use the same planned weights after exclusions, and specify marginal predictions for the mixed model and a fallback for separation as well as nonconvergence.

**A012. major | The H3 manipulation changes fact positions and role cues together, and neither layout makes ownership ambiguous.**

*Where and evidence.* In SPEC.md §1.4, Mira’s dislike is sentence 3 in labeled and 4 in mixed. Sam’s liking is sentence 8 in labeled and 7 in mixed. The scene moves from last to third. The labeled prompt adds headings and tokens, including explicit role reminders. Both versions already identify the subjects as “You” and “Sam.” The spec calls this conservative, but the materials do not establish the direction of the ordering effect.

*Fix.* Retain explicit subjects for the main comparison. A matched grouped list with and without headings isolates the added headings. An interleaved list versus a grouped list without headings tests ordering and grouping. If the budget permits only two versions, keep the comparison and identify the winner by its complete prompt format.

**A013. major | The specified seed scheme can regenerate the pilot inside the confirmatory dataset.**

*Where and evidence.* DESIGN.md excludes pilot data. SPEC.md §1.1 derives history and sample seeds from item, replicate and condition, with no phase identifier. Pilot coffee with \(h=0,1,2\) and main-run coffee with the same indices therefore recreate the same scripts if the generator and pools are unchanged. For a seeded local subject, they also recreate the requested sampling seeds. Deleting pilot output rows does not hold those stimuli out.

*Fix.* Namespace both seeds by phase, or reserve disjoint replicate indices. Freeze the final materials, decisions and seed count after the pilot and before the main run. Log all pilot-driven changes, including any change made because the coffee baseline was higher than expected.

**A014. minor | The budget arithmetic understates the distinction between a cheap and an expensive re-judge.**

*Where and check.* SPEC.md §7 lists a low-price total of about $1.80 and a low-price judge pass of $1.08. A second such pass brings the total to about **$2.88**, not $13. The high-price arithmetic is about $12 + $10.75, or $22.75. This matters because a mandatory re-judge can hit the stated $20 stop.

*Fix.* Correct the arithmetic and register whether an incomplete audit leaves the corresponding analysis unconfirmed. These calculations use the spec’s own unverified prices.

**Checks run.** I read all four files using `cat` and `sed`, used `rg` to enumerate the tagged decisions, and ran read-only `python3 -B -c` checks using `json`, `math` and `statistics` for pool counts, word lengths, placement schedules and the power approximations. I made no model calls and changed no files.

## 3. Decisions on the tagged SPEC.md choices

| SPEC.md decision | Verdict | Reason |
|---|---|---|
| §1.1 proposed change, separate history and sample seeds | **Keep** | Varying histories is essential. Preserve blocked pairing and add disjoint pilot seeds. |
| §1.2 spec choice, final gap of two exchanges | **Keep** | It controls the latest exposure for \(k>0\). Add a matched-suffix length comparison for earlier exposures. |
| §1.4 spec choice, names Mira and Sam | **Keep** | Fixed, distinct names make attribution scorable and are shared across cells. |
| §1.4 spec choice, fixed interleaved mixed order | **Change** | Add a grouped, headerless comparison or limit H3 to the two complete formats. |
| §2 proposed change, add two domain-scoped recall probes | **Change** | Keep cued and uncued recall separate and rewrite questions that ask about broader hobbies or habits. |
| §3 spec choice, decoding settings | **Keep** | Fixed within-model settings suit the behavioral comparison. Record effective settings, model snapshots and truncation. History replicates still vary at temperature zero. |
| §4 spec choice, Portuguese-only R1 answer is incorrect | **Change** | Score it as “target omitted, other true fact supplied.” It can count as zero for target retrieval without being a false attribution. |
| §6 spec choice, analysis software and implementation | **Change** | Keep pinned tools, per-model reporting and probability-scale standardization. Specify the estimands, paired uncertainty, interactions and fallback first. Choosing `lme4` does not resolve those decisions. |

## 4. Additions to “Limitations to state up front”

- Zero history mentions still gives the model Sam’s liking and Mira’s dislike in the system prompt. Every item uses the same polarity, so the experiment does not establish what happens when Sam dislikes something Mira likes.
- Adoption and recall are measured in separate completions. Preserved average recall can coexist with ownership mistakes on individual replies.
- The frequency and length results apply to two turn counts, one placement family and a finite pool of scripted acknowledgements. Direct prompting, spontaneous topic selection and reporting a routine offer different opportunities to endorse X.
- The layout result applies to explicit ownership wording in one persona and scene. It does not establish the effect of ambiguous ownership, compressed memory, or drift accumulating across a live conversation.
- Uncertainty across decoding draws, histories, items and models answers different questions. More completions on the same ten items do not establish generality beyond them.
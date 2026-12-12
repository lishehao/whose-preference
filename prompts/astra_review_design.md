You are an independent research-methods reviewer for a small, pre-registered LLM behaviour experiment. You did not design it and owe the authors nothing. Your job is to find what would make its conclusions wrong or weaker than claimed, before any data is collected.

## Materials (all in the current directory, read them all)

- `DESIGN.md`: the pre-registered design, v0.1. Hypotheses H1 to H4, factors, outcomes, analysis plan.
- `SPEC.md`: the build spec that turns the design into code. It marks its own choices as [spec choice] and departures from the design as [proposed change].
- `spec/pools/filler.json` and `spec/pools/items.json`: the actual text that will be put in front of the models (filler small talk, the user's mention turns, acknowledgements, system-prompt sentences, adoption probes, recall probes).

## Rules

- Read only. Do not create, edit or delete any file. Do not run model APIs.
- You may run local, offline commands to check claims (for example a quick script that recomputes mention positions or counts words in the pools). Say what you ran.
- Report only what you can point to in the materials or show with a check. Mark anything speculative as "speculative".
- Do not use em dashes in your report.

## What to review

At minimum cover each of these, and add anything else you judge important, including problems with the hypotheses themselves:

1. Confounds: anything other than k, L and layout that varies across cells.
2. Validity of scripted histories as a test of the mechanism the design cares about.
3. Probe and recall wording, using the actual text in `items.json`.
4. Judge: rubric, edge cases, bias, and the human-agreement procedure.
5. Sample size and power for H1 to H4, with a rough calculation.
6. The statistical model and how each hypothesis is decided, including clustering and the H2 comparison.

Also say, for each [proposed change] and [spec choice] in SPEC.md, whether you would keep it.

## Report format (Markdown)

1. A 5 to 8 line summary: the biggest threats, and whether the study as specified can answer H1 to H4.
2. Findings, most severe first, each as:
   `A###. **blocking | major | minor** | one-sentence claim.`
   then: where (file and section or pool id); why it matters; evidence or check; a concrete fix.
3. A short table: each [proposed change] and [spec choice] in SPEC.md, keep / change / drop, one line why.
4. Anything you would add to the "Limitations to state up front" section of DESIGN.md.

Implemented the experiment pipeline in the current directory. **40 tests passed on Python 3.11.** The offline smoke run generated 540 pilot histories, checked both cost estimates, and ran the default power simulation in about 3 seconds. Verification used fake API clients and synthetic data.

### Files

| File | What it does |
| --- | --- |
| `src/build_histories.py` | Builds deterministic histories, including matched `40p` suffixes, and writes the pool hash manifest. |
| `src/run_subject.py` | Runs or estimates subject requests, resumes by reply ID, and records decoding settings, usage, latency, and truncations. |
| `src/judge.py` and `prompts/judge_*.md` | Implement blinded structured scoring, rubric versioning, and resumable storage of raw judge outputs. |
| `src/label_ui.py` | Draws locked audit samples and serves the local keyboard-driven labeling queue. |
| `src/analyze.py` and `src/regression.py` | Compute hypothesis decisions, sensitivity results, agreement, and figures, with block-bootstrap intervals and a clustered logistic check with Firth fallback. |
| `src/simulate_power.py` | Estimates decision power and interval coverage across the specified H values. |
| `src/common.py`, `tests/`, `pyproject.toml`, `requirements.lock`, `README.md`, `.gitignore` | Provide shared I/O, offline tests, pinned dependencies, reproduction commands, and the `.venv/` ignore rule. |

### Choices where the docs were silent

- Seeds hash compact UTF-8 JSON arrays. Histories are sharded by item, and `40p` uses the next 28 unused exchanges from the shuffled filler pool. API runners default to one worker and retry unfinished IDs on resume. Dry runs use the per-exchange token formula and assume 200 judge reasoning tokens per call.
- Attribution uses a `{Mira, Sam}` code object. `OMIT_OTHER` requires a fact verifiable from the permitted blind fields. The rare-code audit samples across eligible primary replies, and agreement uses inverse inclusion weights with finite-population adjustments for precision and recall intervals.
- Analysis uses percentile bootstrap intervals. A sensitivity contrast is undefined when an item cell has no eligible replies. The log-dose check uses the same interactions as the factorial model. Power defaults to 100 simulations, adoption and recall base rates of 8% and 85%, item SD of 3 points, and latent within-block correlation of 0.25. The illustrative run first cleared 80% on all four rules at **H = 10**. The main H remains to be set from pilot results.

### Open items

- **Haiku 5.5 rejects the registered `temperature` and `top_p`.** The live runner flags that conflict before sending a request. The explicit `--haiku-provider-defaults` option supports a future protocol amendment. Live provider behavior and rendered token counts remain unverified. [Anthropic sampling documentation](https://platform.claude.com/docs/en/build-with-claude/thinking#sampling-parameters)
- The pool scan flagged **F15**, which mentions a puzzle. The source pools and protocol documents were left as provided.
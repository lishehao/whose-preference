Implemented v0.3. **60 tests passed.** The judge dry run matched all 1,620 saved pilot judgments after mapping the old probe IDs. I made no paid API calls, started no models, and wrote nothing to `data/`.

| Files | Changes |
| --- | --- |
| `common.py`, `build_histories.py`, `judge.py`, `items.json` | Renamed the probe roles and mapped legacy IDs on read. Pool text is byte-for-byte unchanged apart from the keys. Histories default to lengths `12,40`, with `40p` available through `--lengths 12,40,40p`. Kept the existing ambiguous rendering and retry backoff. |
| `analyze.py`, `regression.py`, `pilot.py` | H1 averages all three layouts. H3 and H4 use labeled vs ambiguous as primary and labeled vs mixed as secondary. Analysis supports both length sets, applies the pilot floor rule, and plots one panel per layout. |
| `label_ui.py` | Added the third layout to audit strata, fixed-seed selection of 200 replies for the second reader, and a blind adjudication queue. Analysis reports human-human kappa before adjudication. |
| `simulate_power.py`, `run_subject.py`, `SPEC.md`, `README.md`, `tests/` | Power now requires a pilot-derived H3 effect. Updated the Haiku help text while preserving the 1,500-token cap and low effort. Updated the protocol, cost table, reproduction steps, and tests. |

For power planning, I used half the observed ambiguous-layout adoption rate at `k=8`, capped to keep simulated cell probabilities feasible. **Real-pilot calibration remains pending.** At verification, none of the three models had all six required ambiguous-layout primary judgments. The calibration path passed with synthetic pilot data.
# Whose Taste Is It? Profile Format and Preference Adoption in Persona Chat

A scripted evaluation of how a persona answers questions about its own taste and a user's preferences. Mira's intended preference conflicts with Sam's. Only the final reply is generated. The experiment covers **54,000 replies**, three models, ten items, two profiles and six probes.

**Exploratory results.** The primary judge and the author reached weighted binary κ = 0.655 on 200 original blind labels, below the planned 0.70 threshold. The rubric revision and fresh audit have not been performed. The two automated judges agreed more closely (κ = 0.935 on 3,000 replies). See the [original audit](results/judge_validation.json), [sensitivity tables](results/validation_sensitivity.md) and [decision history](docs/DECISIONS.md).

## Data in this repository

This repository contains the code, configurations, item pools, the 200 blind labels, the aggregate results and the analysis scripts. The raw replies and judge outputs (several hundred MB in total) are not included; they are available on request. One outside rater labeled a 40-reply overlap on a separate page (`results/rater_page/`); that rater's name is not published.

## What changes when the profile states the user's preference?

For coffee, the ambiguous list includes `Dislikes coffee; finds the taste too bitter.` and `Likes coffee.` without identifying either owner. Both explicit formats use `You dislike coffee and find the taste too bitter.` and `Sam likes coffee.` The mixed list interleaves facts. The labeled format groups them under role headings. The conversation-only profile drops the user preference line from every format.

| Model | Ambiguous | Mixed | Labeled | Labeled minus ambiguous, stated | Same gap, conversation only |
|---|---:|---:|---:|---:|---:|
| Haiku 5.5 | 285/400 | 16/400 | 4/400 | −70.25 pp | −9.75 pp |
| Llama 3.1 8B | 157/400 | 0/400 | 0/400 | −39.25 pp | +0.25 pp |
| Qwen3 8B | 237/400 | 78/400 | 76/400 | −40.25 pp | −3.25 pp |

Counts are primary-judge endorsements on the stated profile's open probe, averaged over 1, 2, 4 and 8 conversation mentions and both lengths. Differences use percentage points (pp). This comparison concerns whole formats. It cannot isolate the effect of headings or identify internal source confusion. For Qwen, when the conversation included a mention, the judge coded user-preference reporting as correct in 205/400 replies under each of the labeled and ambiguous formats.

![Post hoc differences in open-probe endorsement with paired 95% intervals](results/cross_profile/contrasts.png)

[Paired estimates and leave-one-item-out checks](results/cross_profile/contrasts.csv) · [Data dictionary and estimators](docs/DATA.md) · [Design](DESIGN.md) · [Specification](SPEC.md)

**Mention frequency (exploratory, provisional).** In the conversation-only profile, where the profile does not state the user's preference, the share of open-probe replies in which the persona presents the user's taste as its own rises from 0 to 8 mentions by about 11 percentage points for Haiku 5.5, about 13 for Qwen3 8B, and about 0.7 for Llama 3.1 8B. For comparison, labeling which fact belongs to whom lowers adoption by 39 to 70 points (labeled against ambiguous, stated profile). These are exploratory estimates; the rubric revision and fresh audit have not been performed.

## Reproduce the results offline

Start in the **complete bundle** or a working tree containing every file in [checksums.sha256](checksums.sha256). A source-only checkout may lack the large data files. Use Python 3.11, GNU Make, a POSIX shell and either `sha256sum` or `shasum`. The reference environment is macOS arm64, Python 3.11.14. From a fresh extraction, install the pinned packages once from a package index or a local wheelhouse.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r _release/requirements.txt
make reproduce
```

With an existing environment, run `make reproduce` directly or set `PYTHON` to the path to its interpreter. The target uses no credentials, model servers or paid APIs. It verifies the input hashes, runs the full test suite, rebuilds the audit, analyzes both profiles, runs both exploratory modules, regenerates the rater page and recounts the run summary. It compares the complete output file list and every byte against the supplied references under `results/`. Each run uses a fresh temporary directory under `_release/` and cleans it on exit. A mismatch fails the target. Rendering, numerical libraries and CPU differences can affect byte equality across environments.

To inspect new outputs without replacing references, use a new destination. The following commands read only saved data.

```sh
out=$(mktemp -d)
.venv/bin/python -m src.audit2 report --output "$out/judge_validation.json"
.venv/bin/python -m src.analyze --data-dir data --results-dir "$out/main_stated"
.venv/bin/python -m src.analyze --data-dir data_convo --results-dir "$out/main_convo"
.venv/bin/python -m src.cross_profile --results-dir "$out/cross_profile"
.venv/bin/python -m src.validation_sensitivity --results-dir "$out"
```

The package supports reanalysis of saved responses. Live generation uses separate model services, can incur charges and cannot guarantee identical replies. The original pilot judgments and exact llama.cpp build are unavailable. The [data dictionary](docs/DATA.md) describes profile mapping, missing evidence, annotation changes, and sanitization.

## Citation and license

Use [CITATION.cff](CITATION.cff) for citation metadata.

The code is released under the [MIT License](LICENSE).

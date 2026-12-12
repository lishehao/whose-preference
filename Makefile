PYTHON ?= .venv/bin/python
export PYTHONDONTWRITEBYTECODE := 1
export PYTEST_DISABLE_PLUGIN_AUTOLOAD := 1
export OPENBLAS_NUM_THREADS := 1
export OMP_NUM_THREADS := 1

.PHONY: reproduce verify-inputs
verify-inputs:
	@if command -v sha256sum >/dev/null; then sha256sum -c checksums.sha256; \
	else shasum -a 256 -c checksums.sha256; fi

# Always use a fresh directory. The reference files are read only.
reproduce: verify-inputs
	@set -eu; \
	mkdir -p _release; \
	tmp=$$(mktemp -d "$$PWD/_release/reproduce.XXXXXX"); \
	trap 'rm -rf "$$tmp"' EXIT; \
	export TMPDIR="$$tmp" MPLCONFIGDIR="$$tmp/mpl" XDG_CACHE_HOME="$$tmp/cache"; \
	out="$$tmp/results"; \
	"$(PYTHON)" -m pytest -q --basetemp="$$tmp/pytest"; \
	"$(PYTHON)" -m src.audit2 report --output "$$out/judge_validation.json"; \
	"$(PYTHON)" -m src.analyze --data-dir data --results-dir "$$out/main_stated"; \
	"$(PYTHON)" -m src.analyze --data-dir data_convo --results-dir "$$out/main_convo"; \
	"$(PYTHON)" -m src.cross_profile --results-dir "$$out/cross_profile"; \
	"$(PYTHON)" -m src.validation_sensitivity --results-dir "$$out"; \
	"$(PYTHON)" -m src.rater_page build --output "$$out/rater_page/label_40.html"; \
	"$(PYTHON)" -c 'from pathlib import Path; import sys; from src.run_subject import rebuild_summary; rebuild_summary(Path(sys.argv[1]))' "$$out/run_config.json"; \
	(cd results && find main_stated main_convo cross_profile rater_page judge_validation.json \
	    run_config.json validation_sensitivity.json validation_sensitivity.md \
	    -type f ! -name '*.log' ! -name '*.lock' ! -name '.DS_Store' -print) > "$$tmp/ref"; \
	(cd "$$out" && find . -type f -print) > "$$tmp/out"; \
	LC_ALL=C sort "$$tmp/ref" > "$$tmp/expected"; \
	sed 's|^\./||' "$$tmp/out" | LC_ALL=C sort > "$$tmp/actual"; \
	diff -u "$$tmp/expected" "$$tmp/actual"; \
	count=0; while IFS= read -r file; do \
	    cmp "results/$$file" "$$out/$$file"; count=$$((count+1)); \
	done < "$$tmp/expected"; \
	echo "Reproduced $$count reference files byte for byte."

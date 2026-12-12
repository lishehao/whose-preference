#!/bin/zsh
cd ~/coffee-experiment/repo
codex exec -m gpt-6.3-astra -c model_reasoning_effort=high --skip-git-repo-check -s danger-full-access -C ~/coffee-experiment/repo -o docs/research/03_astra63_review/final_message.md "$(cat docs/research/03_astra63_review/brief.md)" > docs/research/03_astra63_review/run.log 2>&1

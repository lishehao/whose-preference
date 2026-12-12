#!/bin/zsh
cd ~/coffee-experiment/repo
codex exec resume 01a26728-0fdc-7112-bae3-0b6325221d83 -m gpt-6.3-astra -c model_reasoning_effort=high --skip-git-repo-check -c sandbox_mode=\"danger-full-access\" -o docs/research/04_astra_items123/final_message.md "$(cat docs/research/04_astra_items123/brief.md)" > docs/research/04_astra_items123/run.log 2>&1

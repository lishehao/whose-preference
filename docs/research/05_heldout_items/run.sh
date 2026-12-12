#!/bin/zsh
cd ~/coffee-experiment/items6_work
codex exec -m gpt-6.3-astra -c model_reasoning_effort=high --skip-git-repo-check -s danger-full-access -C ~/coffee-experiment/items6_work -o docs/research/05_heldout_items/final_message.md "$(cat docs/research/05_heldout_items/brief.md)" > docs/research/05_heldout_items/run.log 2>&1

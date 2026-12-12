#!/bin/bash
# Live Phase B only. Run from this checkout with both API keys already exported.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
D=data_heldout
R=results/heldout
M="$HOME/coffee-experiment-models"
base=http://127.0.0.1:8080
server_pid=''
runner_pid=''

# Fail closed before any inference. Recheck before each paid stage.
"$PY" -m src.heldout --data-dir "$D" --check-budget
: "${ANTHROPIC_API_KEY:?Export ANTHROPIC_API_KEY}" "${OPENAI_API_KEY:?Export OPENAI_API_KEY}"
command -v llama-server >/dev/null
command -v curl >/dev/null

stop_child() {
    local pid="$1" i
    if [[ -n "$pid" ]]; then
        kill "$pid" 2>/dev/null || true
        for i in {1..10}; do
            kill -0 "$pid" 2>/dev/null || break
            sleep 1
        done
        kill -KILL "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    fi
}
cleanup() {
    stop_child "$runner_pid"
    runner_pid=''
    stop_child "$server_pid"
    server_pid=''
}
trap cleanup EXIT
trap 'exit 130' INT TERM

serve() {
    local i
    # Never reuse or kill an unrelated local server.
    if "$PY" -c 'import socket; socket.create_connection(("127.0.0.1",8080),1)' 2>/dev/null; then
        echo 'Port 8080 is busy. Stopping.' >&2
        exit 1
    fi
    env -u OPENAI_API_KEY -u ANTHROPIC_API_KEY llama-server -m "$M/$gguf" --jinja "$@" \
        -c 32768 -np 4 -ngl 99 --port 8080 --host 127.0.0.1 >>"$D/server.log" 2>&1 &
    server_pid=$!
    for i in {1..90}; do
        kill -0 "$server_pid" 2>/dev/null || return 1
        if curl -q --noproxy '*' -fs --max-time 2 "$base/health" | grep -q ok; then
            return 0
        fi
        sleep 2
    done
    return 1
}

local_attempt() {
    local last=-1 idle=0 n
    serve "$@" || return 1
    env -u OPENAI_API_KEY -u ANTHROPIC_API_KEY "$PY" -m src.run_subject \
        --phase main --data-dir "$D" --results-dir "$R" --model "$model" --llama-url "$base" \
        --concurrency 4 --snapshot "$snapshot" >>"$D/$model.log" 2>&1 &
    runner_pid=$!
    while kill -0 "$runner_pid" 2>/dev/null; do
        sleep 10
        n=0
        if [[ -f "$out" ]]; then n=$(wc -l < "$out"); fi
        if (( n == last )); then idle=$((idle+1)); else last=$n; idle=0; fi
        if (( idle >= 48 )); then return 1; fi
    done
    local rc=0
    wait "$runner_pid" || rc=$?
    runner_pid=''
    return "$rc"
}

for model in llama3.1-8b qwen3-8b; do
    if [[ "$model" = qwen3-8b ]]; then
        gguf=Qwen3-8B-Q8_0.gguf
        checksum=qwen.sha256
        set -- --chat-template-kwargs '{"enable_thinking": false}'
    else
        gguf=Meta-Llama-3.1-8B-Instruct-Q8_0.gguf
        checksum=llama.sha256
        set --
    fi
    [[ -r "$M/$gguf" && -s "$M/$checksum" ]] || { echo "Missing $gguf or $checksum" >&2; exit 1; }
    snapshot="$gguf sha256:$(cat "$M/$checksum")"
    out="$D/replies/main/$model.jsonl"
    for attempt in {1..20}; do
        echo "$model attempt $attempt"
        if local_attempt "$@"; then cleanup; break; fi
        cleanup
        if (( attempt == 20 )); then echo "Failed $model" >&2; exit 1; fi
    done
done
"$PY" -m src.heldout --data-dir "$D" --check-budget
env -u OPENAI_API_KEY "$PY" -m src.run_subject --phase main --model claude-haiku-5-5 \
    --haiku-provider-defaults --data-dir "$D" --results-dir "$R" --concurrency 4
"$PY" -m src.heldout --data-dir "$D" --check-budget --require-replies
env -u ANTHROPIC_API_KEY "$PY" -m src.judge --phase main --data-dir "$D" --seed 41082 --concurrency 4
"$PY" -m src.heldout_analysis --data-dir "$D" --results-dir "$R"

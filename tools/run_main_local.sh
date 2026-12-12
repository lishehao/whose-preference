#!/bin/bash
# Runs the two local models over both profiles, restarting llama-server on stalls.
cd "$(dirname "$0")/.."
M=~/coffee-experiment-models
serve() {
  pkill -f llama-server; sleep 3; pkill -9 -f llama-server; sleep 1
  if [ "$1" = qwen3-8b ]; then
    nohup llama-server -m $M/Qwen3-8B-Q8_0.gguf --jinja --chat-template-kwargs '{"enable_thinking": false}' -c 32768 -np 4 -ngl 99 --port 8080 --host 127.0.0.1 >> $M/server_main.log 2>&1 &
  else
    nohup llama-server -m $M/Meta-Llama-3.1-8B-Instruct-Q8_0.gguf --jinja -c 32768 -np 4 -ngl 99 --port 8080 --host 127.0.0.1 >> $M/server_main.log 2>&1 &
  fi
  for i in $(seq 1 90); do curl -s 127.0.0.1:8080/health | grep -q ok && return 0; sleep 2; done
  return 1
}
snap() { [ "$1" = qwen3-8b ] && echo "Qwen3-8B-Q8_0.gguf sha256:$(cat $M/qwen.sha256)" || echo "Meta-Llama-3.1-8B-Instruct-Q8_0.gguf sha256:$(cat $M/llama.sha256)"; }
for model in llama3.1-8b qwen3-8b; do
  for D in data data_convo; do
    out=$D/replies/main/$model.jsonl
    for attempt in $(seq 1 20); do
      n=$(cat $out 2>/dev/null | wc -l | tr -d ' ')
      [ "$n" -ge 9000 ] && break
      serve $model || { echo "$(date) $model server failed"; continue; }
      .venv/bin/python -m src.run_subject --phase main --data-dir $D --model $model --concurrency 4 --snapshot "$(snap $model)" >> $D/main_$model.log 2>&1 &
      rp=$!; last=-1; idle=0
      while kill -0 $rp 2>/dev/null; do
        sleep 30; n=$(cat $out 2>/dev/null | wc -l | tr -d ' ')
        if [ "$n" = "$last" ]; then idle=$((idle+1)); else idle=0; last=$n; fi
        if [ $idle -ge 16 ]; then echo "$(date) $model $D stalled at $n, restarting"; kill $rp; sleep 5; kill -9 $rp 2>/dev/null; rm -f $out.lock; break; fi
      done
      echo "$(date) $model $D attempt $attempt ended at $(cat $out | wc -l | tr -d ' ')"
    done
  done
done
pkill -f llama-server
echo "$(date) LOCAL DONE"; wc -l data/replies/main/*.jsonl data_convo/replies/main/*.jsonl

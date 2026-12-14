#!/bin/bash
set -u
LOG=/workspace/music-pipeline-20261210-rock/incremental/loop.log
echo "[$(date '+%F %T')] loop start" >> "$LOG"
while true; do
  python3 /workspace/music-pipeline-20261210-rock/incremental/publish_ready.py >> "$LOG" 2>&1 || echo "[$(date '+%F %T')] publish_ready exit=$?" >> "$LOG"
  pub=$(python3 -c 'import json; from pathlib import Path; p=Path("/workspace/music-pipeline-20261210-rock/incremental/published.json"); print(len(json.loads(p.read_text()).get("published",[])) if p.exists() else 0)')
  echo "[$(date '+%F %T')] published_total=$pub" >> "$LOG"
  if [[ "$pub" -ge 200 ]]; then
    echo "[$(date '+%F %T')] all 200 published" >> "$LOG"
    break
  fi
  sleep 90
done

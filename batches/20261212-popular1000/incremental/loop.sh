#!/usr/bin/env bash
set -euo pipefail
cd /workspace/music-pipeline-20261212-popular1000/incremental
while true; do
  python3 -u publish_via_oracle.py >> publish.log 2>&1 || true
  pub=$(python3 -c "import json;print(len(json.load(open('published.json')).get('published') or []))")
  echo "$(date '+%F %T') loop published=$pub" >> loop.log
  if [[ "$pub" -ge 1000 ]]; then
    echo "$(date '+%F %T') done" >> loop.log
    break
  fi
  sleep 45
done

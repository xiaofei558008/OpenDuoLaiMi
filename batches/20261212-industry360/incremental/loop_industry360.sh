#!/usr/bin/env bash
set -uo pipefail
cd /workspace/music-pipeline-20261212-industry360/incremental
while true; do
  python3 -u publish_industry360.py >> publish.log 2>&1 || true
  pub=$(python3 -c "import json;from pathlib import Path;p=Path('published.json');print(len(json.load(open(p)).get('published') or []) if p.exists() else 0)")
  echo "$(date '+%F %T') loop published=$pub" >> loop.log
  if [[ "$pub" -ge 360 ]]; then
    echo "$(date '+%F %T') done" >> loop.log
    break
  fi
  sleep 60
done

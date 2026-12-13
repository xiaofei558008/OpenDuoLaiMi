#!/usr/bin/env bash
# Kill a publish attempt that has been stuck for more than 8 minutes.
while true; do
  pid=$(pgrep -f 'python3 -u publish_via_oracle.py' | head -n 1 || true)
  if [[ -n "${pid}" ]]; then
    et=$(ps -o etimes= -p "$pid" | tr -d ' ')
    if [[ -n "${et}" && "$et" -gt 480 ]]; then
      echo "$(date '+%F %T') watchdog kill pid=$pid etimes=$et" >> /workspace/music-pipeline-20261212-popular1000/incremental/watchdog.log
      kill "$pid" 2>/dev/null || true
      sleep 5
      kill -9 "$pid" 2>/dev/null || true
    fi
  fi
  if ! pgrep -f 'incremental/loop.sh|bash ./loop.sh' >/dev/null; then
    pub=$(python3 -c "import json;print(len(json.load(open('/workspace/music-pipeline-20261212-popular1000/incremental/published.json')).get('published') or []))")
    if [[ "$pub" -ge 1000 ]]; then
      exit 0
    fi
  fi
  sleep 30
done

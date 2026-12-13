#!/bin/bash
set -uo pipefail
LOG=/workspace/music-pipeline-20261210/monitor.log
STATUS=/workspace/music-pipeline-20261210/status.json
AD="python3 /workspace/autodl-deploy/ad.py"
echo "[$(date '+%F %T %Z')] monitor start" | tee -a "$LOG"
last_done=0
stall_since=$(date +%s)
while true; do
  out=$($AD run 'echo DONE=$(ls /root/autodl-tmp/opendoremi-autodl-pipeline/out/*.meta.json 2>/dev/null | wc -l); pgrep -f scripts/03_generate_pop.py | grep -v grep >/dev/null && echo RUN=1 || echo RUN=0; nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader; df -h /root/autodl-tmp | tail -1; tail -2 /root/autodl-tmp/logs/orchestrate.out 2>/dev/null; grep -E "OK |ERR " /root/autodl-tmp/logs/batch_generate.log 2>/dev/null | tail -3' 90 2>/dev/null | sed 's/\[exit=.*\]//')
  done=$(echo "$out" | sed -n 's/^DONE=//p' | head -1)
  run=$(echo "$out" | sed -n 's/^RUN=//p' | head -1)
  now=$(date +%s)
  if [[ -n "$done" && "$done" -gt "$last_done" ]]; then
    last_done=$done
    stall_since=$now
  fi
  echo "[$(date '+%F %T %Z')] done=${done:-?} run=${run:-?} stall_s=$((now-stall_since))" | tee -a "$LOG"
  echo "$out" | tee -a "$LOG" >/dev/null
  python3 - <<PY
import json,time
json.dump({"done":"$done","run":"$run","stall_s":$((now-stall_since)),"updated":time.strftime("%Y-%m-%dT%H:%M:%S+08:00")}, open("$STATUS","w"), ensure_ascii=False, indent=2)
PY
  # complete
  if [[ "${done:-0}" -ge 200 && "${run:-1}" == "0" ]]; then
    echo COMPLETE | tee -a "$LOG"
    echo complete > /workspace/music-pipeline-20261210/PHASE
    break
  fi
  # batch ended early
  if [[ "${run:-1}" == "0" && "${done:-0}" -gt 0 && $((now-stall_since)) -gt 120 ]]; then
    # allow 2 min after process exit
    echo BATCH_EXIT_DONE=$done | tee -a "$LOG"
    echo batch_exit > /workspace/music-pipeline-20261210/PHASE
    break
  fi
  # stall 45 min no new song while still running
  if [[ "${run:-0}" == "1" && $((now-stall_since)) -gt 2700 ]]; then
    echo STALL_GENERATE | tee -a "$LOG"
    echo stall > /workspace/music-pipeline-20261210/PHASE
    break
  fi
  sleep 180
done
echo "[$(date '+%F %T %Z')] monitor end phase=$(cat /workspace/music-pipeline-20261210/PHASE)" | tee -a "$LOG"

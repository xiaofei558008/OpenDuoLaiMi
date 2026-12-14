#!/bin/bash
# Wait until literary 500 generation has finished, then run the LM/DiT overlap trial.
# Does not publish, does not shut down AutoDL, does not start popular 1000, keeps hold flag.
set -u
DIR=/workspace/lm-dit-overlap-trial
LOG=$DIR/wait_and_run.log
ADW=$DIR/adw.py
log() { echo "$(date '+%F %T') $*" >> "$LOG"; }
log "waiter start"
deadline=$(( $(date +%s) + 4*3600 ))
while true; do
  if [ ! -f /workspace/music-pipeline-20261212-lit500/incremental/hold_shutdown.flag ]; then
    log "hold flag missing; not running trial"
    exit 4
  fi
  status=$(python3 "$ADW" run 'P=/root/autodl-tmp/opendoremi-autodl-pipeline; echo META=$(ls $P/out_lit500/*.meta.json 2>/dev/null | wc -l); if ps -eo pid,args | grep "[p]ython" | grep -q "03_generate_pop\.py"; then echo GEN=running; else echo GEN=stopped; fi; if ps -eo pid,args | grep "[p]ython" | grep -q "lmdit_overlap_trial"; then echo TRIAL=running; else echo TRIAL=idle; fi' 60 2>>"$LOG" || true)
  meta=$(echo "$status" | awk -F= '/^META=/{print $2}')
  gen=$(echo "$status" | awk -F= '/^GEN=/{print $2}')
  trial=$(echo "$status" | awk -F= '/^TRIAL=/{print $2}')
  log "meta=${meta:-?} gen=${gen:-?} trial=${trial:-?}"
  if [ "${meta:-0}" -ge 500 ] && [ "${gen:-}" = "stopped" ] && [ "${trial:-}" = "idle" ]; then
    log "ready; starting trial"
    python3 "$ADW" run 'cd /root/autodl-tmp/opendoremi-autodl-pipeline && bash scripts/run_lmdit_trial.sh' 1500 > "$DIR/trial_output.txt" 2>&1
    rc=$?
    log "trial finished rc=$rc"
    exit $rc
  fi
  if [ "$(date +%s)" -ge "$deadline" ]; then
    log "deadline reached without ready state"
    exit 5
  fi
  sleep 120
done

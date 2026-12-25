#!/bin/bash
set -uo pipefail
export PATH=/root/autodl-tmp/ACE-Step-1.5/.venv/bin:/root/miniconda3/bin:$PATH
export HF_ENDPOINT=https://hf-mirror.com
export ACE_ROOT=/root/autodl-tmp/ACE-Step-1.5
PIPE=/root/autodl-tmp/opendoremi-autodl-pipeline
ACE=/root/autodl-tmp/ACE-Step-1.5
LOG=/root/autodl-tmp/logs
STATUS=$LOG/orchestrate_status.json
mkdir -p "$LOG" "$PIPE/out"
PY=/root/autodl-tmp/ACE-Step-1.5/.venv/bin/python

write_status() {
  "$PY" - "$STATUS" <<'PY'
import json,sys,time
from pathlib import Path
p=Path(sys.argv[1])
cur={}
if p.exists():
  try: cur=json.loads(p.read_text())
  except Exception: cur={}
# merge from env-like argv after path: key=value pairs not used; instead stdin json line
line=sys.stdin.read().strip()
if line:
  cur.update(json.loads(line))
cur["updated_at"]=time.strftime("%Y-%m-%dT%H:%M:%S+08:00")
p.write_text(json.dumps(cur,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps(cur,ensure_ascii=False))
PY
}

echo "{\"phase\":\"wait_models\"}" | write_status >/dev/null

need=(
  "$ACE/checkpoints/vae/diffusion_pytorch_model.safetensors"
  "$ACE/checkpoints/Qwen3-Embedding-0.6B/model.safetensors"
  "$ACE/checkpoints/acestep-v15-xl-sft/model-00001-of-00004.safetensors"
  "$ACE/checkpoints/acestep-v15-xl-sft/model-00002-of-00004.safetensors"
  "$ACE/checkpoints/acestep-v15-xl-sft/model-00003-of-00004.safetensors"
  "$ACE/checkpoints/acestep-v15-xl-sft/model-00004-of-00004.safetensors"
  "$ACE/checkpoints/acestep-5Hz-lm-4B/model-00001-of-00002.safetensors"
  "$ACE/checkpoints/acestep-5Hz-lm-4B/model-00002-of-00002.safetensors"
)

last_bytes=0
stall_since=$(date +%s)
while true; do
  ok=1
  for f in "${need[@]}"; do
    [[ -s "$f" ]] || ok=0
  done
  if [[ $ok -eq 1 ]]; then
    echo "[$(date '+%F %T')] models ready"
    break
  fi
  bytes=$(du -sb "$ACE/checkpoints" 2>/dev/null | awk '{print $1}')
  now=$(date +%s)
  if [[ "$bytes" -gt "$last_bytes" ]]; then
    last_bytes=$bytes
    stall_since=$now
  fi
  # 30 min stall
  if (( now - stall_since > 1800 )); then
    echo "{\"phase\":\"stalled_download\",\"bytes\":$bytes,\"reason\":\"download no growth 30min\"}" | write_status
    echo STALL_DOWNLOAD
    exit 42
  fi
  # also wait for download python still alive OR completed
  if ! pgrep -f "/python -u -" >/dev/null && [[ $ok -eq 0 ]]; then
    # download process died early
    echo "{\"phase\":\"download_dead\",\"bytes\":$bytes}" | write_status
    # give a short grace then fail if still incomplete
    sleep 60
    ok2=1
    for f in "${need[@]}"; do [[ -s "$f" ]] || ok2=0; done
    if [[ $ok2 -eq 0 ]]; then
      echo DOWNLOAD_DEAD
      exit 43
    fi
  fi
  echo "[$(date '+%F %T')] waiting models bytes=$bytes stall_s=$((now-stall_since))"
  sleep 60
done

# sync model code
cd "$ACE"
$PY - <<'PY'
from acestep.model_downloader import _sync_model_code_files
from pathlib import Path
print("sync", _sync_model_code_files("acestep-v15-xl-sft", Path("checkpoints")))
PY

du -sh "$ACE/checkpoints" "$ACE/checkpoints"/* | tee "$LOG/checkpoints_du.txt"
df -h /root/autodl-tmp / | tee "$LOG/disk_before_gen.txt"
echo "{\"phase\":\"smoke\",\"profile\":\"hq_48g\"}" | write_status >/dev/null

cd "$PIPE"
echo "[$(date '+%F %T')] SMOKE"
if ! $PY scripts/03_generate_pop.py --jobs data/jobs.today.json --live --limit 1 >"$LOG/smoke_generate.log" 2>&1; then
  echo "{\"phase\":\"smoke_failed\"}" | write_status >/dev/null
  tail -80 "$LOG/smoke_generate.log"
  exit 44
fi
$PY - <<'PY'
from pathlib import Path
import json, subprocess
jobs=json.loads(Path('data/jobs.today.json').read_text())
jid=jobs[0]['id']
out=Path('out')
for p in [out/f'{jid}.meta.json', out/f'{jid}_a.mp3', out/f'{jid}_a.opus']:
  assert p.exists(), p
  print('ok', p, p.stat().st_size)
for p in [out/f'{jid}_a.mp3', out/f'{jid}_a.opus']:
  d=subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','default=nk=1:nw=1',str(p)], text=True).strip()
  print(p.name, 'dur', d)
print('SMOKE_OK')
PY
echo "{\"phase\":\"batch\",\"smoke\":\"ok\"}" | write_status >/dev/null

# batch with stall watchdog in background
echo "[$(date '+%F %T')] BATCH"
$PY scripts/03_generate_pop.py --jobs data/jobs.today.json --live >"$LOG/batch_generate.log" 2>&1 &
BPID=$!
echo $BPID > "$LOG/batch.pid"

last_done=$(ls "$PIPE/out"/*.meta.json 2>/dev/null | wc -l)
stall_since=$(date +%s)
while kill -0 $BPID 2>/dev/null; do
  done_n=$(ls "$PIPE/out"/*.meta.json 2>/dev/null | wc -l)
  now=$(date +%s)
  if [[ "$done_n" -gt "$last_done" ]]; then
    last_done=$done_n
    stall_since=$now
  fi
  echo "{\"phase\":\"batch\",\"done\":$done_n,\"pid\":$BPID}" | write_status >/dev/null
  if (( now - stall_since > 2700 )); then
    echo "[$(date '+%F %T')] BATCH STALL done=$done_n"
    kill $BPID 2>/dev/null || true
    wait $BPID 2>/dev/null || true
    echo "{\"phase\":\"stalled_generate\",\"done\":$done_n}" | write_status >/dev/null
    exit 45
  fi
  sleep 60
done
wait $BPID
BEC=$?
done_n=$(ls "$PIPE/out"/*.meta.json 2>/dev/null | wc -l)
echo "{\"phase\":\"batch_exit\",\"done\":$done_n,\"exit\":$BEC}" | write_status >/dev/null
echo "[$(date '+%F %T')] BATCH exit=$BEC done=$done_n"
exit $BEC

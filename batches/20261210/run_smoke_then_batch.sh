#!/bin/bash
set -euo pipefail
export PATH=/root/autodl-tmp/ACE-Step-1.5/.venv/bin:$PATH
export HF_ENDPOINT=https://hf-mirror.com
export ACE_ROOT=/root/autodl-tmp/ACE-Step-1.5
PIPE=/root/autodl-tmp/opendoremi-autodl-pipeline
ACE=/root/autodl-tmp/ACE-Step-1.5
LOG=/root/autodl-tmp/logs
mkdir -p "$LOG" "$PIPE/out"

# wait for models
need=(
  "$ACE/checkpoints/vae/diffusion_pytorch_model.safetensors"
  "$ACE/checkpoints/Qwen3-Embedding-0.6B/model.safetensors"
  "$ACE/checkpoints/acestep-v15-xl-sft/model-00001-of-00004.safetensors"
  "$ACE/checkpoints/acestep-v15-xl-sft/model-00004-of-00004.safetensors"
  "$ACE/checkpoints/acestep-5Hz-lm-4B/model-00001-of-00002.safetensors"
  "$ACE/checkpoints/acestep-5Hz-lm-4B/model-00002-of-00002.safetensors"
)
echo "[$(date '+%F %T')] waiting for checkpoints..."
while true; do
  ok=1
  for f in "${need[@]}"; do
    if [[ ! -s "$f" ]]; then ok=0; break; fi
  done
  if [[ $ok -eq 1 ]]; then break; fi
  sleep 30
done
echo "[$(date '+%F %T')] checkpoints ready"
du -sh "$ACE/checkpoints" "$ACE/checkpoints"/* || true
df -h /root/autodl-tmp /

cd "$PIPE"
# smoke: 1 song
echo "[$(date '+%F %T')] SMOKE start"
/root/autodl-tmp/ACE-Step-1.5/.venv/bin/python scripts/03_generate_pop.py \
  --jobs data/jobs.today.json --live --limit 1 \
  > "$LOG/smoke_generate.log" 2>&1 || {
    echo SMOKE_FAIL
    tail -100 "$LOG/smoke_generate.log"
    exit 1
  }
# verify outputs
python - <<'PY'
from pathlib import Path
import json
jobs=json.loads(Path('data/jobs.today.json').read_text())
jid=jobs[0]['id']
out=Path('out')
need=[out/f'{jid}.meta.json', out/f'{jid}_a.mp3', out/f'{jid}_a.opus']
# wav may be deleted by patch
missing=[str(p) for p in need if not p.exists()]
print('smoke id', jid)
print('missing', missing)
assert not missing, missing
# ffmpeg self-check already done by generator; quick ffprobe
import subprocess
for p in [out/f'{jid}_a.mp3', out/f'{jid}_a.opus']:
  d=subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','default=nk=1:nw=1',str(p)], text=True).strip()
  print(p.name, 'duration', d, 'size', p.stat().st_size)
print('SMOKE_OK')
PY

echo "[$(date '+%F %T')] BATCH start 200"
/root/autodl-tmp/ACE-Step-1.5/.venv/bin/python scripts/03_generate_pop.py \
  --jobs data/jobs.today.json --live \
  > "$LOG/batch_generate.log" 2>&1
echo "[$(date '+%F %T')] BATCH exit=$?"

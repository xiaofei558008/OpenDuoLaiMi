#!/bin/bash
set -euo pipefail
export PATH=/root/autodl-tmp/ACE-Step-1.5/.venv/bin:/root/miniconda3/bin:$PATH
PY=/root/autodl-tmp/ACE-Step-1.5/.venv/bin/python
PIPE=/root/autodl-tmp/opendoremi-autodl-pipeline

# stop batch + orchestrator watchdog
pkill -f "scripts/03_generate_pop.py" || true
pkill -f orchestrate_finish.sh || true
sleep 3

# clean leftover tmp wavs
rm -f "$PIPE/out/tmp"/*.wav || true

$PY << 'PY'
from pathlib import Path
p = Path("/root/autodl-tmp/opendoremi-autodl-pipeline/scripts/03_generate_pop.py")
t = p.read_text()
# 1) force batch_size to number of takes
old_bs = """    gcfg = GenerationConfig(
        batch_size=int(profile.get("batch_size", 4)),
        audio_format="wav",
        use_random_seed=True,
        allow_lm_batch=True,
    )"""
new_bs = """    takes = cfg.get("generate", {}).get("takes", ["a", "b"])
    gcfg = GenerationConfig(
        batch_size=max(1, len(takes)),
        audio_format="wav",
        use_random_seed=True,
        allow_lm_batch=True,
    )"""
if "batch_size=max(1, len(takes))" not in t:
    if old_bs not in t:
        raise SystemExit("batch_size block not found")
    t = t.replace(old_bs, new_bs, 1)
    print("patched batch_size")
else:
    print("batch_size already patched")

# 2) after encoding loop, clean tmp_dir wav leftovers
needle = """    meta = {\"job\": job, \"seeds\": [a.get(\"params\", {}).get(\"seed\") for a in result.audios], \"profile\": profile_name}
    (out_dir / f\"{job['id']}.meta.json\").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding=\"utf-8\")
"""
insert = """    meta = {\"job\": job, \"seeds\": [a.get(\"params\", {}).get(\"seed\") for a in result.audios], \"profile\": profile_name}
    (out_dir / f\"{job['id']}.meta.json\").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding=\"utf-8\")
    # free disk: remove leftover tmp wavs from unused batch slots
    for leftover in tmp_dir.glob(\"*.wav\"):
        try:
            leftover.unlink()
        except Exception:
            pass
"""
if "leftover in tmp_dir.glob" not in t:
    if needle not in t:
        raise SystemExit("meta block not found")
    t = t.replace(needle, insert, 1)
    print("patched tmp cleanup")
else:
    print("tmp cleanup already patched")

# remove duplicate takes= line if we introduced double assignment earlier in function
# the original run_one_live had takes= later; keep that for encode loop
p.write_text(t)
print("ok")
PY

# also set config takes to only a to halve storage (publish uses _a)
$PY << 'PY'
from pathlib import Path
import re
p=Path("/root/autodl-tmp/opendoremi-autodl-pipeline/config.yaml")
t=p.read_text()
t2=re.sub(r'takes:\s*\["a",\s*"b"\]', 'takes: ["a"]', t)
if t2!=t:
    p.write_text(t2); print("config takes -> [a]")
else:
    print("config takes unchanged or already [a]")
PY

# restart batch only (models ready); use a slim watcher
nohup /bin/bash -lc '
export PATH=/root/autodl-tmp/ACE-Step-1.5/.venv/bin:$PATH
export HF_ENDPOINT=https://hf-mirror.com
export ACE_ROOT=/root/autodl-tmp/ACE-Step-1.5
PIPE=/root/autodl-tmp/opendoremi-autodl-pipeline
LOG=/root/autodl-tmp/logs
cd "$PIPE"
echo "[$(date)] BATCH resume" >> "$LOG/orchestrate.out"
/root/autodl-tmp/ACE-Step-1.5/.venv/bin/python scripts/03_generate_pop.py --jobs data/jobs.today.json --live > "$LOG/batch_generate.log" 2>&1 &
BPID=$!
echo $BPID > "$LOG/batch.pid"
last=$(ls out/*.meta.json 2>/dev/null | wc -l)
stall=$(date +%s)
while kill -0 $BPID 2>/dev/null; do
  n=$(ls out/*.meta.json 2>/dev/null | wc -l)
  now=$(date +%s)
  if [ "$n" -gt "$last" ]; then last=$n; stall=$now; fi
  echo "[$(date)] done=$n" >> "$LOG/orchestrate.out"
  if [ $((now-stall)) -gt 2700 ]; then
    echo STALL >> "$LOG/orchestrate.out"
    kill $BPID || true
    exit 45
  fi
  sleep 60
done
wait $BPID
echo "[$(date)] BATCH exit=$?" >> "$LOG/orchestrate.out"
' > /root/autodl-tmp/logs/watcher.out 2>&1 &
echo watcher=$!
sleep 8
pgrep -af "03_generate|BATCH resume" | grep -v bash | head
ls /root/autodl-tmp/opendoremi-autodl-pipeline/out/tmp 2>/dev/null | wc -l
df -h /root/autodl-tmp
tail -5 /root/autodl-tmp/logs/orchestrate.out

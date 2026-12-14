#!/bin/bash
echo HOST $(hostname) DATE $(date '+%F %T')
echo '=== GPU ==='
nvidia-smi --query-gpu=name,utilization.gpu,memory.used,memory.total --format=csv,noheader 2>&1
echo '=== GPU procs ==='
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader 2>&1
echo '=== gen procs ==='
ps -eo pid,etime,pcpu,cmd | grep -E '[0]3_generate|[p]opular|[l]mdit|generate_pop' || true
echo '=== trial logs ==='
ls -la /root/autodl-tmp/opendoremi-autodl-pipeline/logs/lmdit_trial/ 2>&1 | head -40
echo '=== trial tails ==='
for f in /root/autodl-tmp/opendoremi-autodl-pipeline/logs/lmdit_trial/*; do
  [ -f "$f" ] || continue
  echo "-- $f"
  tail -c 800 "$f" 2>/dev/null | tr '\r' '\n' | tail -6
done
echo '=== popular out ==='
ls -ld /root/out_space/out_popular1000 /root/autodl-tmp/opendoremi-autodl-pipeline/out_popular1000 2>&1
OUT=/root/out_space/out_popular1000
if [ -d "$OUT" ]; then
  echo OUT_TOP $(find "$OUT" -mindepth 1 -maxdepth 1 | wc -l)
  echo OUT_DIRS $(find "$OUT" -mindepth 1 -maxdepth 1 -type d | wc -l)
  ls -lt "$OUT" | head -6
fi
echo '=== done markers? ==='
find /root/out_space/out_popular1000 -maxdepth 2 -type f \( -name '*.opus' -o -name '*.mp3' -o -name '*.wav' -o -name '*.flac' -o -name 'meta.json' \) 2>/dev/null | awk -F. '{print $NF}' | sort | uniq -c
echo '=== hold remote ==='
find /root -name hold_shutdown.flag 2>/dev/null | head
echo '=== disk ==='
df -h / /root/autodl-tmp 2>&1

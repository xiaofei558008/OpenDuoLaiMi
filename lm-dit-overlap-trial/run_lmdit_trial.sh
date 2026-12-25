#!/bin/bash
# LM/DiT overlap trial runner. Run ONLY after literary 500 generation has finished.
# Does not publish, does not touch scripts/03_generate_pop.py, does not shut down AutoDL,
# does not start popular 1000.
set -u
P=/root/autodl-tmp/opendoremi-autodl-pipeline
PY=/root/autodl-tmp/ACE-Step-1.5/.venv/bin/python
cd "$P" || exit 2
IDS="${IDS:-leo_201,leo_202,leo_203}"   # 3 songs: song 1 un-overlapped, songs 2-3 use prefetched LM

if ps -eo pid,args | grep '[p]ython' | grep -q '03_generate_pop\.py'; then
  echo "NOT READY: live generator still running"; ps -eo pid,args | grep '[p]ython' | grep '03_generate_pop'; exit 3
fi
DONE=$(ls out_lit500/*.meta.json 2>/dev/null | wc -l)
echo "lit500 meta count: $DONE"
if [ "$DONE" -lt 500 ]; then echo "NOT READY: literary generation meta count $DONE < 500"; exit 3; fi
if ps -eo pid,args | grep '[p]ython' | grep -q 'lmdit_overlap_trial'; then echo "trial already running"; exit 3; fi

T=logs/lmdit_trial; mkdir -p "$T"
rm -rf out_lmdit_trial_baseline out_lmdit_trial_overlap

gpu_start() { nvidia-smi --query-gpu=timestamp,utilization.gpu,memory.used --format=csv,noheader -lms 1000 > "$1" 2>/dev/null & echo $!; }
gpu_stop() { kill "$1" 2>/dev/null; wait "$1" 2>/dev/null; }

echo "=== baseline (sequential, same code path) ==="
G=$(gpu_start "$T/gpu_baseline.csv")
"$PY" -u scripts/03_generate_pop.lmdit_overlap_trial.py --config config.lit500.yaml --jobs data/jobs.lit500.json \
  --out-dir out_lmdit_trial_baseline --mode baseline --ids "$IDS" > "$T/baseline.log" 2>&1
echo "baseline rc=$?"; gpu_stop "$G"
grep TRIAL_SUMMARY "$T/baseline.log"

echo "=== overlap (LM of next song during DiT of current) ==="
G=$(gpu_start "$T/gpu_overlap.csv")
"$PY" -u scripts/03_generate_pop.lmdit_overlap_trial.py --config config.lit500.yaml --jobs data/jobs.lit500.json \
  --out-dir out_lmdit_trial_overlap --mode overlap --ids "$IDS" > "$T/overlap.log" 2>&1
echo "overlap rc=$?"; gpu_stop "$G"
grep TRIAL_SUMMARY "$T/overlap.log"

echo "=== validation ==="
"$PY" - <<'PYEOF'
import json, hashlib, subprocess
from pathlib import Path
for mode in ("baseline", "overlap"):
    d = Path(f"out_lmdit_trial_{mode}")
    rows, hashes = [], {}
    for meta in sorted(d.glob("*.meta.json")):
        jid = meta.name[:-10]
        r = {"id": jid, "lm_replayed": json.loads(meta.read_text()).get("lm_replayed")}
        for ext in ("mp3", "opus"):
            f = d / f"{jid}_a.{ext}"
            r[ext] = f.stat().st_size if f.exists() else None
            if f.exists():
                out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout.strip()
                r[ext + "_dur"] = out
                hashes.setdefault(hashlib.md5(f.read_bytes()).hexdigest(), []).append(f.name)
        rows.append(r)
    dup = {h: v for h, v in hashes.items() if len(v) > 1}
    s = d / f"trial_summary_{mode}.json"
    summ = json.loads(s.read_text()) if s.exists() else {}
    print(mode, "files:", json.dumps(rows, ensure_ascii=False))
    print(mode, "duplicate_audio:", dup or "none")
    print(mode, "timing:", {k: summ.get(k) for k in ("gen_wall_s", "gen_plus_encode_wall_s", "s_per_song_gen", "songs_per_hour_gen", "per_song_loop_s", "encode_errors", "torch_peak_alloc_mib", "torch_peak_reserved_mib")})
    if mode == "overlap":
        print(mode, "events:", json.dumps(summ.get("events"), ensure_ascii=False))
PYEOF

for m in baseline overlap; do
  f="$T/gpu_$m.csv"
  echo "GPU $m: samples=$(wc -l < "$f") mean_util=$(awk -F', ' '{s+=$2; n++} END {if (n) printf "%.1f", s/n}' "$f") max_mem=$(awk -F', ' '{gsub(/ MiB/,"",$3); if ($3>m) m=$3} END {print m}' "$f") util_hist=$(awk -F', ' '{b=int($2/10)*10; c[b]++} END {for (b=0;b<=100;b+=10) if (c[b]) printf "%d-%d:%d ", b, b+9, c[b]}' "$f")"
done
echo "Decision: keep overlap only if overlap throughput beats baseline (also compare steady state from events, excluding song 1) AND outputs are valid and distinct."

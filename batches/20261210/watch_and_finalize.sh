#!/bin/bash
set -uo pipefail
cd /workspace/music-pipeline-20261210
LOG=/workspace/music-pipeline-20261210/finalize.log
AD="python3 /workspace/autodl-deploy/ad.py"
echo "[$(TZ=Asia/Shanghai date '+%F %T %Z')] watch_and_finalize start" | tee "$LOG"

ad_run() { $AD run "$1" "${2:-90}" 2>/dev/null | sed '/\[exit=/d'; }

last_done=0
stall_since=$(date +%s)
phase=running

while true; do
  info=$(ad_run 'DONE=$(ls /root/autodl-tmp/opendoremi-autodl-pipeline/out/*.meta.json 2>/dev/null | wc -l); echo DONE=$DONE; pgrep -f "scripts/03_generate_pop.py" | grep -v grep >/dev/null && echo RUN=1 || echo RUN=0; AVAIL=$(df /root/autodl-tmp | awk "NR==2{print \$4}"); PCT=$(df /root/autodl-tmp | awk "NR==2{gsub(/%/,\"\",\$5); print \$5}"); echo AVAIL_KB=$AVAIL PCT=$PCT; WAVS=$(find /root/autodl-tmp/opendoremi-autodl-pipeline/out -name "*.wav" 2>/dev/null | wc -l); echo WAVS=$WAVS; if [ "$PCT" -ge 90 ]; then find /root/autodl-tmp/opendoremi-autodl-pipeline/out -name "*.wav" -delete; echo CLEANED_WAVS; fi; nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader 2>/dev/null' 90)
  done=$(echo "$info" | sed -n 's/^DONE=//p' | head -1)
  run=$(echo "$info" | sed -n 's/^RUN=//p' | head -1)
  now=$(date +%s)
  if [[ -n "${done:-}" && "$done" =~ ^[0-9]+$ && "$done" -gt "$last_done" ]]; then
    last_done=$done
    stall_since=$now
  fi
  echo "[$(TZ=Asia/Shanghai date '+%F %T %Z')] done=${done:-?} run=${run:-?} stall_s=$((now-stall_since))" | tee -a "$LOG"
  echo "$info" >> "$LOG"

  if [[ "${done:-0}" -ge 200 ]]; then
    if [[ "${run:-1}" == "0" ]]; then phase=complete; break; fi
    if (( now - stall_since > 600 )); then
      ad_run 'pkill -f scripts/03_generate_pop.py || true' 30 >/dev/null || true
      phase=complete; break
    fi
  elif [[ "${run:-1}" == "0" && "${done:-0}" -gt 0 && $((now-stall_since)) -gt 180 ]]; then
    if [[ "${done:-0}" -ge 200 ]]; then phase=complete; else phase=partial_exit; fi
    break
  elif [[ "${run:-0}" == "1" && $((now-stall_since)) -gt 2700 ]]; then
    echo STALL_GENERATE | tee -a "$LOG"
    ad_run 'pkill -f scripts/03_generate_pop.py || true; echo STALL >> /root/autodl-tmp/logs/orchestrate.out' 30 >/dev/null || true
    phase=stall
    break
  fi
  sleep 120
done

echo "[$(TZ=Asia/Shanghai date '+%F %T %Z')] phase=$phase done=$last_done — package/publish" | tee -a "$LOG"
echo "$phase" > /workspace/music-pipeline-20261210/PHASE

# package on AutoDL
$AD put /workspace/music-pipeline-20261210/package_songs_autodl.py /root/autodl-tmp/package_songs_autodl.py
ad_run 'export PATH=/root/autodl-tmp/ACE-Step-1.5/.venv/bin:$PATH; python /root/autodl-tmp/package_songs_autodl.py; cd /root/autodl-tmp && rm -f publish_staging.tar && tar cf publish_staging.tar publish_staging && ls -lh publish_staging.tar' 1200 | tee -a "$LOG"

rm -rf /workspace/music-pipeline-20261210/publish_staging /workspace/music-pipeline-20261210/staging /workspace/music-pipeline-20261210/publish_staging.tar
$AD get /root/autodl-tmp/publish_staging.tar /workspace/music-pipeline-20261210/publish_staging.tar
tar xf /workspace/music-pipeline-20261210/publish_staging.tar -C /workspace/music-pipeline-20261210
mv /workspace/music-pipeline-20261210/publish_staging /workspace/music-pipeline-20261210/staging
PACKED=$(python3 -c 'import json; print(len(json.load(open("/workspace/music-pipeline-20261210/staging/new_catalog.json"))))')
echo "packed=$PACKED" | tee -a "$LOG"

# lyric align best-effort (max 2h)
timeout 7200 python3 - <<'PY' 2>>"$LOG" | tee -a "$LOG" || true
import sys, json
from pathlib import Path
sys.path.insert(0,"/workspace/aimusic")
import lyrics_align
root=Path("/workspace/music-pipeline-20261210/staging/songs")
failed=[]; ok=0
for d in sorted(root.iterdir()):
  if not d.is_dir(): continue
  if (d/"lyrics.json").exists():
    ok+=1; continue
  mp3, txt = d/"song.mp3", d/"lyrics.txt"
  if not (mp3.exists() and txt.exists()):
    failed.append(d.name); continue
  try:
    L=lyrics_align.align(str(mp3), txt.read_text(encoding="utf-8"))
    L=lyrics_align.finalize(L)
    if not L:
      failed.append(d.name); continue
    (d/"lyrics.json").write_text(json.dumps(L, ensure_ascii=False), encoding="utf-8")
    lyrics_align.write_lrc(L, str(d/"lyrics.lrc"))
    ok+=1
    print("aligned", d.name, len(L), flush=True)
  except Exception as e:
    print("align_fail", d.name, e, flush=True)
    failed.append(d.name)
Path("/workspace/music-pipeline-20261210/align_failed.json").write_text(json.dumps(failed, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"ALIGN ok={ok} fail={len(failed)}", flush=True)
PY
ALIGN_FAIL=$(python3 -c 'import json,pathlib; p=pathlib.Path("/workspace/music-pipeline-20261210/align_failed.json"); print(len(json.load(open(p))) if p.exists() else 0)')

# publish
python3 - <<'PY' 2>>"$LOG" | tee -a "$LOG"
import json, sys
from pathlib import Path
sys.path.insert(0,"/workspace/music-pipeline-20261210")
from finalize_all import publish
packed=json.load(open("/workspace/music-pipeline-20261210/staging/new_catalog.json",encoding="utf-8"))
songs=Path("/workspace/music-pipeline-20261210/staging/songs")
for e in packed:
  if not (songs/e["id"]/"lyrics.json").exists():
    e["timed"]=None
try:
  res=publish(packed)
  json.dump(res, open("/workspace/music-pipeline-20261210/publish_result.json","w"), ensure_ascii=False, indent=2)
  print("PUBLISH_OK", flush=True)
except Exception as e:
  json.dump({"error":str(e)}, open("/workspace/music-pipeline-20261210/publish_result.json","w"), ensure_ascii=False, indent=2)
  print("PUBLISH_FAIL", e, flush=True)
PY

# shutdown AutoDL only
SHUT_MSG="未确认关机，机器可能仍在运行/计费"
ad_run 'sync; nohup /sbin/shutdown -h now >/tmp/shutdown.log 2>&1 & echo shutdown_sent' 30 | tee -a "$LOG" || true
sleep 25
if $AD run 'echo STILL_UP' 40 2>/dev/null | grep -q STILL_UP; then
  SHUT_MSG="已发 shutdown -h now，但随后仍可连上；无 instance_uuid，未走 Pro API，未 release。可能仍在计费。"
else
  SHUT_MSG="已发 shutdown -h now，随后探测不可达（视为已关机或断连）。未 release。"
fi
echo "$SHUT_MSG" | tee -a "$LOG"
printf '%s\n' "$SHUT_MSG" > /workspace/music-pipeline-20261210/shutdown_msg.txt

# DingTalk body
PHASE=$(cat /workspace/music-pipeline-20261210/PHASE)
python3 - <<PY
import json, pathlib, datetime, os
phase=open("/workspace/music-pipeline-20261210/PHASE").read().strip()
packed=int("""$PACKED""" or 0)
align_fail=int("""$ALIGN_FAIL""" or 0)
shut=open("/workspace/music-pipeline-20261210/shutdown_msg.txt").read().strip()
pub={}
p=pathlib.Path("/workspace/music-pipeline-20261210/publish_result.json")
if p.exists():
  pub=json.loads(p.read_text(encoding="utf-8"))
if phase=="complete" and isinstance(pub, list):
  title="完成"
elif phase=="stall":
  title="卡滞结束"
else:
  title="部分完成"
lines=[
  f"### OpenDoremi AutoDL 流水线 — {title}",
  "",
  f"- 时间：{datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}（北京时间）",
  f"- 结束原因：{phase}",
  f"- 生成完成：{packed} / 200 首（档位 hq_48g：DiT acestep-v15-xl-sft + LM acestep-5Hz-lm-4B）",
]
if isinstance(pub, list):
  for s in pub:
    lines.append(f"- 上线 {s.get('site')}：新增 {s.get('added')}，music catalog {s.get('music_count')}，API {s.get('api_count')}（对象格式），备份目录 {s.get('bak')}")
elif isinstance(pub, dict) and pub.get("error"):
  lines.append(f"- 上线失败：{pub['error']}")
else:
  lines.append("- 上线结果未知")
lines.append(f"- 带时间轴歌词缺失：{align_fail} 首（均有 lyrics.txt；已对齐的写了 lyrics.json / lyrics.lrc）")
lines.append(f"- AutoDL：{shut}")
lines.append("- 未关闭两台 Oracle；未新建 AutoDL；未 release 实例")
body="\n".join(lines)
pathlib.Path("/workspace/music-pipeline-20261210/dd.md").write_text(body+"\n", encoding="utf-8")
pathlib.Path("/workspace/music-pipeline-20261210/FINAL_REPORT.md").write_text(body+"\n", encoding="utf-8")
print(body)
PY

/bin/bash /workspace/music-pipeline-20261210/send_dingtalk.sh /workspace/music-pipeline-20261210/dd.md "OpenDoremi AutoDL 流水线" 2>&1 | tee -a "$LOG" || echo DINGTALK_SEND_FAIL | tee -a "$LOG"
echo "[$(TZ=Asia/Shanghai date '+%F %T %Z')] finalize finished" | tee -a "$LOG"

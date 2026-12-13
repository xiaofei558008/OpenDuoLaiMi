#!/usr/bin/env python3
"""Pull newly finished industry360 songs AutoDL->Oracle->box and publish in small batches."""
from __future__ import annotations
import fcntl, importlib.util, json, shutil, subprocess, time
from datetime import datetime
from pathlib import Path
import paramiko
from PIL import Image

ROOT = Path("/workspace/music-pipeline-20261212-industry360")
JOBS = {j["id"]: j for j in json.loads((ROOT/"jobs/jobs.industry360.json").read_text())}
COVERS = ROOT/"covers_industry360"
WORK = ROOT/"incremental"
STAGING = WORK/"staging"
SONGS = STAGING/"songs"
STATE = WORK/"published.json"
LOG = WORK/"publish.log"
PW = Path("/home/box/.secrets/autodl_ssh_password_westc")
JUMP_KEY = "/home/box/.ssh/oracle_old_ed25519"
REMOTE_OUT = "/root/autodl-tmp/opendoremi-autodl-pipeline/out_industry360"
SINGER = {"leo":"陈乐川","mandy":"何曼伊","summer":"夏音禾","kelly":"凯莉","alex":"亚历克斯"}
BATCH = 8

def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {"published": [], "failed": {}}

def save_state(st):
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")

def connect_ad():
    pw = PW.read_text().strip()
    key = paramiko.Ed25519Key.from_private_key_file(JUMP_KEY)
    jump = paramiko.SSHClient(); jump.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    jump.connect("129.158.235.58", 22, "ubuntu", pkey=key, look_for_keys=False, allow_agent=False, timeout=30)
    chan = jump.get_transport().open_channel("direct-tcpip", ("connect.westc.seetacloud.com", 46837), ("127.0.0.1", 0))
    ad = paramiko.SSHClient(); ad.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ad.connect("connect.westc.seetacloud.com", 46837, "root", password=pw, sock=chan, look_for_keys=False, allow_agent=False, timeout=30)
    return jump, ad

def ffprobe(p):
    try:
        return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nk=1:nw=1", str(p)], text=True).strip())
    except Exception:
        return None

def make_thumb(cover, thumb):
    im = Image.open(cover).convert("RGB"); im.thumbnail((360, 360), Image.LANCZOS)
    im.save(thumb, "WEBP", quality=72, method=6)

def remote_done(ad):
    _, o, _ = ad.exec_command(f"ls {REMOTE_OUT}/*.meta.json 2>/dev/null | xargs -n1 basename | sed 's/\\.meta\\.json$//'", timeout=60)
    return [ln.strip() for ln in o.read().decode().splitlines() if ln.strip()]

def check_local(jid, job, d: Path):
    mp3 = d/"song.mp3"; opus = d/"song.opus"; cover = COVERS/jid/"cover.jpg"
    if not mp3.exists() or mp3.stat().st_size < 100000: return False, "mp3"
    if not opus.exists() or opus.stat().st_size < 50000: return False, "opus"
    if not (job.get("lyrics") or "").strip(): return False, "lyrics"
    if not cover.exists() or cover.stat().st_size < 10000: return False, "cover"
    try: Image.open(cover).verify()
    except Exception as e: return False, f"cover {e}"
    d1 = ffprobe(mp3); d2 = ffprobe(opus)
    if d1 is None or d2 is None: return False, "ffprobe"
    exp = float(job.get("duration") or 0)
    if exp and (abs(d1 - exp) > 8 or abs(d2 - exp) > 8): return False, f"dur {exp} {d1:.1f}/{d2:.1f}"
    if abs(d1 - d2) > 2: return False, f"mp3/opus {d1:.1f}/{d2:.1f}"
    blob = json.dumps(job, ensure_ascii=False)
    if "AI 生成" in blob or "AI-generated" in blob or "（AI 虚拟歌手）" in blob: return False, "AI label"
    return True, f"ok dur={d1:.1f}"

def build_entry(jid, job, dur, created):
    genre = (job.get("caption") or "").split(",")[0].strip() or "pop"
    return {"id": jid, "title": job["title"], "singer": SINGER.get(jid.split("_", 1)[0], jid), "theme": "", "genre": genre, "mood": "", "vocal": "", "title_en": job["title"], "title_pinyin": None, "theme_en": None, "genre_en": genre, "mood_en": None, "created": created, "duration": dur, "cover": f"/songs/{jid}/cover.jpg", "mp3": f"/songs/{jid}/song.mp3", "lyrics": job.get("lyrics") or "", "timed": None, "opus": f"/songs/{jid}/song.opus", "cover_thumb": f"/songs/{jid}/cover_thumb.webp", "gray_percent": 100}

def publish_packed(packed):
    spec = importlib.util.spec_from_file_location("finalize_all", "/workspace/music-pipeline-20261210/finalize_all.py")
    fa = importlib.util.module_from_spec(spec); spec.loader.exec_module(fa)
    fa.STAGING = STAGING
    fa.PYNAME.setdefault("凯莉", "Kelly"); fa.PYNAME.setdefault("亚历克斯", "Alex")
    return fa.publish(packed)

def _short_exec(ad, cmd, timeout=40):
    _, o, e = ad.exec_command(cmd, timeout=timeout)
    out = o.read().decode(errors="replace")
    err = e.read().decode(errors="replace")
    return out, err

def fetch_batch(ids):
    """Pack on AutoDL and scp to old Oracle in the background, then poll a status file.
    Waiting on the remote command channel sometimes never returns even after the copy finished."""
    started = int(time.time())
    subprocess.call(["timeout", "20", "ssh", "-i", JUMP_KEY, "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15",
                     "ubuntu@129.158.235.58", "rm -f /home/ubuntu/industry360_batch.ok"])
    jump = ad = None
    try:
        jump, ad = connect_ad()
        idlist = " ".join(ids)
        status = "/root/autodl-tmp/industry360_batch.status"
        script = f"""#!/bin/bash
set -e
OUT={REMOTE_OUT}
STAGE=/root/autodl-tmp/industry360_batch_stage
TAR=/root/autodl-tmp/industry360_batch.tar
STATUS={status}
rm -rf "$STAGE" "$TAR" "$STATUS"
mkdir -p "$STAGE"
for i in {idlist}; do
  mkdir -p "$STAGE/$i"
  cp -f "$OUT/${{i}}_a.mp3" "$STAGE/$i/song.mp3"
  cp -f "$OUT/${{i}}_a.opus" "$STAGE/$i/song.opus"
  cp -f "$OUT/${{i}}.meta.json" "$STAGE/$i/source.meta.json" 2>/dev/null || true
done
tar cf "$TAR" -C "$STAGE" .
scp -i /root/.ssh/oracle_old_ed25519 -o StrictHostKeyChecking=no -o ConnectTimeout=20 "$TAR" ubuntu@129.158.235.58:/home/ubuntu/industry360_batch.tar
ssh -i /root/.ssh/oracle_old_ed25519 -o StrictHostKeyChecking=no -o ConnectTimeout=20 ubuntu@129.158.235.58 "touch /home/ubuntu/industry360_batch.ok"
rm -rf "$STAGE" "$TAR"
echo BATCH_OK > "$STATUS"
"""
        sftp = ad.open_sftp()
        with sftp.file("/root/autodl-tmp/industry360_batch.sh", "w") as f:
            f.write(script)
        sftp.close()
        # Do not read this command channel: it sometimes never returns.
        ad.exec_command("chmod +x /root/autodl-tmp/industry360_batch.sh; rm -f /root/autodl-tmp/industry360_batch.status; nohup /root/autodl-tmp/industry360_batch.sh >/root/autodl-tmp/industry360_batch.log 2>&1 </dev/null &")
        time.sleep(2)
    finally:
        try:
            if ad: ad.close()
        except Exception:
            pass
        try:
            if jump: jump.close()
        except Exception:
            pass
    # Poll the copy on old Oracle with ssh timeouts, instead of reopening AutoDL SFTP.
    deadline = time.time() + 240
    ok = False
    while time.time() < deadline:
        time.sleep(4)
        try:
            out = subprocess.check_output(
                ["timeout", "20", "ssh", "-i", JUMP_KEY, "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15",
                 "ubuntu@129.158.235.58",
                 "if [ -f /home/ubuntu/industry360_batch.ok ]; then echo OK; else echo WAIT; fi"],
                text=True, timeout=25).strip()
            flag = out.splitlines()[-1] if out else ""
        except Exception:
            flag = ""
        if flag == "OK":
            ok = True
            break
    if not ok:
        raise RuntimeError("batch transfer did not finish")
    log(f"AD_BATCH background ok {len(ids)}")
    local_tar = WORK/"industry360_batch.tar"
    subprocess.check_call(["timeout", "300", "scp", "-i", JUMP_KEY, "-o", "StrictHostKeyChecking=no", "ubuntu@129.158.235.58:/home/ubuntu/industry360_batch.tar", str(local_tar)])
    tmp = WORK/"industry360_batch_extract"; shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
    subprocess.check_call(["tar", "xf", str(local_tar), "-C", str(tmp)])
    SONGS.mkdir(parents=True, exist_ok=True)
    for jid in ids:
        src = tmp/jid
        dest = SONGS/jid
        if dest.exists(): shutil.rmtree(dest)
        shutil.move(str(src), str(dest))
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        subprocess.check_call(["ssh", "-i", JUMP_KEY, "-o", "StrictHostKeyChecking=no", "ubuntu@129.158.235.58", "rm -f /home/ubuntu/industry360_batch.tar"], timeout=30)
    except Exception:
        pass

def once():
    st = load_state(); published = set(st.get("published") or [])
    jump, ad = connect_ad()
    try:
        done = remote_done(ad)
    finally:
        ad.close(); jump.close()
    ready_ids = []
    for jid in done:
        if jid not in JOBS or jid in published: continue
        if not (COVERS/jid/"cover.jpg").exists(): continue
        ready_ids.append(jid)
    ready_ids = ready_ids[:BATCH]
    if not ready_ids:
        log(f"NO_READY remote_done={len(done)} published={len(published)}")
        return {"published": len(published), "ready": 0}
    log(f"FETCH {ready_ids}")
    fetch_batch(ready_ids)
    created = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    packed = []; failed = []
    for jid in ready_ids:
        dest = SONGS/jid
        ok, reason = check_local(jid, JOBS[jid], dest)
        if not ok:
            log(f"CHECK_FAIL {jid} {reason}"); failed.append(jid)
            st.setdefault("failed", {})[jid] = reason
            continue
        shutil.copy2(COVERS/jid/"cover.jpg", dest/"cover.jpg")
        make_thumb(dest/"cover.jpg", dest/"cover_thumb.webp")
        (dest/"lyrics.txt").write_text((JOBS[jid].get("lyrics") or "").strip() + "\n", encoding="utf-8")
        dur = int(round(ffprobe(dest/"song.mp3") or JOBS[jid].get("duration") or 0))
        meta = {"title": JOBS[jid]["title"], "singer": SINGER.get(jid.split("_", 1)[0], jid), "genre": (JOBS[jid].get("caption") or "").split(",")[0].strip(), "duration_ms": dur * 1000, "created": created, "language": JOBS[jid].get("lang") or "zh", "source_job_id": jid}
        (dest/"meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        packed.append(build_entry(jid, JOBS[jid], dur, created))
        log(f"CHECK_OK {jid} {reason}")
    if packed:
        results = publish_packed(packed)
        for e in packed:
            if e["id"] not in published:
                st.setdefault("published", []).append(e["id"]); published.add(e["id"])
        save_state(st)
        log(f"PUBLISHED {len(packed)} ids={[e['id'] for e in packed]} results={json.dumps(results, ensure_ascii=False)}")
    else:
        save_state(st)
    return {"published": len(published), "newly": len(packed), "failed": failed}

if __name__ == "__main__":
    lock_f = Path("/workspace/music-pipeline-20261212-popular1000/incremental/publish.lock").open("a+")
    fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX)
    try:
        once()
    finally:
        fcntl.flock(lock_f.fileno(), fcntl.LOCK_UN); lock_f.close()

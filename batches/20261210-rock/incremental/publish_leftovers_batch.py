#!/usr/bin/env python3
"""Publish only remaining rock leftovers; reconnect every few songs to avoid hung SFTP."""
from __future__ import annotations
import fcntl, importlib.util, json, shutil, subprocess, sys, time
from datetime import datetime
from pathlib import Path
import paramiko
from PIL import Image

ROOT = Path("/workspace/music-pipeline-20261210-rock")
JOBS = {j["id"]: j for j in json.loads((ROOT/"jobs.today.json").read_text())}
COVERS = ROOT / "covers_new"
WORK = ROOT / "incremental"
STAGING = WORK / "staging" / "songs"
STATE = WORK / "published.json"
LOG = WORK / "publish.log"
PW_FILE = Path("/home/box/.secrets/autodl_ssh_password_westc")
JUMP_KEY = "/home/box/.ssh/oracle_old_ed25519"
REMOTE_OUT = "/root/autodl-tmp/opendoremi-autodl-pipeline/out_rock"
SINGER = {"leo":"陈乐川","mandy":"何曼伊","summer":"夏音禾","kelly":"凯莉","alex":"亚历克斯"}
LEFTOVERS = """leo_123 leo_124 leo_131 leo_132 leo_137 leo_138 leo_141 leo_142 leo_144 leo_151 leo_155 leo_167 leo_172 leo_175 leo_180 leo_183 leo_188 leo_191 leo_194 leo_199 mandy_07 mandy_28 mandy_32 mandy_73 mandy_75 mandy_84 mandy_89 mandy_96 mandy_99 mandy_105 mandy_110 mandy_132 mandy_136 mandy_138 mandy_170 leo_140 leo_32 mandy_161 summer_144 leo_193 kelly_50 kelly_51 kelly_53 kelly_60 kelly_70 kelly_77 kelly_78 kelly_87 kelly_90 kelly_99 leo_103""".split()

def log(msg):
    line=f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f: f.write(line+"\n")

def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {"published":[], "failed":{}}

def save_state(st):
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")

def connect():
    pw=PW_FILE.read_text().strip()
    key=paramiko.Ed25519Key.from_private_key_file(JUMP_KEY)
    jump=paramiko.SSHClient(); jump.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    jump.connect("129.158.235.58",22,"ubuntu",pkey=key,look_for_keys=False,allow_agent=False,timeout=30)
    chan=jump.get_transport().open_channel("direct-tcpip",("connect.westc.seetacloud.com",46837),("127.0.0.1",0))
    ad=paramiko.SSHClient(); ad.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ad.connect("connect.westc.seetacloud.com",46837,"root",password=pw,sock=chan,look_for_keys=False,allow_agent=False,timeout=30)
    return jump, ad

def ffprobe_dur(p):
    try:
        out=subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nk=1:nw=1",str(p)], text=True).strip()
        return float(out)
    except Exception:
        return None

def make_thumb(cover, thumb):
    im=Image.open(cover).convert("RGB"); im.thumbnail((360,360), Image.LANCZOS)
    im.save(thumb,"WEBP",quality=72,method=6)

def pull_one(sftp, jid, dest: Path):
    dest.mkdir(parents=True, exist_ok=True)
    try: sftp.get_channel().settimeout(180)
    except Exception: pass
    for remote_name, local_name in ((f"{jid}_a.mp3","song.mp3"),(f"{jid}_a.opus","song.opus"),(f"{jid}.meta.json","source.meta.json")):
        remote=f"{REMOTE_OUT}/{remote_name}"; local=dest/local_name
        remote_size=sftp.stat(remote).st_size
        if local.exists() and local.stat().st_size==remote_size:
            part=local.with_suffix(local.suffix+".part")
            if part.exists(): part.unlink()
            continue
        tmp=local.with_suffix(local.suffix+".part")
        if tmp.exists(): tmp.unlink()
        if local.exists(): local.unlink()
        t0=time.time()
        sftp.get(remote, str(tmp))
        if tmp.stat().st_size != remote_size:
            raise IOError(f"incomplete {remote} got={tmp.stat().st_size} want={remote_size}")
        tmp.replace(local)
        log(f"PULL {jid} {local_name} {remote_size} in {time.time()-t0:.1f}s")

def check_song(jid, job, local_dir):
    mp3=local_dir/"song.mp3"; opus=local_dir/"song.opus"; cover=COVERS/jid/"cover.jpg"
    if not mp3.exists() or mp3.stat().st_size < 100_000: return False, "mp3"
    if not opus.exists() or opus.stat().st_size < 50_000: return False, "opus"
    if not (job.get("lyrics") or "").strip(): return False, "lyrics"
    if not cover.exists() or cover.stat().st_size < 10_000: return False, "cover"
    try: Image.open(cover).verify()
    except Exception as e: return False, f"cover {e}"
    d_mp3=ffprobe_dur(mp3); d_opus=ffprobe_dur(opus)
    if d_mp3 is None or d_opus is None: return False, "ffprobe"
    expected=float(job.get("duration") or 0)
    if expected and (abs(d_mp3-expected)>8 or abs(d_opus-expected)>8):
        return False, f"dur job={expected} mp3={d_mp3:.1f} opus={d_opus:.1f}"
    if abs(d_mp3-d_opus)>2: return False, f"mp3/opus {d_mp3:.1f}/{d_opus:.1f}"
    blob=json.dumps(job, ensure_ascii=False)
    if "AI 生成" in blob or "AI-generated" in blob or "（AI 虚拟歌手）" in blob: return False, "AI label"
    return True, f"ok dur={d_mp3:.1f}"

def build_entry(jid, job, duration, created):
    genre=(job.get("caption") or "").split(",")[0].strip() or "rock"
    return {"id":jid,"title":job["title"],"singer":SINGER.get(jid.split("_",1)[0], jid),"theme":"","genre":genre,"mood":"","vocal":"","title_en":job["title"],"title_pinyin":None,"theme_en":None,"genre_en":genre,"mood_en":None,"created":created,"duration":duration,"cover":f"/songs/{jid}/cover.jpg","mp3":f"/songs/{jid}/song.mp3","lyrics":job.get("lyrics") or "","timed":None,"opus":f"/songs/{jid}/song.opus","cover_thumb":f"/songs/{jid}/cover_thumb.webp","gray_percent":100}

def publish_packed(packed):
    spec=importlib.util.spec_from_file_location("finalize_all","/workspace/music-pipeline-20261210/finalize_all.py")
    fa=importlib.util.module_from_spec(spec); spec.loader.exec_module(fa)
    fa.STAGING = WORK/"staging"
    fa.PYNAME.setdefault("凯莉","Kelly"); fa.PYNAME.setdefault("亚历克斯","Alex")
    return fa.publish(packed)

def main():
    lock_f=(WORK/"publish.lock").open("a+")
    fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX)
    try:
        st=load_state(); published=set(st.get("published") or [])
        todo=[i for i in LEFTOVERS if i not in published]
        log(f"LEFTOVER_TODO {len(todo)}")
        ready=[]; created=datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        # process in chunks of 3 with fresh connection
        for i in range(0, len(todo), 3):
            chunk=todo[i:i+3]
            jump=ad=None
            try:
                jump,ad=connect(); sftp=ad.open_sftp()
                try: sftp.get_channel().settimeout(180)
                except Exception: pass
                for jid in chunk:
                    dest=STAGING/jid
                    try:
                        pull_one(sftp, jid, dest)
                    except Exception as e:
                        log(f"PULL_FAIL {jid} {type(e).__name__}: {e}")
                        st.setdefault("failed",{})[jid]=f"pull {type(e).__name__}"
                        continue
                    ok, reason=check_song(jid, JOBS[jid], dest)
                    if not ok:
                        log(f"CHECK_FAIL {jid} {reason}")
                        st.setdefault("failed",{})[jid]=reason
                        continue
                    shutil.copy2(COVERS/jid/"cover.jpg", dest/"cover.jpg")
                    make_thumb(dest/"cover.jpg", dest/"cover_thumb.webp")
                    (dest/"lyrics.txt").write_text((JOBS[jid].get("lyrics") or "").strip()+"\n", encoding="utf-8")
                    dur=int(round(ffprobe_dur(dest/"song.mp3") or JOBS[jid].get("duration") or 0))
                    meta={"title":JOBS[jid]["title"],"singer":SINGER.get(jid.split("_",1)[0],jid),"genre":(JOBS[jid].get("caption") or "").split(",")[0].strip(),"duration_ms":dur*1000,"created":created,"language":JOBS[jid].get("lang") or "zh","source_job_id":jid}
                    (dest/"meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
                    ready.append(build_entry(jid, JOBS[jid], dur, created))
                    log(f"CHECK_OK {jid} {reason}")
                sftp.close()
            finally:
                try:
                    if ad: ad.close()
                except Exception: pass
                try:
                    if jump: jump.close()
                except Exception: pass
            if len(ready) >= 3:
                results=publish_packed(ready)
                for e in ready:
                    if e["id"] not in published:
                        st.setdefault("published",[]).append(e["id"]); published.add(e["id"])
                save_state(st)
                log(f"PUBLISHED {len(ready)} ids={[e['id'] for e in ready]} results={json.dumps(results, ensure_ascii=False)}")
                ready=[]
        if ready:
            results=publish_packed(ready)
            for e in ready:
                if e["id"] not in published:
                    st.setdefault("published",[]).append(e["id"]); published.add(e["id"])
            save_state(st)
            log(f"PUBLISHED {len(ready)} ids={[e['id'] for e in ready]} results={json.dumps(results, ensure_ascii=False)}")
        save_state(st)
        left=[i for i in LEFTOVERS if i not in published]
        log(f"DONE published={len(published)} leftover_remaining={len(left)} {left}")
    finally:
        fcntl.flock(lock_f.fileno(), fcntl.LOCK_UN); lock_f.close()

if __name__=="__main__":
    main()

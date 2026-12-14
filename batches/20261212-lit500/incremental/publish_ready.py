#!/usr/bin/env python3
"""Publish finished lit500 songs while generation continues.

Checks each completed song, attaches its own cover, and merges into both
Oracle sites using the object-format API catalog. Songs without a matching
cover stay unpublished until the cover exists.
"""
from __future__ import annotations

import fcntl
import importlib.util
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import paramiko
from PIL import Image

ROOT = Path("/workspace/music-pipeline-20261212-lit500")
JOBS = ROOT / "jobs.today.json"
COVERS = ROOT / "covers_new"
WORK = ROOT / "incremental"
STAGING = WORK / "staging"
STATE = WORK / "published.json"
LOG = WORK / "publish.log"
PW_FILE = Path("/home/box/.secrets/autodl_ssh_password_westc")
JUMP_KEY = "/home/box/.ssh/oracle_old_ed25519"
REMOTE_OUT = "/root/autodl-tmp/opendoremi-autodl-pipeline/out_lit500"

SINGER = {"leo": "陈乐川", "mandy": "何曼伊", "summer": "夏音禾", "kelly": "凯莉", "alex": "亚历克斯"}


def log(msg: str) -> None:
    line = f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"published": [], "failed": {}}


def save_state(st: dict) -> None:
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def connect():
    pw = PW_FILE.read_text().strip()
    key = paramiko.Ed25519Key.from_private_key_file(JUMP_KEY)
    jump = paramiko.SSHClient()
    jump.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    jump.connect("129.158.235.58", 22, "ubuntu", pkey=key, look_for_keys=False, allow_agent=False, timeout=30)
    chan = jump.get_transport().open_channel("direct-tcpip", ("connect.westc.seetacloud.com", 46837), ("127.0.0.1", 0))
    ad = paramiko.SSHClient()
    ad.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ad.connect("connect.westc.seetacloud.com", 46837, "root", password=pw, sock=chan, look_for_keys=False, allow_agent=False, timeout=30)
    return jump, ad


def remote_done_ids(ad) -> list[str]:
    cmd = f"ls {REMOTE_OUT}/*.meta.json 2>/dev/null | xargs -n1 basename | sed 's/\\.meta\\.json$//'"
    _, o, _ = ad.exec_command(cmd, timeout=40)
    return [ln.strip() for ln in o.read().decode().splitlines() if ln.strip()]


def ffprobe_dur(p: Path) -> float | None:
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nk=1:nw=1", str(p)],
            text=True,
        ).strip()
        return float(out)
    except Exception:
        return None


def singer_of(jid: str) -> str:
    return SINGER.get(jid.split("_", 1)[0], jid.split("_", 1)[0])


def make_thumb(cover: Path, thumb: Path) -> None:
    im = Image.open(cover).convert("RGB")
    im.thumbnail((360, 360), Image.LANCZOS)
    im.save(thumb, "WEBP", quality=72, method=6)


def check_song(jid: str, job: dict, local_dir: Path) -> tuple[bool, str]:
    mp3 = local_dir / "song.mp3"
    opus = local_dir / "song.opus"
    cover = COVERS / jid / "cover.jpg"
    if not mp3.exists() or mp3.stat().st_size < 100_000:
        return False, "mp3 missing or too small"
    if not opus.exists() or opus.stat().st_size < 50_000:
        return False, "opus missing or too small"
    if not str(job.get("lyrics") or "").strip():
        return False, "lyrics empty"
    if not cover.exists() or cover.stat().st_size < 10_000:
        return False, "cover not ready"
    try:
        im = Image.open(cover)
        im.verify()
    except Exception as e:
        return False, f"cover unreadable: {e}"
    d_mp3 = ffprobe_dur(mp3)
    d_opus = ffprobe_dur(opus)
    if d_mp3 is None or d_opus is None:
        return False, "ffprobe failed"
    expected = float(job.get("duration") or 0)
    if expected and (abs(d_mp3 - expected) > 8 or abs(d_opus - expected) > 8):
        return False, f"duration mismatch job={expected} mp3={d_mp3:.1f} opus={d_opus:.1f}"
    if abs(d_mp3 - d_opus) > 2:
        return False, f"mp3/opus duration differ {d_mp3:.1f} vs {d_opus:.1f}"
    blob = json.dumps(job, ensure_ascii=False)
    if "AI 生成" in blob or "AI-generated" in blob or "（AI 虚拟歌手）" in blob:
        return False, "AI label in job"
    return True, f"ok dur={d_mp3:.1f}"


def pull_song(sftp, jid: str, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    try:
        sftp.get_channel().settimeout(90)
    except Exception:
        pass
    for remote_name, local_name in (
        (f"{jid}_a.mp3", "song.mp3"),
        (f"{jid}_a.opus", "song.opus"),
        (f"{jid}.meta.json", "source.meta.json"),
    ):
        remote = f"{REMOTE_OUT}/{remote_name}"
        local = dest / local_name
        try:
            remote_size = sftp.stat(remote).st_size
        except Exception:
            remote_size = None
        if (
            remote_size
            and local.exists()
            and local.stat().st_size == remote_size
        ):
            part = local.with_suffix(local.suffix + ".part")
            if part.exists():
                part.unlink()
            continue
        tmp = local.with_suffix(local.suffix + ".part")
        if tmp.exists():
            tmp.unlink()
        if local.exists():
            local.unlink()
        sftp.get(remote, str(tmp))
        if remote_size and tmp.stat().st_size != remote_size:
            raise IOError(f"incomplete download {remote}: got {tmp.stat().st_size} want {remote_size}")
        tmp.replace(local)


def build_entry(jid: str, job: dict, duration: int, created: str) -> dict:
    genre = (job.get("caption") or "").split(",")[0].strip() or "pop"
    return {
        "id": jid,
        "title": job["title"],
        "singer": singer_of(jid),
        "theme": "",
        "genre": genre,
        "mood": "",
        "vocal": "",
        "title_en": job["title"],
        "title_pinyin": None,
        "theme_en": None,
        "genre_en": genre,
        "mood_en": None,
        "created": created,
        "duration": duration,
        "cover": f"/songs/{jid}/cover.jpg",
        "mp3": f"/songs/{jid}/song.mp3",
        "lyrics": job.get("lyrics") or "",
        "timed": None,
        "opus": f"/songs/{jid}/song.opus",
        "cover_thumb": f"/songs/{jid}/cover_thumb.webp",
        "gray_percent": 100,
    }


def publish_packed(packed: list[dict]) -> list:
    spec = importlib.util.spec_from_file_location("finalize_all", "/workspace/music-pipeline-20261210/finalize_all.py")
    fa = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fa)
    fa.STAGING = STAGING
    # English site singer names
    fa.PYNAME.setdefault("凯莉", "Kelly")
    fa.PYNAME.setdefault("亚历克斯", "Alex")
    return fa.publish(packed)


def flush_ready(ready: list[dict], st: dict, published: set) -> list:
    if not ready:
        return []
    results = publish_packed(ready)
    for e in ready:
        if e["id"] not in published:
            st.setdefault("published", []).append(e["id"])
            published.add(e["id"])
    save_state(st)
    log(f"PUBLISHED {len(ready)} ids={[e['id'] for e in ready]} results={json.dumps(results, ensure_ascii=False)}")
    return results


def once() -> dict:
    jobs = {j["id"]: j for j in json.loads(JOBS.read_text(encoding="utf-8"))}
    st = load_state()
    published = set(st.get("published") or [])
    jump, ad = connect()
    try:
        done = remote_done_ids(ad)
        sftp = ad.open_sftp()
        try:
            sftp.get_channel().settimeout(90)
        except Exception:
            pass
        ready = []
        results = []
        waiting_cover = []
        failed = []
        songs_root = STAGING / "songs"
        songs_root.mkdir(parents=True, exist_ok=True)
        created = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        for jid in done:
            if jid not in jobs:
                continue
            if jid in published:
                continue
            cover = COVERS / jid / "cover.jpg"
            if not cover.exists():
                waiting_cover.append(jid)
                continue
            dest = songs_root / jid
            try:
                pull_song(sftp, jid, dest)
            except Exception as e:
                log(f"PULL_FAIL {jid} {type(e).__name__}: {e}")
                failed.append({"id": jid, "reason": f"pull {type(e).__name__}"})
                break
            ok, reason = check_song(jid, jobs[jid], dest)
            if not ok:
                failed.append({"id": jid, "reason": reason})
                st.setdefault("failed", {})[jid] = reason
                log(f"CHECK_FAIL {jid} {reason}")
                continue
            shutil.copy2(cover, dest / "cover.jpg")
            make_thumb(dest / "cover.jpg", dest / "cover_thumb.webp")
            (dest / "lyrics.txt").write_text((jobs[jid].get("lyrics") or "").strip() + "\n", encoding="utf-8")
            dur = int(round(ffprobe_dur(dest / "song.mp3") or jobs[jid].get("duration") or 0))
            meta = {
                "title": jobs[jid]["title"],
                "singer": singer_of(jid),
                "genre": (jobs[jid].get("caption") or "").split(",")[0].strip(),
                "duration_ms": dur * 1000,
                "created": created,
                "language": jobs[jid].get("lang") or "zh",
                "source_job_id": jid,
            }
            (dest / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            ready.append(build_entry(jid, jobs[jid], dur, created))
            log(f"CHECK_OK {jid} {reason}")
            if len(ready) >= 6:
                results.extend(flush_ready(ready, st, published))
                ready = []
        sftp.close()
    finally:
        ad.close()
        jump.close()

    if ready:
        results.extend(flush_ready(ready, st, published))
        ready = []
    else:
        save_state(st)
    summary = {
        "remote_done": len(done),
        "already_published": len(st.get("published") or []),
        "newly_published": [e["id"] for e in ready],
        "waiting_cover": waiting_cover,
        "failed": failed,
        "results": results,
    }
    log("SUMMARY " + json.dumps({k: summary[k] for k in summary if k != "results"}, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    lock_path = WORK / "publish.lock"
    lock_f = lock_path.open("a+")
    fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX)
    try:
        once()
    finally:
        fcntl.flock(lock_f.fileno(), fcntl.LOCK_UN)
        lock_f.close()

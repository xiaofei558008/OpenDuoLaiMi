#!/usr/bin/env python3
"""Build site-ready song dirs on AutoDL from out/ + jobs + covers."""
from __future__ import annotations
import hashlib, json, shutil, subprocess, sys
from datetime import datetime
from pathlib import Path
try:
    from PIL import Image
except ImportError:
    Image = None

SINGER = {"leo":"陈乐川","mandy":"何曼伊","summer":"夏音禾","kelly":"凯莉","alex":"亚历克斯"}

def singer_of(jid):
    return SINGER.get(jid.split("_",1)[0], jid.split("_",1)[0])

def make_thumb(cover: Path, thumb: Path):
    if Image is None:
        shutil.copy2(cover, thumb)  # fallback
        return
    im = Image.open(cover).convert("RGB")
    im.thumbnail((360,360), Image.LANCZOS)
    im.save(thumb, "WEBP", quality=72, method=6)

def pick_cover(covers: Path, jid: str):
    d = covers / jid.split("_",1)[0]
    files = sorted([p for p in d.glob("*.jpg") if not p.name.startswith("contact_sheet")])
    if not files:
        return None
    h = int(hashlib.md5(jid.encode()).hexdigest(), 16)
    return files[h % len(files)]

def ffprobe_dur(p: Path):
    try:
        out = subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nk=1:nw=1",str(p)], text=True).strip()
        return int(float(out))
    except Exception:
        return None

def main():
    pipe = Path("/root/autodl-tmp/opendoremi-autodl-pipeline")
    out = pipe / "out"
    jobs = json.loads((pipe/"data/jobs.today.json").read_text(encoding="utf-8"))
    covers = Path("/root/autodl-tmp/covers")
    staging = Path("/root/autodl-tmp/publish_staging/songs")
    staging.mkdir(parents=True, exist_ok=True)
    created = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    packed, missing = [], []
    for job in jobs:
        jid = job["id"]
        meta_p = out / f"{jid}.meta.json"
        mp3 = out / f"{jid}_a.mp3"
        opus = out / f"{jid}_a.opus"
        if not (meta_p.exists() and mp3.exists() and opus.exists()):
            missing.append(jid); continue
        dst = staging / jid
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(mp3, dst/"song.mp3")
        shutil.copy2(opus, dst/"song.opus")
        (dst/"lyrics.txt").write_text((job.get("lyrics") or "").strip()+"\n", encoding="utf-8")
        cov = pick_cover(covers, jid)
        if cov:
            shutil.copy2(cov, dst/"cover.jpg")
            make_thumb(dst/"cover.jpg", dst/"cover_thumb.webp")
        dur = ffprobe_dur(dst/"song.mp3") or int(job.get("duration") or 0)
        genre = (job.get("caption") or "").split(",")[0].strip()
        meta = {
            "title": job["title"], "singer": singer_of(jid), "theme":"", "genre": genre,
            "mood":"", "vocal":"", "style_prompt": job.get("caption"),
            "duration_ms": dur*1000, "created": created, "title_en": job["title"],
            "language": job.get("lang") or "zh", "source_job_id": jid, "bpm": job.get("bpm"),
        }
        (dst/"meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        packed.append({
            "id": jid, "title": job["title"], "singer": singer_of(jid), "theme":"",
            "genre": genre, "mood":"", "vocal":"", "title_en": job["title"],
            "title_pinyin": None, "theme_en": None, "genre_en": genre, "mood_en": None,
            "created": created, "duration": dur,
            "cover": f"/songs/{jid}/cover.jpg", "mp3": f"/songs/{jid}/song.mp3",
            "lyrics": job.get("lyrics") or "", "timed": f"/songs/{jid}/lyrics.json",
            "opus": f"/songs/{jid}/song.opus", "cover_thumb": f"/songs/{jid}/cover_thumb.webp",
            "gray_percent": 100,
        })
    (staging.parent/"new_catalog.json").write_text(json.dumps(packed, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"packed={len(packed)} missing={len(missing)}")
    if missing[:10]:
        print("missing sample", missing[:10])

if __name__ == "__main__":
    main()

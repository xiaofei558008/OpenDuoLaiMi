#!/usr/bin/env python3
"""Cheerful cover art for industry360 jobs. Modeled on pop 03b_generate_covers.py.
Every cover: bright, colorful, cheerful, fun. No text/logos/watermarks.
Resumable: skips ids whose cover.jpg + cover_thumb.webp already verify."""
import base64, io, json, os, re, sys, time, threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests
from PIL import Image

ROOT = Path('/workspace/music-pipeline-20261212-industry360')
JOBS = ROOT / 'jobs/jobs.industry360.json'
OUT = ROOT / 'covers_industry360'
XAI = "https://api.x.ai/v1"
IMG_MODEL = os.environ.get("XAI_IMAGE_MODEL", "grok-imagine-image-2.0")
WORKERS = int(os.environ.get("COVER_WORKERS", "4"))
FORBIDDEN = re.compile(r"\bAI\b|AI\s*生成|AI-generated|artificial intelligence", re.I)
lock = threading.Lock()

def log(msg):
    with lock:
        print(time.strftime("%Y-%m-%dT%H:%M:%S+08:00"), msg, flush=True)

def xh():
    key = os.environ.get("XAI_API_KEY") or ""
    if not key:
        raise RuntimeError("XAI_API_KEY missing")
    return {"Authorization": "Bearer " + key, "Content-Type": "application/json"}

def style_cue(caption):
    fam = caption.split(',')[0].strip()
    return fam

def build_prompt(job):
    lyrics = re.sub(r"\[.*?\]|\(.*?\)", " ", job.get("lyrics") or "")
    lyrics = re.sub(r"\s+", " ", lyrics).strip()[:400]
    parts = [
        "Square album cover illustration for a cheerful, happy song.",
        "Overall visual mood: bright, colorful, cheerful, fun and uplifting; sunny joyful atmosphere, vivid saturated colors, playful and celebratory feeling.",
        f"Song title theme (do not render any text or letters): {job['title']}.",
        f"Musical style cues: {style_cue(job.get('caption') or '')}.",
        f"Imagery inspired by the song's song theme, shown in a happy, light, festive way: {lyrics or job['title']}.",
        "Painterly or vibrant illustration, bold cheerful composition, high detail, flowers, sunshine, dancing, celebration or joyful adventure as fitting.",
        "Never gloomy, dark, sad, stormy, lonely, foggy-gray or oppressive.",
        "No text, no typography, no letters, no words, no Chinese characters, no logos, no watermarks, no signatures, no brand names.",
    ]
    return FORBIDDEN.sub("", " ".join(parts))

def gen_cover_bytes(prompt, retries=5):
    body = {"model": IMG_MODEL, "prompt": prompt, "n": 1, "response_format": "b64_json"}
    last = None
    for attempt in range(1, retries + 1):
        try:
            r = requests.post(XAI + "/images/generations", headers=xh(), json=body, timeout=(30, 180))
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"retryable HTTP {r.status_code}")
            r.raise_for_status()
            d = r.json()["data"][0]
            if d.get("b64_json"):
                return base64.b64decode(d["b64_json"])
            rr = requests.get(d["url"], timeout=120)
            rr.raise_for_status()
            return rr.content
        except Exception as e:
            last = e
            log(f"attempt {attempt}/{retries} failed: {type(e).__name__}: {str(e)[:160]}")
            time.sleep(min(2 ** attempt, 30))
    raise last

def verify(d: Path):
    c, t = d / "cover.jpg", d / "cover_thumb.webp"
    if not (c.exists() and t.exists()):
        return False
    try:
        if c.stat().st_size < 20000:
            return False
        im = Image.open(c); im.load()
        if min(im.size) < 512:
            return False
        th = Image.open(t); th.load()
        return True
    except Exception:
        return False

def save(d: Path, raw: bytes):
    im = Image.open(io.BytesIO(raw)); im.load()
    im = im.convert("RGB")
    tmp = d / "cover.jpg.tmp"
    im.save(tmp, "JPEG", quality=92)
    os.replace(tmp, d / "cover.jpg")
    th = im.copy(); th.thumbnail((360, 360), Image.LANCZOS)
    tt = d / "cover_thumb.webp.tmp"
    th.save(tt, "WEBP", quality=72, method=6)
    os.replace(tt, d / "cover_thumb.webp")

def work(job):
    sid = job["id"]
    d = OUT / sid
    d.mkdir(parents=True, exist_ok=True)
    if verify(d):
        return sid, "skip"
    prompt = build_prompt(job)
    for rnd in range(3):
        try:
            raw = gen_cover_bytes(prompt)
            save(d, raw)
            if verify(d):
                (d / "cover_meta.json").write_text(json.dumps({"id": sid, "title": job["title"], "model": IMG_MODEL,
                    "prompt": prompt, "created_at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00")}, ensure_ascii=False, indent=2), encoding="utf-8")
                return sid, "done"
        except Exception as e:
            log(f"fail {sid}: {type(e).__name__}: {str(e)[:160]}")
        time.sleep(3)
    return sid, "fail"

def main():
    jobs = json.loads(JOBS.read_text(encoding="utf-8"))
    only = sys.argv[1:] 
    if only:
        jobs = [j for j in jobs if j["id"] in only]
    log(f"start jobs={len(jobs)} workers={WORKERS} model={IMG_MODEL}")
    counts = {"done": 0, "skip": 0, "fail": 0}
    fails = []
    with ThreadPoolExecutor(WORKERS) as ex:
        for n, (sid, st) in enumerate(ex.map(work, jobs), 1):
            counts[st] += 1
            if st == "fail": fails.append(sid)
            if st != "skip":
                log(f"[{n}/{len(jobs)}] {sid} {st}")
    ok = sum(1 for j in json.loads(JOBS.read_text(encoding='utf-8')) if verify(OUT / j["id"]))
    log(f"covers done={counts['done']} skip={counts['skip']} fail={counts['fail']} verified_total={ok} fails={fails}")
    return 0 if not fails else 2

if __name__ == "__main__":
    raise SystemExit(main())

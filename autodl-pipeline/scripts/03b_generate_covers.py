#!/usr/bin/env python3
"""脚本 03b：按歌曲标题/歌词/风格生成相呼应的封面，落盘 cover.jpg + cover_thumb.webp。

接入位置：03_generate_pop.py 之后、04_publish_oracle.py 之前（见 run_autodl_chain.py）。
也可独立跑：给 staging 或线上已上线歌曲批量补封面。

环境：XAI_API_KEY（不打印）。封面上不写「AI」或「AI 生成」。
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from pipeline.logging_util import setup_logger
    log = setup_logger("covers")
except Exception:  # standalone
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    log = logging.getLogger("covers")

XAI = "https://api.x.ai/v1"
IMG_MODEL = os.environ.get("XAI_IMAGE_MODEL", "grok-imagine-image-2.0")

FORBIDDEN = re.compile(r"\bAI\b|AI\s*生成|AI-generated|artificial intelligence", re.I)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Generate per-song content covers")
    p.add_argument("--songs-dir", required=True, help="Directory of song folders (each with meta/lyrics)")
    p.add_argument("--jobs", default=None, help="Optional jobs JSON to enrich title/caption/lyrics")
    p.add_argument("--out-dir", default=None, help="If set, write covers here as <id>/cover.jpg instead of into songs-dir")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--skip-existing", action="store_true", default=True)
    p.add_argument("--force", action="store_true", help="Regenerate even if cover.jpg exists")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--live", action="store_true")
    p.add_argument("--config", default=None)  # accepted for chain compatibility
    return p.parse_args()


def xh() -> dict:
    key = os.environ.get("XAI_API_KEY") or ""
    if not key:
        raise RuntimeError("XAI_API_KEY missing")
    return {"Authorization": "Bearer " + key, "Content-Type": "application/json"}


def load_jobs(path: Path | None) -> dict[str, dict]:
    if not path or not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return {str(j.get("id")): j for j in data if isinstance(j, dict) and j.get("id")}
    return {}


def read_song(song_dir: Path, jobs: dict[str, dict]) -> dict:
    sid = song_dir.name
    meta = {}
    mp = song_dir / "meta.json"
    if mp.exists():
        meta = json.loads(mp.read_text(encoding="utf-8"))
    job = jobs.get(sid, {})
    title = meta.get("title") or job.get("title") or sid
    caption = meta.get("caption") or meta.get("style_prompt") or job.get("caption") or ""
    lyrics = ""
    lp = song_dir / "lyrics.txt"
    if lp.exists():
        lyrics = lp.read_text(encoding="utf-8")
    elif job.get("lyrics"):
        lyrics = str(job["lyrics"])
    # strip structural tags for prompt brevity
    lyrics_plain = re.sub(r"\[.*?\]", " ", lyrics)
    lyrics_plain = re.sub(r"\s+", " ", lyrics_plain).strip()[:500]
    return {
        "id": sid,
        "title": title,
        "caption": caption,
        "lyrics_excerpt": lyrics_plain,
        "genre": meta.get("genre") or "",
    }


def infer_visual_mood(caption: str, genre: str) -> str:
    text = f"{caption} {genre}".lower()
    if any(k in text for k in ("punk", "metal", "grunge", "hard rock", "garage rock", "摇滚", "distortion")):
        return "bold rock album cover energy, grit, electric atmosphere"
    if any(k in text for k in ("rock", "power chord", "electric guitar")):
        return "rock-leaning album cover energy, dynamic and expressive"
    if any(k in text for k in ("ballad", "soft", "acoustic", "folk")):
        return "intimate emotional album cover mood, softer lighting"
    if any(k in text for k in ("pop", "dance", "disco", "city pop")):
        return "contemporary pop album cover mood, vivid and catchy"
    return "expressive original song album cover mood"


def build_prompt(song: dict) -> str:
    caption = song.get("caption") or song.get("genre") or ""
    mood = infer_visual_mood(caption, song.get("genre") or "")
    parts = [
        "Square album cover art for an original song.",
        f"Overall visual mood: {mood}.",
        f"Song title mood (do not render any text or letters): {song['title']}.",
        f"Musical style cues: {caption or 'expressive contemporary music'}.",
        f"Imagery inspired by lyrics themes: {song.get('lyrics_excerpt') or song['title']}.",
        "Photoreal or painterly illustration, bold composition, high detail, no logos,",
        "no watermarks, no typography, no letters, no words, no people faces if avoidable,",
        "no brand names, do not write AI or any watermark text on the image.",
    ]
    prompt = " ".join(parts)
    prompt = FORBIDDEN.sub("", prompt)
    return prompt


def gen_cover_bytes(prompt: str, retries: int = 3) -> bytes:
    body = {
        "model": IMG_MODEL,
        "prompt": prompt,
        "n": 1,
        "response_format": "b64_json",
    }
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            r = requests.post(
                XAI + "/images/generations",
                headers=xh(),
                json=body,
                timeout=(30, 120),
            )
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"retryable HTTP {r.status_code}: {r.text[:200]}", response=r)
            r.raise_for_status()
            data = r.json()["data"][0]
            return base64.b64decode(data["b64_json"])
        except Exception as e:
            last_err = e
            log.warning("gen_cover attempt %d/%d failed: %s", attempt, retries, e)
            time.sleep(min(2 ** attempt, 20))
    assert last_err is not None
    raise last_err


def make_thumb(cover: Path, thumb: Path) -> None:
    from PIL import Image
    im = Image.open(cover).convert("RGB")
    im.thumbnail((360, 360), Image.LANCZOS)
    im.save(thumb, "WEBP", quality=72, method=6)


def main() -> int:
    args = parse_args()
    live = bool(args.live) and not args.dry_run
    songs_dir = Path(args.songs_dir)
    if not songs_dir.is_dir():
        raise SystemExit(f"songs-dir not found: {songs_dir}")
    jobs = load_jobs(Path(args.jobs) if args.jobs else None)
    dirs = sorted([p for p in songs_dir.iterdir() if p.is_dir()])
    if args.limit:
        dirs = dirs[: args.limit]
    out_root = Path(args.out_dir) if args.out_dir else None
    done = skip = fail = 0
    for i, d in enumerate(dirs, 1):
        song = read_song(d, jobs)
        target_dir = (out_root / song["id"]) if out_root else d
        target_dir.mkdir(parents=True, exist_ok=True)
        cover = target_dir / "cover.jpg"
        thumb = target_dir / "cover_thumb.webp"
        if cover.exists() and not args.force and args.skip_existing:
            skip += 1
            continue
        prompt = build_prompt(song)
        log.info("[%d/%d] %s cover prompt_len=%d", i, len(dirs), song["id"], len(prompt))
        if not live:
            log.info("dry-run: would write %s", cover)
            done += 1
            continue
        try:
            raw = gen_cover_bytes(prompt)
            cover.write_bytes(raw)
            make_thumb(cover, thumb)
            # side record for resume
            (target_dir / "cover_meta.json").write_text(
                json.dumps(
                    {
                        "id": song["id"],
                        "title": song["title"],
                        "model": IMG_MODEL,
                        "prompt": prompt,
                        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            done += 1
            time.sleep(0.4)
        except Exception as e:
            log.error("cover fail %s: %s", song["id"], e)
            fail += 1
            time.sleep(3)
    log.info("covers done=%s skip=%s fail=%s live=%s", done, skip, fail, live)
    return 0 if fail == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())

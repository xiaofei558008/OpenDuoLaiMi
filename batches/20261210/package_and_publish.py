#!/usr/bin/env python3
"""Package ACE-Step out/ songs into site-ready dirs, merge catalogs, publish to both Oracles.

Does NOT use pipeline 04_publish_oracle live path (that overwrites api catalog with a bare list).
"""
from __future__ import annotations
import argparse, datetime, hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
from PIL import Image

SINGER = {
    "leo": "陈乐川",
    "mandy": "何曼伊",
    "summer": "夏音禾",
    "kelly": "凯莉",
    "alex": "亚历克斯",
}
AVK = {
    "Callen Ashgrove": "callen_ashgrove",
    "Sienna Varlow": "sienna_varlow",
    "夏音禾": "xiayinhe",
    "陈乐川": "chenlechuan",
    "何曼伊": "hemanyi",
    "OpenDoremi": "opendoremi",
}
PYNAME = {"夏音禾": "Xia Yinhe", "陈乐川": "Chen Lechuan", "何曼伊": "He Manyi", "凯莉": "Kelly", "亚历克斯": "Alex"}

def singer_of(job_id: str) -> str:
    pref = job_id.split("_", 1)[0]
    return SINGER.get(pref, pref)

def make_thumb(cover: Path, thumb: Path, size=360, q=72):
    im = Image.open(cover).convert("RGB")
    im.thumbnail((size, size), Image.LANCZOS)
    thumb.parent.mkdir(parents=True, exist_ok=True)
    im.save(thumb, "WEBP", quality=q, method=6)

def pick_cover(covers_root: Path, singer_key: str, job_id: str) -> Path | None:
    d = covers_root / singer_key
    if not d.exists():
        return None
    files = sorted([p for p in d.glob("*.jpg") if not p.name.startswith("contact_sheet")])
    if not files:
        return None
    # stable pick by id hash
    h = int(hashlib.md5(job_id.encode()).hexdigest(), 16)
    return files[h % len(files)]

def lyrics_txt_from_job(lyrics: str) -> str:
    return lyrics.strip() + "\n"

def build_music_entry(job: dict, song_dir_name: str, duration: int | None, created: str) -> dict:
    sid = song_dir_name
    singer = singer_of(job["id"])
    caption = job.get("caption") or ""
    genre = caption.split(",")[0].strip() if caption else "pop"
    return {
        "id": sid,
        "title": job["title"],
        "singer": singer,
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
        "duration": duration or int(job.get("duration") or 0),
        "cover": f"/songs/{sid}/cover.jpg",
        "mp3": f"/songs/{sid}/song.mp3",
        "lyrics": job.get("lyrics") or "",
        "timed": f"/songs/{sid}/lyrics.json",
        "opus": f"/songs/{sid}/song.opus",
        "cover_thumb": f"/songs/{sid}/cover_thumb.webp",
        "gray_percent": 100,
    }

def mv_fields(d: Path, S: str) -> dict:
    j = d / "mv" / "mv.json"
    if not j.exists():
        return {"has_mv": False, "mv_url": None, "mv_mp4_url": None, "mv_poster": None, "mv_duration_sec": None, "mv_qualities": None, "mv": None}
    m = json.loads(j.read_text(encoding="utf-8"))
    M = f"{S}/mv"
    hls = f"{M}/hls/master.m3u8"
    mp4 = f"{M}/mv_480.mp4" if (d / "mv" / "mv_480.mp4").exists() else None
    return {
        "has_mv": True,
        "mv_url": hls,
        "mv_mp4_url": mp4,
        "mv_poster": f"{M}/poster.jpg" if (d / "mv" / "poster.jpg").exists() else None,
        "mv_duration_sec": m["duration"],
        "mv_qualities": [v["height"] for v in m["variants"]],
        "mv": {"duration": m["duration"], "hls_url": hls, "mp4_url": mp4, "variants": m["variants"]},
    }

def build_api_catalog(music_cat: list, site: str, lang: str, songs_root: Path) -> dict:
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).replace(microsecond=0).isoformat()
    ver = hashlib.sha1(json.dumps(music_cat, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
    B = f"https://{site}"
    songs = []
    for c in music_cat:
        i = c["id"]
        d = songs_root / i
        s = c["singer"]
        en = lang == "en"
        lj = d / "lyrics.json"
        if lj.exists():
            L = json.loads(lj.read_text(encoding="utf-8"))
            (d / "lyrics_v1.json").write_text(
                json.dumps({"lines": [{"t": round(x["start"], 2), "text": x["text"]} for x in L if x.get("text")]}, ensure_ascii=False),
                encoding="utf-8",
            )
        entry = {
            "id": i,
            "title": (c.get("title_en") or c["title"]) if en else c["title"],
            "title_original": c["title"],
            "singer": PYNAME.get(s, s) if en else s,
            "singer_id": AVK.get(s),
            "album": None,
            "singer_avatar": f"{B}/songs/singers/{AVK[s]}.webp" if s in AVK else None,
            "singer_avatar_small": f"{B}/songs/singers/{AVK[s]}-96.webp" if s in AVK else None,
            "cover": f"{B}/songs/{i}/cover.jpg",
            "opus_url": f"{B}/songs/{i}/song.opus" if (d / "song.opus").exists() else None,
            "mp3_url": f"{B}/songs/{i}/song.mp3",
            "duration_sec": c.get("duration"),
            "lyrics_url": f"{B}/songs/{i}/lyrics_v1.json" if (d / "lyrics.json").exists() else None,
            "lyrics_lrc_url": f"{B}/songs/{i}/lyrics.lrc" if (d / "lyrics.lrc").exists() else None,
            "mv_hls_url": f"{B}/songs/{i}/hls/master.m3u8" if (d / "hls" / "master.m3u8").exists() else None,
            **mv_fields(d, f"{B}/songs/{i}"),
            "genre": (c.get("genre_en") or c.get("genre")) if en else c.get("genre"),
            "published_at": (c.get("created") or "")[:19] + "+08:00" if c.get("created") else None,
        }
        if c.get("gray_percent", 100) < 100:
            entry["gray_percent"] = c["gray_percent"]
        songs.append(entry)
    return {
        "version": datetime.date.today().isoformat() + "." + ver,
        "updated_at": now,
        "site": site,
        "lang": lang,
        "count": len(songs),
        "songs": songs,
    }

def ffprobe_duration(path: Path) -> int | None:
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nk=1:nw=1", str(path)],
            text=True,
        ).strip()
        return int(float(out))
    except Exception:
        return None

def package_one(job: dict, out_dir: Path, staging_songs: Path, covers_root: Path, created: str) -> dict | None:
    jid = job["id"]
    meta_p = out_dir / f"{jid}.meta.json"
    mp3 = out_dir / f"{jid}_a.mp3"
    opus = out_dir / f"{jid}_a.opus"
    if not meta_p.exists() or not mp3.exists():
        return None
    # publish id: keep job id (unique) — sites already use diverse ids
    sid = jid
    dst = staging_songs / sid
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mp3, dst / "song.mp3")
    if opus.exists():
        shutil.copy2(opus, dst / "song.opus")
    (dst / "lyrics.txt").write_text(lyrics_txt_from_job(job.get("lyrics") or ""), encoding="utf-8")
    # cover
    sk = jid.split("_", 1)[0]
    cov = pick_cover(covers_root, sk, jid)
    if cov:
        shutil.copy2(cov, dst / "cover.jpg")
        make_thumb(dst / "cover.jpg", dst / "cover_thumb.webp")
    dur = ffprobe_duration(dst / "song.mp3") or int(job.get("duration") or 0)
    meta = {
        "title": job["title"],
        "singer": singer_of(jid),
        "theme": "",
        "genre": (job.get("caption") or "").split(",")[0].strip(),
        "mood": "",
        "vocal": "",
        "style_prompt": job.get("caption"),
        "duration_ms": dur * 1000,
        "created": created,
        "title_en": job["title"],
        "language": job.get("lang") or "zh",
        "source_job_id": jid,
        "bpm": job.get("bpm"),
    }
    (dst / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    # placeholder timed lyrics if missing — publish step may align later
    if not (dst / "lyrics.json").exists():
        # leave absent; report later
        pass
    return build_music_entry(job, sid, dur, created)

def merge_by_id(existing: list, new_items: list) -> list:
    by = {x["id"]: x for x in existing if isinstance(x, dict) and x.get("id")}
    for x in new_items:
        by[x["id"]] = x
    # preserve old order, append new
    out = []
    seen = set()
    for x in existing:
        i = x.get("id")
        if i in by and i not in seen:
            out.append(by[i]); seen.add(i)
    for x in new_items:
        i = x["id"]
        if i not in seen:
            out.append(by[i]); seen.add(i)
    return out

def ssh_cmd(key: str, host: str, cmd: str, timeout=600) -> str:
    return subprocess.check_output(
        ["ssh", "-i", key, "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=20", f"ubuntu@{host}", cmd],
        text=True, timeout=timeout,
    )

def scp_to(key: str, host: str, local: str, remote: str):
    subprocess.check_call(["scp", "-i", key, "-o", "StrictHostKeyChecking=no", "-r", local, f"ubuntu@{host}:{remote}"])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--out", required=True, help="ACE-Step generate out dir")
    ap.add_argument("--covers", required=True)
    ap.add_argument("--staging", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--skip-align", action="store_true")
    args = ap.parse_args()

    jobs = json.loads(Path(args.jobs).read_text(encoding="utf-8"))
    out_dir = Path(args.out)
    covers = Path(args.covers)
    staging = Path(args.staging)
    songs_dir = staging / "songs"
    songs_dir.mkdir(parents=True, exist_ok=True)
    created = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

    packed = []
    missing = []
    for job in jobs:
        r = package_one(job, out_dir, songs_dir, covers, created)
        if r:
            packed.append(r)
        else:
            missing.append(job["id"])
        if args.limit and len(packed) >= args.limit:
            break

    print(f"packed={len(packed)} missing_audio={len(missing)}")
    # write provisional music catalog for new songs only
    (staging / "new_catalog.json").write_text(json.dumps(packed, ensure_ascii=False, indent=1), encoding="utf-8")

    sites = [
        {
            "id": "opendoremi",
            "host": "129.158.235.58",
            "key": "/home/box/.ssh/oracle_old_ed25519",
            "music": "/var/www/music-data",
            "web": "/var/www/opendoremi.com",
            "site": "opendoremi.com",
            "lang": "en",
        },
        {
            "id": "openduolaimi",
            "host": "129.80.198.216",
            "key": "/home/box/.ssh/oracle_a1_ed25519",
            "music": "/var/www/openduolaimi-music-data",
            "web": "/var/www/openduolaimi.com",
            "site": "openduolaimi.com",
            "lang": "zh",
        },
    ]

    if not args.live:
        print("dry-run only; not publishing")
        return

    ts = time.strftime("%Y%m%d%H%M%S")
    for site in sites:
        bak = f"~/bak-music-{ts}"
        print("backup", site["id"], bak)
        ssh_cmd(site["key"], site["host"], f"mkdir -p {bak} && cp {site['music']}/songs/catalog.json {bak}/music-catalog.json && cp {site['web']}/api/v1/catalog.json {bak}/api-catalog.json && echo BAK_OK")
        remote_cat = ssh_cmd(site["key"], site["host"], f"cat {site['music']}/songs/catalog.json")
        existing = json.loads(remote_cat)
        if not isinstance(existing, list):
            raise SystemExit(f"unexpected music catalog type on {site['id']}")
        merged = merge_by_id(existing, packed)
        # write catalogs into staging
        (songs_dir / "catalog.json").write_text(json.dumps(merged, ensure_ascii=False, indent=1), encoding="utf-8")
        api_cat = build_api_catalog(merged, site["site"], site["lang"], songs_dir)
        api_path = staging / f"api_{site['id']}_catalog.json"
        api_path.write_text(json.dumps(api_cat, ensure_ascii=False, indent=1), encoding="utf-8")

        remote_stage = f"/home/ubuntu/opendoremi-stage-{ts}"
        ssh_cmd(site["key"], site["host"], f"rm -rf {remote_stage} && mkdir -p {remote_stage}/songs {remote_stage}/api")
        # upload only new song dirs + catalogs (not entire old tree)
        for e in packed:
            local = songs_dir / e["id"]
            scp_to(site["key"], site["host"], str(local), f"{remote_stage}/songs/")
        scp_to(site["key"], site["host"], str(songs_dir / "catalog.json"), f"{remote_stage}/songs/catalog.json")
        scp_to(site["key"], site["host"], str(api_path), f"{remote_stage}/api/catalog.json")
        sync = (
            f"sudo mkdir -p {site['music']}/songs {site['web']}/api/v1 && "
            f"sudo cp -r {remote_stage}/songs/. {site['music']}/songs/ && "
            f"sudo cp {remote_stage}/songs/catalog.json {site['music']}/songs/catalog.json && "
            f"sudo cp {remote_stage}/api/catalog.json {site['web']}/api/v1/catalog.json && "
            f"sudo chown -R www-data:www-data {site['web']} {site['music']} && echo SYNC_OK"
        )
        out = ssh_cmd(site["key"], site["host"], sync, timeout=1200)
        print(site["id"], out.strip(), "music_count", len(merged), "api_count", api_cat["count"])

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""脚本4：把生成结果发布到两台 Oracle 站点。默认 dry-run，只做本地 staging。

- opendoremi.com → 旧 Oracle 129.158.235.58  /var/www/opendoremi.com + /var/www/music-data
- openduolaimi.com → 新 Oracle 129.80.198.216 /var/www/openduolaimi.com + /var/www/openduolaimi-music-data
歌手署名只用艺名；可选用 aitrim 去掉「当前音乐由AI生成」口播（无则 no-op）。
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.aitrim_notice import strip_ai_notice
from pipeline.catalog_merge import load_catalog, merge_catalogs, normalize_site_entry, write_catalog
from pipeline.config import is_dry_run, load_config, resolve_path
from pipeline.logging_util import setup_logger
from pipeline.state import update_section

log = setup_logger("publish")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="发布到两台 Oracle 音乐站")
    p.add_argument("--config", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--live", action="store_true")
    p.add_argument("--source", default=None, help="含各歌曲子目录的源目录")
    p.add_argument("--publish-limit", type=int, default=0, help="本次最多上线 N 首（0=不截断）")
    p.add_argument(
        "--existing-catalog",
        default=None,
        help="本地已有 catalog.json（dry-run/测试合并用）；live 时优先 SSH 拉取远端",
    )
    return p.parse_args()


def collect_songs(source: Path, song_files: list[str]) -> list[dict]:
    songs = []
    if not source.exists():
        return songs
    for d in sorted(source.iterdir()):
        if not d.is_dir():
            continue
        # accept either song.mp3 or <id>_a.mp3 layout
        meta = {"id": d.name, "title": d.name, "artist": "", "dir": str(d)}
        mj = d / "meta.json"
        if mj.exists():
            try:
                m = json.loads(mj.read_text(encoding="utf-8"))
                # strip forbidden labels
                m.pop("label", None)
                if "artist" in m:
                    # stage name only — strip AI virtual markers if any
                    art = str(m["artist"])
                    for bad in ("（AI 虚拟歌手）", "(AI)", "AI虚拟歌手", "AI-generated"):
                        art = art.replace(bad, "")
                    m["artist"] = art.strip()
                    meta["artist"] = m["artist"]
                meta["title"] = m.get("title") or meta["title"]
                mj.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception as e:
                log.warning("meta.json 解析失败 %s: %s", d, e)
        # ensure preferred song.mp3 / song.opus names for site
        if not (d / "song.mp3").exists():
            for cand in sorted(d.glob("*_a.mp3")) + sorted(d.glob("*.mp3")):
                shutil.copy2(cand, d / "song.mp3")
                break
        if not (d / "song.opus").exists():
            for cand in sorted(d.glob("*_a.opus")) + sorted(d.glob("*.opus")):
                shutil.copy2(cand, d / "song.opus")
                break
        present = [f for f in song_files if (d / f).exists()]
        if "song.mp3" in present or "song.opus" in present:
            meta["files"] = present
            songs.append(meta)
    return songs


def stage_local(songs: list[dict], staging: Path, song_files: list[str], do_trim: bool) -> Path:
    songs_dir = staging / "songs"
    songs_dir.mkdir(parents=True, exist_ok=True)
    catalog = []
    for s in songs:
        src = Path(s["dir"])
        dst = songs_dir / s["id"]
        dst.mkdir(parents=True, exist_ok=True)
        for f in song_files:
            sp = src / f
            if sp.exists():
                shutil.copy2(sp, dst / f)
        mp3 = dst / "song.mp3"
        if do_trim and mp3.exists():
            try:
                r = strip_ai_notice(str(mp3))
                if r:
                    log.info("已裁剪 AI 口播 %s %s", s["id"], r)
            except FileNotFoundError:
                log.info("无 ffmpeg/ffprobe，跳过 aitrim（视为 no-op）")
            except Exception as e:
                log.warning("aitrim 失败（保留原文件）: %s", e)
        entry = normalize_site_entry(
            {
                "id": s["id"],
                "title": s.get("title") or s["id"],
                "singer": s.get("artist") or "",
                "cover": f"/songs/{s['id']}/cover.jpg",
                "cover_thumb": f"/songs/{s['id']}/cover_thumb.webp",
                "opus": f"/songs/{s['id']}/song.opus",
                "mp3": f"/songs/{s['id']}/song.mp3",
            }
        )
        catalog.append(entry)
    write_catalog(songs_dir / "catalog.json", catalog)
    write_catalog(staging / "catalog.json", catalog)
    return staging


def fetch_remote_catalog(site: dict) -> list:
    from pipeline.ssh_util import connect, run

    key = site.get("ssh_key")
    key_path = str(resolve_path(key)) if key else None
    client = connect(site["host"], int(site.get("port", 22)), site["user"], key_filename=key_path)
    try:
        music = site["music_root"].rstrip("/")
        code, out, err = run(client, f"cat {music}/songs/catalog.json 2>/dev/null || echo []", timeout=120)
        if code != 0:
            log.warning("拉取远端 catalog 失败，按空列表合并: %s", err[:200])
            return []
        try:
            data = json.loads(out or "[]")
        except json.JSONDecodeError:
            return []
        if isinstance(data, list):
            return data
        return []
    finally:
        client.close()


def upload_site(
    site: dict,
    staging: Path,
    dry: bool,
    *,
    existing_catalog: list | None = None,
    publish_limit: int = 0,
    merge: bool = True,
) -> dict:
    label = site.get("label") or site["id"]
    new_cat = load_catalog(staging / "catalog.json")
    existing = list(existing_catalog or [])
    if merge:
        merged = merge_catalogs(existing, new_cat, publish_limit=publish_limit)
    else:
        merged = merge_catalogs([], new_cat, publish_limit=publish_limit)
    write_catalog(staging / "catalog.json", merged)
    write_catalog(staging / "songs" / "catalog.json", merged)
    log.info("%s catalog 合并后共 %d 首（新增候选 %d，merge=%s）", label, len(merged), len(new_cat), merge)

    if dry:
        log.info(
            "dry-run: 将同步 staging → %s@%s web=%s music=%s（不 SSH、不改线上；不重建 index.html）",
            site["user"],
            site["host"],
            site["web_root"],
            site["music_root"],
        )
        return {"status": "dry_run", "uploaded": 0, "message": f"dry-run {label}", "catalog_size": len(merged)}

    from pipeline.ssh_util import connect, run, upload_tree

    if merge and existing_catalog is None:
        existing = fetch_remote_catalog(site)
        merged = merge_catalogs(existing, new_cat, publish_limit=publish_limit)
        write_catalog(staging / "catalog.json", merged)
        write_catalog(staging / "songs" / "catalog.json", merged)

    key = site.get("ssh_key")
    key_path = str(resolve_path(key)) if key else None
    client = connect(site["host"], int(site.get("port", 22)), site["user"], key_filename=key_path)
    try:
        remote_stage = f"/home/{site['user']}/opendoremi-stage"
        run(client, f"mkdir -p {remote_stage}/songs")
        # 先上传歌曲文件（不含用合并后 catalog 覆盖时的整树）；catalog 单独写
        uploaded = upload_tree(client, staging / "songs", f"{remote_stage}/songs")
        music = site["music_root"].rstrip("/")
        web = site["web_root"].rstrip("/")
        # 只更新 catalog.json 与新歌曲目录；不改 index.html（站点前端自行读 catalog）
        cmd = (
            f"sudo mkdir -p {music}/songs {web}/api/v1 && "
            f"sudo cp -r {remote_stage}/songs/. {music}/songs/ && "
            f"sudo cp {remote_stage}/songs/catalog.json {music}/songs/catalog.json && "
            f"sudo cp {remote_stage}/songs/catalog.json {web}/api/v1/catalog.json && "
            f"sudo chown -R www-data:www-data {web} {music} && echo SYNC_OK"
        )
        code, out, err = run(client, cmd, timeout=600)
        if code != 0 or "SYNC_OK" not in out:
            raise RuntimeError(f"远程同步失败 code={code} out={out} err={err}")
        return {"status": "done", "uploaded": len(uploaded), "message": label, "catalog_size": len(merged)}
    finally:
        client.close()


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config)
    # publish has its own dry_run flag AND global
    dry = is_dry_run(cfg, cli_dry_run=args.dry_run or None, cli_live=args.live or None)
    if cfg.get("publish", {}).get("dry_run", True) and not args.live:
        dry = True
    if args.live:
        dry = False

    state_path = resolve_path(cfg["paths"]["state_file"])
    source = resolve_path(args.source or cfg["paths"].get("generate_out", "out"))
    # also accept aimusic-style out/<id>/song.mp3
    staging = resolve_path(cfg["paths"].get("publish_staging", "staging/publish"))
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, exist_ok=True)

    song_files = list(cfg.get("publish", {}).get("song_files") or ["song.mp3", "song.opus", "cover.jpg", "meta.json"])
    songs = collect_songs(source, song_files)
    # fallback: flat out/ with id_a.mp3 → synthesize per-id dirs in staging input
    if not songs:
        flat = list(source.glob("*.meta.json"))
        for meta_path in flat:
            jid = meta_path.name.replace(".meta.json", "")
            d = staging / "_src" / jid
            d.mkdir(parents=True, exist_ok=True)
            shutil.copy2(meta_path, d / "meta.json")
            for take in ("a", "b"):
                for ext in ("mp3", "opus", "wav"):
                    p = source / f"{jid}_{take}.{ext}"
                    if p.exists():
                        shutil.copy2(p, d / p.name)
            songs = collect_songs(staging / "_src", song_files)

    # 上线数目：CLI > daily.publish_count > 不截断
    pub_limit = int(args.publish_limit or 0)
    if pub_limit <= 0:
        pub_limit = int((cfg.get("daily") or {}).get("publish_count") or 0)
    if pub_limit > 0:
        songs = songs[:pub_limit]

    stage_local(songs, staging, song_files, do_trim=bool(cfg.get("publish", {}).get("strip_ai_notice", True)))
    log.info("已 staging %d 首 → %s（publish_limit=%s）", len(songs), staging, pub_limit or "none")

    existing = load_catalog(args.existing_catalog) if args.existing_catalog else []
    merge = bool(cfg.get("publish", {}).get("merge_remote_catalog", True))
    if cfg.get("publish", {}).get("rebuild_index_html"):
        log.warning("rebuild_index_html=true 但本脚本拒绝改线上 index.html（站点读 catalog.json）")

    pub_state = {}
    rc = 0
    for site in cfg.get("publish", {}).get("sites", []):
        sid = site["id"]
        try:
            result = upload_site(
                site,
                staging,
                dry=dry,
                existing_catalog=existing if dry or args.existing_catalog else None,
                publish_limit=0,  # songs 已截断；合并时不再次截断 new
                merge=merge,
            )
            pub_state[sid] = result
        except Exception as e:
            log.exception("发布失败 %s", sid)
            pub_state[sid] = {"status": "error", "uploaded": 0, "message": str(e)}
            rc = 1
        update_section(state_path, "publish", {sid: pub_state[sid]})
    return rc


if __name__ == "__main__":
    raise SystemExit(main())

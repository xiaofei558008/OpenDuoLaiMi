"""曲库 catalog 合并：新歌并入线上已有条目，按 id 去重，避免抹掉旧歌。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_catalog(path: str | Path | None) -> list[dict[str, Any]]:
    if not path:
        return []
    p = Path(path)
    if not p.exists():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict) and x.get("id")]
    if isinstance(data, dict) and isinstance(data.get("songs"), list):
        return [x for x in data["songs"] if isinstance(x, dict) and x.get("id")]
    return []


def normalize_site_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """对齐 opendoremi 线上 catalog 字段；默认 Opus，MP3 兜底。歌手只用艺名。"""
    e = dict(entry)
    sid = str(e.get("id") or "").strip()
    if not sid:
        raise ValueError("catalog entry 缺少 id")
    singer = str(e.get("singer") or e.get("artist") or "").strip()
    for bad in ("（AI 虚拟歌手）", "(AI)", "AI虚拟歌手", "AI-generated", "AI 生成"):
        singer = singer.replace(bad, "")
    singer = singer.strip()
    title = str(e.get("title") or sid).strip()
    out: dict[str, Any] = {
        "id": sid,
        "title": title,
        "singer": singer,
        "cover": e.get("cover") or f"/songs/{sid}/cover.jpg",
        "cover_thumb": e.get("cover_thumb") or f"/songs/{sid}/cover_thumb.webp",
        "opus": e.get("opus") or e.get("audio") or f"/songs/{sid}/song.opus",
        "mp3": e.get("mp3") or e.get("audio_fallback") or f"/songs/{sid}/song.mp3",
    }
    # 保留线上其它字段（theme/genre/…），但不引入 AI 标签
    for k, v in e.items():
        if k in out or k in {"artist", "audio", "audio_fallback", "label"}:
            continue
        if isinstance(v, str) and ("AI-generated" in v or "AI 生成" in v):
            continue
        out[k] = v
    out.pop("label", None)
    return out


def merge_catalogs(
    existing: list[dict[str, Any]],
    new_entries: list[dict[str, Any]],
    *,
    publish_limit: int = 0,
) -> list[dict[str, Any]]:
    """existing 在前；同 id 时以 new 覆盖；可选只采纳 new 的前 N 首。"""
    incoming = list(new_entries)
    if publish_limit and publish_limit > 0:
        incoming = incoming[:publish_limit]
    by_id: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for raw in existing:
        try:
            e = normalize_site_entry(raw)
        except ValueError:
            continue
        if e["id"] not in by_id:
            order.append(e["id"])
        by_id[e["id"]] = e
    for raw in incoming:
        try:
            e = normalize_site_entry(raw)
        except ValueError:
            continue
        if e["id"] not in by_id:
            order.append(e["id"])
        by_id[e["id"]] = e
    return [by_id[i] for i in order]


def write_catalog(path: str | Path, catalog: list[dict[str, Any]]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

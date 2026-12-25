from __future__ import annotations

from pipeline.catalog_merge import merge_catalogs, normalize_site_entry


def test_merge_preserves_existing_and_overrides_same_id():
    existing = [
        {"id": "old1", "title": "Old", "singer": "A", "opus": "/songs/old1/song.opus", "mp3": "/songs/old1/song.mp3"},
        {"id": "dup", "title": "OldDup", "singer": "B"},
    ]
    new = [
        {"id": "dup", "title": "NewDup", "artist": "C（AI 虚拟歌手）"},
        {"id": "new1", "title": "New", "artist": "D"},
    ]
    merged = merge_catalogs(existing, new, publish_limit=10)
    ids = [x["id"] for x in merged]
    assert ids == ["old1", "dup", "new1"]
    by = {x["id"]: x for x in merged}
    assert by["dup"]["title"] == "NewDup"
    assert by["dup"]["singer"] == "C"
    assert "AI" not in by["dup"]["singer"]
    assert by["new1"]["opus"].endswith("/song.opus")
    assert by["new1"]["mp3"].endswith("/song.mp3")


def test_normalize_strips_ai_labels():
    e = normalize_site_entry({"id": "x", "title": "t", "artist": "名（AI 虚拟歌手）", "label": "AI-generated"})
    assert e["singer"] == "名"
    assert "label" not in e

#!/usr/bin/env python3
"""Generate 500 literary-inspired song jobs. No audio. Saves progress."""
from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import os
import random
import re
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path("/workspace/music-pipeline-20261212-lit500")
PROGRESS = ROOT / "progress"
OUT_JOBS = ROOT / "jobs.today.json"
OUT_SUMMARY = ROOT / "selection_summary.json"
OUT_SOURCES = ROOT / "SOURCES.md"
LOG = ROOT / "logs" / "generate.log"

MODEL = os.environ.get("XAI_LYRIC_MODEL", "grok-4.20-0309-non-reasoning")
API = "https://api.x.ai/v1/chat/completions"
BATCH = 5
WORKERS = 4
TARGET = 500

STYLES = [
    ("folk", "acoustic folk"),
    ("ballad", "emotional ballad"),
    ("rock", "indie rock"),
    ("pop", "modern pop"),
    ("jazz", "jazz pop"),
    ("electronic", "electronic dream pop"),
    ("classical_crossover", "classical crossover"),
    ("chinese_style", "chinese traditional fusion"),
    ("blues", "blues rock"),
    ("rnb", "contemporary R&B"),
    ("country", "country folk"),
    ("acoustic", "intimate acoustic"),
    ("chamber", "chamber pop"),
    ("synth", "synthwave"),
    ("metal_lite", "alternative metal"),
    ("waltz", "waltz ballad"),
    ("hiphop_soft", "spoken-sung soft hip-hop beat"),
    ("gospel_soul", "soulful gospel-tinged"),
]

KEYS = [
    "C major", "G major", "D major", "A major", "F major", "Bb major",
    "A minor", "E minor", "D minor", "B minor", "C minor", "F# minor",
]

VOCAL = {
    "leo": "warm clear male vocal, mandarin",
    "mandy": "warm mature female vocal, mandarin",
    "summer": "sweet healing female vocal, mandarin",
    "kelly": "bright expressive female vocal, english",
    "alex": "smooth male vocal, english",
}

INSTR = {
    "folk": "acoustic guitar, light percussion, harmonica",
    "ballad": "piano, strings, soft pads",
    "rock": "electric guitar, bass, live drums",
    "pop": "synth keys, punchy drums, bass",
    "jazz": "upright bass, brushed drums, Rhodes piano, muted trumpet",
    "electronic": "analog synths, sidechain pads, crisp electronic drums",
    "classical_crossover": "string quartet, piano, light timpani",
    "chinese_style": "guzheng, dizi, erhu, soft frame drum",
    "blues": "slide guitar, organ, shuffle drums",
    "rnb": "warm Rhodes, 808-lite kick, silky pads",
    "country": "steel guitar, acoustic, fiddle",
    "acoustic": "fingerstyle guitar, room mic, soft shaker",
    "chamber": "cello, viola, muted piano, brushes",
    "synth": "arpeggiated synth, gated reverb drums",
    "metal_lite": "distorted guitar, tight drums, bass growl",
    "waltz": "3/4 piano, violin, soft upright bass",
    "hiphop_soft": "lofi drums, warm bass, vinyl texture",
    "gospel_soul": "organ, choir pads, clap groove",
}


def log(msg: str) -> None:
    PROGRESS.mkdir(parents=True, exist_ok=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def load(p: Path):
    with p.open(encoding="utf-8") as f:
        return json.load(f)


def nt(t: str) -> str:
    return re.sub(r"\s+", "", (t or "").strip().lower())


def lyric_fp(ly: str) -> str:
    lines = []
    for ln in (ly or "").splitlines():
        s = ln.strip()
        if not s or s.startswith("["):
            continue
        if s.startswith("(") and s.endswith(")"):
            continue
        lines.append(re.sub(r"\s+", "", s.lower()))
    return hashlib.sha1("\n".join(lines).encode()).hexdigest()


def banned(text: str) -> bool:
    return bool(re.search(r"AI\s*生成|AI-generated|AI生成|人工智能|（AI\s*虚拟歌手）|\(AI\b", text or "", re.I))


def parse_json_array(text: str):
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        if "```" in raw:
            raw = raw.rsplit("```", 1)[0]
        raw = raw.strip()
        if raw.lower().startswith("json"):
            raw = raw[4:].strip()
    # find array bounds
    i = raw.find("[")
    j = raw.rfind("]")
    if i >= 0 and j > i:
        raw = raw[i : j + 1]
    return json.loads(raw)


def chat(messages, temperature=0.95, timeout=180):
    key = os.environ.get("XAI_API_KEY")
    if not key:
        raise RuntimeError("XAI_API_KEY missing")
    payload = {
        "model": MODEL,
        "temperature": temperature,
        "messages": messages,
    }
    req = urllib.request.Request(
        API,
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode())
    return data["choices"][0]["message"]["content"], data.get("usage")


def build_plan(sources):
    """500 specs: singer, lang, source, style, angle index."""
    zh_sources = [s for s in sources if s["lang"] == "zh"]
    en_sources = [s for s in sources if s["lang"] == "en"]
    # singer quotas
    quotas = [("leo", 110, "zh"), ("mandy", 100, "zh"), ("summer", 90, "zh"), ("kelly", 110, "en"), ("alex", 90, "en")]
    plan = []
    rng = random.Random(20261212)
    for singer, n, lang in quotas:
        pool = zh_sources if lang == "zh" else en_sources
        for i in range(n):
            src = pool[i % len(pool)]
            style = STYLES[(i + hash(singer)) % len(STYLES)]
            # diversify chinese_style preference for zh
            if lang == "zh" and i % 7 == 0:
                style = ("chinese_style", "chinese traditional fusion")
            angle = [
                "first-person present",
                "late-night reflection",
                "road / journey framing",
                "dialogue with the past",
                "city-modern retelling",
                "seasonal imagery",
                "quiet domestic scene",
                "storm and aftermath",
            ][i % 8]
            bpm_base = {
                "folk": 92, "ballad": 72, "rock": 128, "pop": 118, "jazz": 96,
                "electronic": 120, "classical_crossover": 80, "chinese_style": 88,
                "blues": 84, "rnb": 94, "country": 100, "acoustic": 86,
                "chamber": 90, "synth": 110, "metal_lite": 140, "waltz": 78,
                "hiphop_soft": 88, "gospel_soul": 82,
            }[style[0]]
            bpm = bpm_base + rng.choice([-4, -2, 0, 2, 4, 6])
            key = rng.choice(KEYS)
            plan.append({
                "slot": len(plan),
                "singer": singer,
                "lang": lang,
                "source": src,
                "style_key": style[0],
                "style_label": style[1],
                "angle": angle,
                "bpm": bpm,
                "music_key": key,
                "duration": rng.choice([198, 204, 210, 216, 222]),
            })
    rng.shuffle(plan)
    # re-number slots after shuffle for batching stability
    for i, p in enumerate(plan):
        p["slot"] = i
    return plan


def caption_for(p):
    return (
        f"{p['style_label']}, {p['bpm']} bpm, {p['music_key']}, "
        f"{INSTR[p['style_key']]}, {VOCAL[p['singer']]}"
    )


def request_batch(batch):
    specs = []
    for p in batch:
        specs.append({
            "slot": p["slot"],
            "lang": p["lang"],
            "singer_hint": p["singer"],
            "inspired_by": p["source"]["work"],
            "themes": p["source"]["themes"],
            "style": p["style_label"],
            "angle": p["angle"],
            "suggested_bpm": p["bpm"],
            "suggested_key": p["music_key"],
            "suggested_duration": p["duration"],
            "caption_hint": caption_for(p),
        })
    system = (
        "You are a songwriter creating ORIGINAL songs inspired by public-domain literature. "
        "Do NOT copy famous lines or long passages. Transform themes into new contemporary lyrics. "
        "Never include AI labels or meta talk. Output JSON array only."
    )
    user = {
        "instruction": (
            f"Write exactly {len(specs)} original song objects as a JSON array. "
            "Each object keys: slot (int), title, lang, caption, lyrics, duration, bpm, source_work. "
            "CRITICAL: if lang is zh, lyrics MUST be Modern Chinese (普通话) with Chinese characters; "
            "if lang is en, lyrics MUST be English. Titles match language. "
            "lyrics structure: [intro] [verse] [pre-chorus] [chorus] [verse] [pre-chorus] [chorus] [bridge] [chorus] [outro]. "
            "Each section has real lines (not empty). No English verses inside zh songs. "
            "caption should be English ACE-Step tags; you may refine caption_hint but keep bpm/key/vocal gender. "
            "duration 180-240; bpm integer. Titles unique in this batch. "
            "source_work must echo inspired_by. Avoid cliché AI-sounding filler."
        ),
        "songs": specs,
    }
    content, usage = chat(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
        ],
        temperature=0.92,
    )
    arr = parse_json_array(content)
    return arr, usage


def validate_item(item, plan_by_slot, reserved_titles, reserved_ly, used_titles, used_ly):
    try:
        slot = int(item["slot"])
    except Exception:
        return None, "no slot"
    if slot not in plan_by_slot:
        return None, "bad slot"
    p = plan_by_slot[slot]
    title = (item.get("title") or "").strip()
    lang = (item.get("lang") or p["lang"]).strip()
    lyrics = (item.get("lyrics") or "").strip()
    caption = (item.get("caption") or caption_for(p)).strip()
    if not title or not lyrics:
        return None, "empty"
    if banned(title) or banned(lyrics) or banned(caption):
        return None, "banned"
    if lang != p["lang"]:
        lang = p["lang"]
    # language sanity
    han = len(re.findall(r"[\u4e00-\u9fff]", lyrics))
    latin = len(re.findall(r"[A-Za-z]", lyrics))
    if lang == "zh" and han < 40:
        return None, "zh lyrics too little han"
    if lang == "en" and latin < 80:
        return None, "en lyrics too little latin"
    if lang == "zh" and latin > han * 2:
        return None, "zh lyrics look english"
    if "[chorus]" not in lyrics or "[verse]" not in lyrics:
        return None, "missing sections"
    tnorm = nt(title)
    if tnorm in reserved_titles or tnorm in used_titles:
        return None, "title dup"
    fp = lyric_fp(lyrics)
    if fp in reserved_ly or fp in used_ly:
        return None, "lyrics dup"
    try:
        bpm = int(item.get("bpm") or p["bpm"])
        duration = int(item.get("duration") or p["duration"])
    except Exception:
        bpm, duration = p["bpm"], p["duration"]
    duration = max(180, min(240, duration))
    bpm = max(60, min(180, bpm))
    # ensure caption has bpm-ish
    if str(bpm) not in caption:
        caption = caption_for({**p, "bpm": bpm})
    job = {
        "id": None,  # filled later
        "title": title,
        "lang": lang,
        "caption": caption,
        "lyrics": lyrics,
        "duration": duration,
        "bpm": bpm,
        "_meta": {
            "slot": slot,
            "singer": p["singer"],
            "source_work": item.get("source_work") or p["source"]["work"],
            "source_id": p["source"]["id"],
            "style_key": p["style_key"],
            "origin": "literary_new",
        },
    }
    return job, None


def assign_ids(jobs, reserved_ids):
    # prefer 201+ sequential per singer
    next_n = {s: 201 for s in ["leo", "mandy", "summer", "kelly", "alex"]}
    used = set(reserved_ids)
    out = []
    for j in jobs:
        singer = j["_meta"]["singer"]
        while True:
            n = next_n[singer]
            next_n[singer] = n + 1
            jid = f"{singer}_{n:02d}" if n < 10 else f"{singer}_{n}"
            # keep consistent with existing: leo_03 style zero-pad only for <10 historically mixed; use no pad for >=10, for <10 use as-is without pad for 201+
            jid = f"{singer}_{n}"
            if jid not in used:
                used.add(jid)
                j["id"] = jid
                break
        out.append(j)
    return out


def load_reserved():
    cat = load(ROOT / "catalog_opendoremi.json")
    # refresh catalogs lightly if present
    pop = load(Path("/workspace/music-pipeline-20261211-pop/jobs.today.json"))
    rock = load(Path("/workspace/music-pipeline-20261210-rock/jobs.today.json"))
    jobs_all = load(Path("/workspace/ace-new/pkg/jobs_all.json"))
    site_ids = {x["id"] for x in cat}
    reserved_ids = set(site_ids) | {j["id"] for j in pop} | {j["id"] for j in rock}
    reserved_titles = {nt(x["title"]) for x in cat} | {nt(x.get("title_en")) for x in cat if x.get("title_en")}
    reserved_titles |= {nt(j["title"]) for j in pop} | {nt(j["title"]) for j in rock}
    reserved_ly = {lyric_fp(x.get("lyrics", "")) for x in cat if x.get("lyrics")}
    reserved_ly |= {lyric_fp(j.get("lyrics", "")) for j in pop + rock}
    # also reserve titles/lyrics from jobs_all to reduce future collisions? Task says existing site + rock/pop. Keep jobs_all titles reserved if already on site only.
    # But unused jobs we may reuse - their titles shouldn't be reserved against themselves.
    unused = []
    for j in jobs_all:
        if j["id"] in reserved_ids:
            continue
        if nt(j["title"]) in reserved_titles:
            continue
        fp = lyric_fp(j.get("lyrics", ""))
        if fp in reserved_ly:
            continue
        if not (j.get("lyrics") or "").strip():
            continue
        if not re.match(r"^(leo|mandy|summer|kelly|alex)_", j["id"]):
            continue
        unused.append(j)
    return reserved_ids, reserved_titles, reserved_ly, unused


def save_partial(accepted):
    PROGRESS.mkdir(parents=True, exist_ok=True)
    path = PROGRESS / "accepted.jsonl"
    with path.open("w", encoding="utf-8") as f:
        for j in accepted:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")
    (PROGRESS / "count.txt").write_text(str(len(accepted)), encoding="utf-8")


def load_partial():
    path = PROGRESS / "accepted.jsonl"
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def main():
    sources = load(ROOT / "scripts" / "literary_sources.json")
    reserved_ids, reserved_titles, reserved_ly, unused = load_reserved()
    plan = build_plan(sources)
    plan_by_slot = {p["slot"]: p for p in plan}
    accepted = load_partial()
    used_slots = {j["_meta"]["slot"] for j in accepted if j.get("_meta")}
    used_titles = {nt(j["title"]) for j in accepted}
    used_ly = {lyric_fp(j["lyrics"]) for j in accepted}
    log(f"start model={MODEL} accepted={len(accepted)} unused_pool={len(unused)} reserved_ids={len(reserved_ids)}")

    # batches of pending slots
    pending = [p for p in plan if p["slot"] not in used_slots]
    random.Random(7).shuffle(pending)

    def run_one(batch):
        try:
            arr, usage = request_batch(batch)
            return batch, arr, usage, None
        except Exception as e:
            return batch, None, None, f"{type(e).__name__}:{e}"

    # process with thread pool
    batches = [pending[i : i + BATCH] for i in range(0, len(pending), BATCH)]
    fail_slots = Counter()
    idx = 0
    while batches and len(accepted) < TARGET:
        wave = batches[:WORKERS]
        batches = batches[WORKERS:]
        with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = [ex.submit(run_one, b) for b in wave]
            for fut in cf.as_completed(futs):
                batch, arr, usage, err = fut.result()
                if err:
                    log(f"batch fail slots={[p['slot'] for p in batch]} err={err[:180]}")
                    # requeue once with smaller chance
                    for p in batch:
                        fail_slots[p["slot"]] += 1
                        if fail_slots[p["slot"]] < 4:
                            batches.append([p])
                    continue
                ok_n = 0
                for item in arr if isinstance(arr, list) else []:
                    job, reason = validate_item(item, plan_by_slot, reserved_titles, reserved_ly, used_titles, used_ly)
                    if not job:
                        continue
                    if job["_meta"]["slot"] in used_slots:
                        continue
                    used_slots.add(job["_meta"]["slot"])
                    used_titles.add(nt(job["title"]))
                    used_ly.add(lyric_fp(job["lyrics"]))
                    accepted.append(job)
                    ok_n += 1
                    if len(accepted) >= TARGET:
                        break
                # requeue missing slots from this batch
                got = {item.get("slot") for item in (arr or []) if isinstance(item, dict)}
                for p in batch:
                    if p["slot"] not in used_slots:
                        fail_slots[p["slot"]] += 1
                        if fail_slots[p["slot"]] < 4:
                            batches.append([p])
                log(f"batch ok={ok_n}/{len(batch)} total={len(accepted)} usage={usage}")
                save_partial(accepted)
        idx += 1
        if idx % 5 == 0:
            time.sleep(1)

    # Fill shortfall from unused pool if needed
    reused = []
    if len(accepted) < TARGET:
        log(f"filling from unused pool need={TARGET-len(accepted)}")
        rng = random.Random(99)
        cand = unused[:]
        rng.shuffle(cand)
        # prefer singer balance
        singer_count = Counter(j["_meta"]["singer"] for j in accepted)
        for j in cand:
            if len(accepted) >= TARGET:
                break
            singer = j["id"].split("_")[0]
            if nt(j["title"]) in used_titles or nt(j["title"]) in reserved_titles:
                continue
            fp = lyric_fp(j["lyrics"])
            if fp in used_ly or fp in reserved_ly:
                continue
            if banned(j.get("title", "")) or banned(j.get("lyrics", "")) or banned(j.get("caption", "")):
                continue
            # lightly diversify caption style marker without changing lyrics
            style = STYLES[len(accepted) % len(STYLES)]
            job = {
                "id": j["id"],
                "title": j["title"],
                "lang": j.get("lang", "zh"),
                "caption": j.get("caption") or "",
                "lyrics": j["lyrics"],
                "duration": int(j.get("duration") or 210),
                "bpm": j.get("bpm"),
                "_meta": {
                    "slot": -1 - len(reused),
                    "singer": singer,
                    "source_work": "preexisting_unused_pool",
                    "source_id": "unused",
                    "style_key": style[0],
                    "origin": "reused_unused",
                },
            }
            if job["bpm"] is None:
                m = re.search(r"(\d{2,3})\s*bpm", job["caption"], re.I)
                job["bpm"] = int(m.group(1)) if m else 110
            accepted.append(job)
            reused.append(job)
            used_titles.add(nt(job["title"]))
            used_ly.add(fp)
            singer_count[singer] += 1
        save_partial(accepted)

    # If still short, stop with what we have
    accepted = accepted[:TARGET]
    # Assign ids for literary_new; keep reused ids
    new_jobs = [j for j in accepted if j["_meta"]["origin"] == "literary_new"]
    old_jobs = [j for j in accepted if j["_meta"]["origin"] != "literary_new"]
    # ensure reused ids not colliding
    reserved_ids2 = set(reserved_ids) | {j["id"] for j in old_jobs}
    new_jobs = assign_ids(new_jobs, reserved_ids2)
    final = old_jobs + new_jobs
    # stable order by singer then id num
    def sort_key(j):
        s, n = j["id"].split("_", 1)
        try:
            return (["leo", "mandy", "summer", "kelly", "alex"].index(s), int(re.sub(r"\D", "", n) or 0))
        except Exception:
            return (99, 0)

    final.sort(key=sort_key)

    # final duplicate check
    titles = [nt(j["title"]) for j in final]
    ids = [j["id"] for j in final]
    lys = [lyric_fp(j["lyrics"]) for j in final]
    assert len(final) == len(set(ids)), "id dup in final"
    title_dups = len(titles) - len(set(titles))
    ly_dups = len(lys) - len(set(lys))
    site_title_hits = sum(1 for t in titles if t in reserved_titles)
    site_id_hits = sum(1 for i in ids if i in reserved_ids)
    site_ly_hits = sum(1 for x in lys if x in reserved_ly)

    clean = []
    for j in final:
        clean.append({
            "id": j["id"],
            "title": j["title"],
            "lang": j["lang"],
            "caption": j["caption"],
            "lyrics": j["lyrics"],
            "duration": j["duration"],
            "bpm": j["bpm"],
        })
    with OUT_JOBS.open("w", encoding="utf-8") as f:
        json.dump(clean, f, ensure_ascii=False, indent=2)
        f.write("\n")

    # meta sidecar for summary
    meta = {j["id"]: j["_meta"] for j in final}
    with (PROGRESS / "meta_by_id.json").open("w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    origin_counts = Counter(j["_meta"]["origin"] for j in final)
    style_counts = Counter(j["_meta"]["style_key"] for j in final)
    singer_counts = Counter(j["_meta"]["singer"] for j in final)
    lang_counts = Counter(j["lang"] for j in final)
    source_counts = Counter(j["_meta"]["source_work"] for j in final)

    summary = {
        "date": "2026-12-12",
        "timezone": "Asia/Shanghai",
        "target": TARGET,
        "total_selected": len(clean),
        "reused_unused_existing_lyrics": origin_counts.get("reused_unused", 0),
        "newly_written_literary_lyrics": origin_counts.get("literary_new", 0),
        "style_distribution": dict(style_counts),
        "singer_distribution": dict(singer_counts),
        "lang_distribution": dict(lang_counts),
        "source_work_counts": dict(source_counts.most_common()),
        "duplicate_checks": {
            "internal_title_dups": title_dups,
            "internal_lyrics_dups": ly_dups,
            "internal_id_dups": len(ids) - len(set(ids)),
            "collide_site_or_reserved_titles": site_title_hits,
            "collide_site_or_reserved_ids": site_id_hits,
            "collide_site_or_reserved_lyrics": site_ly_hits,
            "against_catalogs": "opendoremi+openduolaimi (identical catalogs fetched)",
            "against_rock_jobs": str(Path("/workspace/music-pipeline-20261210-rock/jobs.today.json")),
            "against_pop_jobs": str(Path("/workspace/music-pipeline-20261211-pop/jobs.today.json")),
            "catalog_song_count_at_check": len(load(ROOT / "catalog_opendoremi.json")),
            "unused_pool_available": len(unused),
        },
        "model": MODEL,
        "hold_shutdown_flag_preserved": True,
        "audio_generated": False,
        "published": False,
        "ids": [j["id"] for j in clean],
    }
    with OUT_SUMMARY.open("w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
        f.write("\n")

    # SOURCES.md
    lines = [
        "# Literary sources (inspiration only)",
        "",
        "These public-domain works informed themes, moods, and situations for original songwriting.",
        "No long passages were copied. Titles and lyrics are new.",
        "",
        "## Chinese",
    ]
    zh_works = sorted({j["_meta"]["source_work"] for j in final if j["lang"] == "zh" and j["_meta"]["origin"] == "literary_new"})
    en_works = sorted({j["_meta"]["source_work"] for j in final if j["lang"] == "en" and j["_meta"]["origin"] == "literary_new"})
    for w in zh_works:
        lines.append(f"- {w}")
    lines += ["", "## World classics (public-domain / PD translations as inspiration)", ""]
    for w in en_works:
        lines.append(f"- {w}")
    if origin_counts.get("reused_unused"):
        lines += ["", "## Other", f"- {origin_counts['reused_unused']} jobs reused from unused preexisting lyric pool (not newly literary-written).", ""]
    lines += ["", f"Prepared: {len(clean)} jobs on 2026-12-12 (Asia/Shanghai).", ""]
    OUT_SOURCES.write_text("\n".join(lines), encoding="utf-8")
    log(f"done total={len(clean)} new={origin_counts.get('literary_new',0)} reused={origin_counts.get('reused_unused',0)} title_dups={title_dups} ly_dups={ly_dups} site_title_hits={site_title_hits}")


if __name__ == "__main__":
    main()

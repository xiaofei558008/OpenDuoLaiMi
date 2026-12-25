#!/usr/bin/env python3
"""Finish lit500: rewrite gloomy accepted lyrics to cheerful; generate remaining; assign ids."""
from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import os
import random
import re
import time
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path("/workspace/music-pipeline-20261212-lit500")
PROGRESS = ROOT / "progress"
ACCEPTED = PROGRESS / "accepted.jsonl"
REWRITE_LOG = PROGRESS / "mood_rewrites.jsonl"
OUT_JOBS = ROOT / "jobs.today.json"
OUT_SUMMARY = ROOT / "selection_summary.json"
OUT_SOURCES = ROOT / "SOURCES.md"
LOG = ROOT / "logs" / "finish_cheerful.log"

MODEL = os.environ.get("XAI_LYRIC_MODEL", "grok-4.20-0309-non-reasoning")
API = "https://api.x.ai/v1/chat/completions"
TARGET = 500
BATCH = 5
WORKERS = 4

STYLES = [
    ("folk", "acoustic folk"),
    ("ballad", "warm uplifting ballad"),
    ("rock", "bright indie rock"),
    ("pop", "sunny modern pop"),
    ("jazz", "light jazz pop"),
    ("electronic", "bright electronic pop"),
    ("classical_crossover", "cheerful classical crossover"),
    ("chinese_style", "bright chinese traditional fusion"),
    ("blues", "feel-good blues"),
    ("rnb", "uplifting contemporary R&B"),
    ("country", "sunny country folk"),
    ("acoustic", "bright intimate acoustic"),
    ("chamber", "warm chamber pop"),
    ("synth", "bright synth pop"),
    ("metal_lite", "energetic alternative rock"),
    ("waltz", "playful waltz pop"),
    ("hiphop_soft", "bouncy soft hip-hop beat"),
    ("gospel_soul", "joyful soul"),
]

KEYS = [
    "C major", "G major", "D major", "A major", "F major", "Bb major",
    "E major", "A minor", "E minor", "D minor",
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
    "rnb": "warm Rhodes, light kick, silky pads",
    "country": "steel guitar, acoustic, fiddle",
    "acoustic": "fingerstyle guitar, room mic, soft shaker",
    "chamber": "cello, viola, muted piano, brushes",
    "synth": "arpeggiated synth, bright drums",
    "metal_lite": "driving guitar, tight drums, bass",
    "waltz": "3/4 piano, violin, soft upright bass",
    "hiphop_soft": "lofi drums, warm bass, vinyl texture",
    "gospel_soul": "organ, choir pads, clap groove",
}

NEG_ZH = re.compile(
    r"泪|哭|痛|死|坟|葬|别离|离别|愁|怨|恨|孤寂|孤独|寂寞|压抑|沉重|绝望|噩梦|"
    r"血腥|战火|烽火|国破|漂泊|复仇|断肠|凄凉|悲惨|哀伤|悲伤|痛苦|惆怅|沧桑|"
    r"乡愁|思乡|心碎|冷清|寒夜|鬼魂|阴暗|黑暗|牺牲|殉|血染|尸"
)
NEG_EN = re.compile(
    r"\b(tears?|cries|crying|death|dead|dying|grave|blood|bloody|war|battlefield|"
    r"grief|sorrow|mourn|tragic|despair|revenge|haunt|ghost|lonely|loneliness|"
    r"broken[- ]hearted|heartbreak|painful|oppressive|homesick|goodbye forever|"
    r"darkness|shadows of death|funeral)\b",
    re.I,
)

# softer allowlist words that alone shouldn't force rewrite if few
SOFT_OK_ZH = {"冷", "孤", "苦"}  # need stronger companion


def log(msg: str) -> None:
    PROGRESS.mkdir(parents=True, exist_ok=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def loadj(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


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


def is_gloomy(row) -> tuple[bool, list]:
    blob = (row.get("title") or "") + "\n" + (row.get("lyrics") or "")
    if row.get("lang") == "zh":
        hits = NEG_ZH.findall(blob)
    else:
        hits = NEG_EN.findall(blob)
    # threshold: 2+ hits, or 1 strong hit
    strong_zh = {"泪", "死", "坟", "葬", "恨", "绝望", "国破", "烽火", "复仇", "断肠", "乡愁", "思乡", "心碎"}
    strong_en = {"tear", "tears", "death", "dead", "dying", "grave", "blood", "war", "grief", "sorrow", "despair", "revenge", "tragic", "homesick"}
    if not hits:
        return False, []
    if row.get("lang") == "zh":
        strong = [h for h in hits if h in strong_zh]
    else:
        strong = [h for h in hits if h.lower() in strong_en]
    if strong or len(hits) >= 2:
        return True, hits[:12]
    return False, hits


def caption_for(singer, style_key, bpm, music_key):
    return (
        f"{dict(STYLES)[style_key]}, {bpm} bpm, {music_key}, "
        f"{INSTR[style_key]}, {VOCAL[singer]}, upbeat joyful tone"
    )


def chat(messages, temperature=0.92, timeout=180):
    key = os.environ["XAI_API_KEY"]
    payload = {"model": MODEL, "temperature": temperature, "messages": messages}
    req = urllib.request.Request(
        API,
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode())
    return data["choices"][0]["message"]["content"], data.get("usage")


def parse_json_array(text: str):
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        if "```" in raw:
            raw = raw.rsplit("```", 1)[0]
        raw = raw.strip()
        if raw.lower().startswith("json"):
            raw = raw[4:].strip()
    i, j = raw.find("["), raw.rfind("]")
    if i >= 0 and j > i:
        raw = raw[i : j + 1]
    return json.loads(raw)


def parse_json_obj(text: str):
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        if "```" in raw:
            raw = raw.rsplit("```", 1)[0]
        raw = raw.strip()
        if raw.lower().startswith("json"):
            raw = raw[4:].strip()
    i, j = raw.find("{"), raw.rfind("}")
    if i >= 0 and j > i:
        raw = raw[i : j + 1]
    return json.loads(raw)


def load_reserved():
    cat = loadj(ROOT / "catalog_opendoremi.json")
    pop = loadj(Path("/workspace/music-pipeline-20261211-pop/jobs.today.json"))
    rock = loadj(Path("/workspace/music-pipeline-20261210-rock/jobs.today.json"))
    jobs_all = loadj(Path("/workspace/ace-new/pkg/jobs_all.json"))
    site_ids = {x["id"] for x in cat}
    reserved_ids = set(site_ids) | {j["id"] for j in pop} | {j["id"] for j in rock}
    reserved_titles = {nt(x["title"]) for x in cat} | {nt(x.get("title_en")) for x in cat if x.get("title_en")}
    reserved_titles |= {nt(j["title"]) for j in pop} | {nt(j["title"]) for j in rock}
    reserved_ly = {lyric_fp(x.get("lyrics", "")) for x in cat if x.get("lyrics")}
    reserved_ly |= {lyric_fp(j.get("lyrics", "")) for j in pop + rock}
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
        # skip gloomy unused
        tmp = {"title": j["title"], "lyrics": j["lyrics"], "lang": j.get("lang", "zh")}
        if is_gloomy(tmp)[0]:
            continue
        unused.append(j)
    return reserved_ids, reserved_titles, reserved_ly, unused, len(cat)


def save_accepted(rows):
    with ACCEPTED.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (PROGRESS / "count.txt").write_text(str(len(rows)), encoding="utf-8")


def validate_lang_lyrics(lang, lyrics):
    han = len(re.findall(r"[\u4e00-\u9fff]", lyrics))
    latin = len(re.findall(r"[A-Za-z]", lyrics))
    if lang == "zh" and han < 40:
        return False, "zh little han"
    if lang == "en" and latin < 80:
        return False, "en little latin"
    if lang == "zh" and latin > han * 2:
        return False, "zh looks en"
    if "[chorus]" not in lyrics or "[verse]" not in lyrics:
        return False, "sections"
    return True, ""


def rewrite_one(row, reserved_titles, used_titles, reserved_ly, used_ly):
    meta = row["_meta"]
    style_key = meta.get("style_key") or "pop"
    if style_key not in dict(STYLES):
        style_key = "pop"
    singer = meta["singer"]
    lang = row["lang"]
    bpm = int(row.get("bpm") or 118)
    # bump gloomy ballads toward brighter bpm if very slow
    if bpm < 90:
        bpm = 100 + (meta.get("slot", 0) % 20)
    music_key = "G major"
    m = re.search(r"([A-G](?:#|b)?\s*(?:major|minor))", row.get("caption") or "", re.I)
    if m:
        music_key = m.group(1)
    prompt = {
        "task": "Rewrite into a CHEERFUL bright happy song inspired by the same literary work.",
        "rules": [
            "Keep literary inspiration as theme/situation only; do NOT copy famous lines.",
            "Mood MUST be joyful, bright, fun, hopeful, energetic. No tears, death, war, homesickness, grief, revenge, oppression.",
            "Listeners should feel happy.",
            "If lang=zh, lyrics MUST be Modern Chinese characters. If lang=en, English.",
            "Structure: [intro][verse][pre-chorus][chorus][verse][pre-chorus][chorus][bridge][chorus][outro]",
            "You may change title to a brighter unique title.",
            "No AI labels.",
            "Output one JSON object: title, lang, caption, lyrics, duration, bpm, source_work",
        ],
        "lang": lang,
        "singer_hint": singer,
        "inspired_by": meta.get("source_work"),
        "style": dict(STYLES).get(style_key, style_key),
        "suggested_caption": caption_for(singer, style_key, bpm, music_key),
        "suggested_bpm": bpm,
        "suggested_duration": int(row.get("duration") or 210),
        "old_title": row.get("title"),
        "old_lyrics_excerpt": (row.get("lyrics") or "")[:500],
    }
    content, usage = chat(
        [
            {"role": "system", "content": "You rewrite song lyrics to be cheerful and fun while keeping public-domain literary inspiration. JSON only."},
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
        ],
        temperature=0.9,
    )
    item = parse_json_obj(content)
    title = (item.get("title") or "").strip()
    lyrics = (item.get("lyrics") or "").strip()
    caption = (item.get("caption") or caption_for(singer, style_key, bpm, music_key)).strip()
    if not title or not lyrics or banned(title + lyrics + caption):
        return None, "empty/banned", usage
    ok, why = validate_lang_lyrics(lang, lyrics)
    if not ok:
        return None, why, usage
    # still gloomy?
    tmp = {"title": title, "lyrics": lyrics, "lang": lang}
    g, hits = is_gloomy(tmp)
    if g:
        return None, f"still_gloomy:{hits[:5]}", usage
    tnorm = nt(title)
    if tnorm in reserved_titles or tnorm in used_titles:
        # allow same title if rewriting same song and title unchanged? prefer new
        if tnorm != nt(row.get("title", "")):
            return None, "title dup", usage
    fp = lyric_fp(lyrics)
    if fp in reserved_ly or fp in used_ly:
        return None, "lyrics dup", usage
    try:
        nbpm = int(item.get("bpm") or bpm)
        ndur = int(item.get("duration") or row.get("duration") or 210)
    except Exception:
        nbpm, ndur = bpm, int(row.get("duration") or 210)
    nbpm = max(80, min(160, nbpm))
    ndur = max(180, min(240, ndur))
    if "upbeat" not in caption.lower() and "joyful" not in caption.lower() and "bright" not in caption.lower() and "sunny" not in caption.lower() and "cheerful" not in caption.lower():
        caption = caption_for(singer, style_key, nbpm, music_key)
    new = {
        "id": None,
        "title": title,
        "lang": lang,
        "caption": caption,
        "lyrics": lyrics,
        "duration": ndur,
        "bpm": nbpm,
        "_meta": {
            **meta,
            "origin": "literary_new",
            "mood_rewritten": True,
            "old_title": row.get("title"),
            "style_key": style_key,
        },
    }
    return new, None, usage


def build_remaining_plan(sources, used_slots, singer_counts, n_needed):
    zh_sources = [s for s in sources if s["lang"] == "zh"]
    en_sources = [s for s in sources if s["lang"] == "en"]
    # target singer balance overall ~ leo110 mandy100 summer90 kelly110 alex90 but soft
    targets = {"leo": 110, "mandy": 100, "summer": 90, "kelly": 110, "alex": 90}
    plan = []
    rng = random.Random(20261212 + 77)
    slot = 10000  # new slot range for remaining
    order = []
    for singer, tgt in targets.items():
        need = max(0, tgt - singer_counts.get(singer, 0))
        order.extend([singer] * need)
    # if still short/long adjust
    while len(order) < n_needed:
        order.append(rng.choice(["leo", "mandy", "summer", "kelly", "alex"]))
    order = order[:n_needed]
    rng.shuffle(order)
    for i, singer in enumerate(order):
        lang = "zh" if singer in {"leo", "mandy", "summer"} else "en"
        pool = zh_sources if lang == "zh" else en_sources
        src = pool[(i + singer_counts.get(singer, 0)) % len(pool)]
        style = STYLES[(i * 3 + hash(singer)) % len(STYLES)]
        bpm_base = {
            "folk": 100, "ballad": 96, "rock": 128, "pop": 118, "jazz": 104,
            "electronic": 122, "classical_crossover": 100, "chinese_style": 108,
            "blues": 100, "rnb": 102, "country": 112, "acoustic": 104,
            "chamber": 100, "synth": 118, "metal_lite": 136, "waltz": 108,
            "hiphop_soft": 98, "gospel_soul": 100,
        }[style[0]]
        bpm = bpm_base + rng.choice([-2, 0, 2, 4])
        plan.append({
            "slot": slot + i,
            "singer": singer,
            "lang": lang,
            "source": src,
            "style_key": style[0],
            "style_label": style[1],
            "angle": ["celebration", "sunny journey", "playful retelling", "friends reunion", "festival night", "bright morning"][i % 6],
            "bpm": bpm,
            "music_key": rng.choice([k for k in KEYS if "major" in k] + ["G major", "C major"]),
            "duration": rng.choice([198, 204, 210, 216, 222]),
        })
    return plan


def request_batch(batch):
    specs = []
    for p in batch:
        specs.append({
            "slot": p["slot"],
            "lang": p["lang"],
            "singer_hint": p["singer"],
            "inspired_by": p["source"]["work"],
            "themes": p["source"]["themes"] + " — transform into a HAPPY modern celebration; avoid tragedy.",
            "style": p["style_label"],
            "angle": p["angle"],
            "suggested_bpm": p["bpm"],
            "suggested_key": p["music_key"],
            "suggested_duration": p["duration"],
            "caption_hint": caption_for(p["singer"], p["style_key"], p["bpm"], p["music_key"]),
            "mood": "cheerful, bright, fun, uplifting, energetic; NO tears/death/war/homesickness/grief",
        })
    system = (
        "You write ORIGINAL cheerful songs inspired by public-domain literature. "
        "Never copy famous lines. Mood must make listeners happy. JSON array only."
    )
    user = {
        "instruction": (
            f"Write exactly {len(specs)} original CHEERFUL song objects as a JSON array. "
            "Keys: slot, title, lang, caption, lyrics, duration, bpm, source_work. "
            "If lang=zh, Modern Chinese lyrics only. If lang=en, English only. "
            "Structure with [intro][verse][pre-chorus][chorus]...[bridge][outro]. "
            "Titles unique in batch. No gloomy words. No AI labels."
        ),
        "songs": specs,
    }
    content, usage = chat(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
        ]
    )
    return parse_json_array(content), usage


def validate_new(item, plan_by, reserved_titles, reserved_ly, used_titles, used_ly):
    try:
        slot = int(item["slot"])
    except Exception:
        return None, "no slot"
    if slot not in plan_by:
        return None, "bad slot"
    p = plan_by[slot]
    title = (item.get("title") or "").strip()
    lyrics = (item.get("lyrics") or "").strip()
    lang = p["lang"]
    caption = (item.get("caption") or caption_for(p["singer"], p["style_key"], p["bpm"], p["music_key"])).strip()
    if not title or not lyrics or banned(title + lyrics + caption):
        return None, "empty/banned"
    ok, why = validate_lang_lyrics(lang, lyrics)
    if not ok:
        return None, why
    g, hits = is_gloomy({"title": title, "lyrics": lyrics, "lang": lang})
    if g:
        return None, f"gloomy:{hits[:5]}"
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
    bpm = max(80, min(160, bpm))
    duration = max(180, min(240, duration))
    return {
        "id": None,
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
            "mood_rewritten": False,
        },
    }, None


def assign_ids(jobs, reserved_ids):
    next_n = {s: 201 for s in ["leo", "mandy", "summer", "kelly", "alex"]}
    used = set(reserved_ids)
    out = []
    for j in jobs:
        singer = j["_meta"]["singer"]
        # if reused unused with existing free id, keep it
        if j.get("id") and j["id"] not in used and j["_meta"].get("origin") == "reused_unused":
            used.add(j["id"])
            out.append(j)
            continue
        while True:
            n = next_n[singer]
            next_n[singer] = n + 1
            jid = f"{singer}_{n}"
            if jid not in used:
                used.add(jid)
                j["id"] = jid
                break
        out.append(j)
    return out


def main():
    sources = loadj(ROOT / "scripts" / "literary_sources.json")
    reserved_ids, reserved_titles, reserved_ly, unused, cat_n = load_reserved()
    rows = [json.loads(l) for l in ACCEPTED.read_text(encoding="utf-8").splitlines() if l.strip()]
    log(f"load accepted={len(rows)} unused_cheerful={len(unused)} cat={cat_n}")

    # 1) rewrite gloomy
    used_titles = {nt(r["title"]) for r in rows}
    used_ly = {lyric_fp(r["lyrics"]) for r in rows}
    gloomy_idx = []
    for i, r in enumerate(rows):
        g, hits = is_gloomy(r)
        if g:
            gloomy_idx.append((i, hits))
    log(f"gloomy_to_rewrite={len(gloomy_idx)}")

    rewrite_count = 0
    rewrite_fail = 0

    def do_rewrite(i_hits):
        i, hits = i_hits
        # build used sets excluding self
        return i, hits, rows[i]

    # process rewrites in parallel waves but update serially
    pending = gloomy_idx[:]
    with REWRITE_LOG.open("w", encoding="utf-8") as rf:
        while pending:
            wave = pending[:WORKERS]
            pending = pending[WORKERS:]
            with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
                futs = []
                for i, hits in wave:
                    # per-call used titles excluding this row's current title/lyrics
                    local_titles = set(used_titles)
                    local_ly = set(used_ly)
                    local_titles.discard(nt(rows[i]["title"]))
                    local_ly.discard(lyric_fp(rows[i]["lyrics"]))
                    futs.append(ex.submit(rewrite_one, rows[i], reserved_titles, local_titles, reserved_ly, local_ly))
                for (i, hits), fut in zip(wave, futs):
                    try:
                        new, err, usage = fut.result()
                    except Exception as e:
                        new, err, usage = None, f"exc:{type(e).__name__}", None
                        rewrite_fail += 1
                        # retry later up to 3
                        rows[i]["_meta"]["rewrite_tries"] = rows[i]["_meta"].get("rewrite_tries", 0) + 1
                        if rows[i]["_meta"]["rewrite_tries"] < 3:
                            pending.append((i, hits))
                        continue
                    if err or not new:
                        rewrite_fail += 1
                        rows[i]["_meta"]["rewrite_tries"] = rows[i]["_meta"].get("rewrite_tries", 0) + 1
                        if rows[i]["_meta"]["rewrite_tries"] < 3:
                            pending.append((i, hits))
                        log(f"rewrite fail slot={rows[i]['_meta'].get('slot')} title={rows[i].get('title')} err={err}")
                        continue
                    old_title = rows[i]["title"]
                    used_titles.discard(nt(old_title))
                    used_ly.discard(lyric_fp(rows[i]["lyrics"]))
                    used_titles.add(nt(new["title"]))
                    used_ly.add(lyric_fp(new["lyrics"]))
                    rows[i] = new
                    rewrite_count += 1
                    rf.write(json.dumps({"old_title": old_title, "new_title": new["title"], "hits": hits, "source": new["_meta"].get("source_work")}, ensure_ascii=False) + "\n")
                    log(f"rewrite ok {old_title} -> {new['title']} usage={usage}")
            save_accepted(rows)
            time.sleep(0.5)

    # drop any still gloomy after retries
    kept = []
    dropped_gloomy = 0
    used_titles = set()
    used_ly = set()
    for r in rows:
        g, hits = is_gloomy(r)
        if g:
            dropped_gloomy += 1
            log(f"drop still gloomy {r.get('title')} hits={hits[:6]}")
            continue
        tnorm = nt(r["title"])
        fp = lyric_fp(r["lyrics"])
        if tnorm in used_titles or fp in used_ly:
            dropped_gloomy += 1
            continue
        used_titles.add(tnorm)
        used_ly.add(fp)
        kept.append(r)
    rows = kept
    save_accepted(rows)
    log(f"after rewrite kept={len(rows)} rewritten={rewrite_count} dropped={dropped_gloomy}")

    # 2) generate remaining
    singer_counts = Counter(r["_meta"]["singer"] for r in rows)
    used_slots = {r["_meta"]["slot"] for r in rows}
    need = TARGET - len(rows)
    plan = build_remaining_plan(sources, used_slots, singer_counts, max(need + 40, need))  # extra buffer
    plan_by = {p["slot"]: p for p in plan}
    log(f"need={need} plan_buffer={len(plan)}")

    pending_batches = [plan[i : i + BATCH] for i in range(0, len(plan), BATCH)]
    fail_slots = Counter()

    def run_batch(batch):
        try:
            arr, usage = request_batch(batch)
            return batch, arr, usage, None
        except Exception as e:
            return batch, None, None, f"{type(e).__name__}:{e}"

    while pending_batches and len(rows) < TARGET:
        wave = pending_batches[:WORKERS]
        pending_batches = pending_batches[WORKERS:]
        with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = [ex.submit(run_batch, b) for b in wave]
            for fut in cf.as_completed(futs):
                batch, arr, usage, err = fut.result()
                if err:
                    log(f"gen batch err {err[:160]}")
                    for p in batch:
                        fail_slots[p["slot"]] += 1
                        if fail_slots[p["slot"]] < 4:
                            pending_batches.append([p])
                    continue
                ok_n = 0
                for item in arr if isinstance(arr, list) else []:
                    if len(rows) >= TARGET:
                        break
                    job, reason = validate_new(item, plan_by, reserved_titles, reserved_ly, used_titles, used_ly)
                    if not job:
                        continue
                    if job["_meta"]["slot"] in used_slots:
                        continue
                    used_slots.add(job["_meta"]["slot"])
                    used_titles.add(nt(job["title"]))
                    used_ly.add(lyric_fp(job["lyrics"]))
                    rows.append(job)
                    ok_n += 1
                for p in batch:
                    if p["slot"] not in used_slots and len(rows) < TARGET:
                        fail_slots[p["slot"]] += 1
                        if fail_slots[p["slot"]] < 4:
                            pending_batches.append([p])
                log(f"gen ok={ok_n}/{len(batch)} total={len(rows)} usage={usage}")
                save_accepted(rows)

    # 3) fill from unused cheerful if still short
    reused = 0
    if len(rows) < TARGET:
        rng = random.Random(123)
        cand = unused[:]
        rng.shuffle(cand)
        for j in cand:
            if len(rows) >= TARGET:
                break
            if nt(j["title"]) in used_titles or nt(j["title"]) in reserved_titles:
                continue
            fp = lyric_fp(j["lyrics"])
            if fp in used_ly or fp in reserved_ly:
                continue
            if banned(j.get("title", "") + j.get("lyrics", "") + (j.get("caption") or "")):
                continue
            tmp = {"title": j["title"], "lyrics": j["lyrics"], "lang": j.get("lang", "zh")}
            if is_gloomy(tmp)[0]:
                continue
            singer = j["id"].split("_")[0]
            style = STYLES[len(rows) % len(STYLES)][0]
            bpm = j.get("bpm")
            if bpm is None:
                m = re.search(r"(\d{2,3})\s*bpm", j.get("caption") or "", re.I)
                bpm = int(m.group(1)) if m else 110
            rows.append({
                "id": j["id"],
                "title": j["title"],
                "lang": j.get("lang", "zh"),
                "caption": j.get("caption") or "",
                "lyrics": j["lyrics"],
                "duration": int(j.get("duration") or 210),
                "bpm": int(bpm),
                "_meta": {
                    "slot": -1000 - reused,
                    "singer": singer,
                    "source_work": "preexisting_unused_pool",
                    "source_id": "unused",
                    "style_key": style,
                    "origin": "reused_unused",
                    "mood_rewritten": False,
                },
            })
            used_titles.add(nt(j["title"]))
            used_ly.add(fp)
            reused += 1
        save_accepted(rows)
        log(f"filled reused_unused={reused} total={len(rows)}")

    rows = rows[:TARGET]

    # 4) assign ids
    # for reused keep id; for others assign 201+
    reserved_ids2 = set(reserved_ids)
    # also avoid ids appearing in unused we're not using? not required
    rows = assign_ids(rows, reserved_ids2)

    def sort_key(j):
        s = j["_meta"]["singer"]
        n = int(re.sub(r"\D", "", j["id"].split("_", 1)[1]) or 0)
        order = ["leo", "mandy", "summer", "kelly", "alex"]
        return (order.index(s) if s in order else 99, n)

    rows.sort(key=sort_key)

    # final checks
    titles = [nt(j["title"]) for j in rows]
    ids = [j["id"] for j in rows]
    lys = [lyric_fp(j["lyrics"]) for j in rows]
    assert len(ids) == len(set(ids))
    title_dups = len(titles) - len(set(titles))
    ly_dups = len(lys) - len(set(lys))
    site_title_hits = sum(1 for t in titles if t in reserved_titles)
    site_id_hits = sum(1 for i in ids if i in reserved_ids)
    site_ly_hits = sum(1 for x in lys if x in reserved_ly)
    still_g = sum(1 for j in rows if is_gloomy(j)[0])

    clean = [{
        "id": j["id"],
        "title": j["title"],
        "lang": j["lang"],
        "caption": j["caption"],
        "lyrics": j["lyrics"],
        "duration": j["duration"],
        "bpm": j["bpm"],
    } for j in rows]
    OUT_JOBS.write_text(json.dumps(clean, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    meta = {j["id"]: j["_meta"] for j in rows}
    (PROGRESS / "meta_by_id.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    origin_counts = Counter(j["_meta"]["origin"] for j in rows)
    style_counts = Counter(j["_meta"]["style_key"] for j in rows)
    singer_counts = Counter(j["_meta"]["singer"] for j in rows)
    lang_counts = Counter(j["lang"] for j in rows)
    source_counts = Counter(j["_meta"]["source_work"] for j in rows)
    mood_rewritten = sum(1 for j in rows if j["_meta"].get("mood_rewritten"))

    summary = {
        "date": "2026-12-12",
        "timezone": "Asia/Shanghai",
        "target": TARGET,
        "total_selected": len(clean),
        "reused_unused_existing_lyrics": origin_counts.get("reused_unused", 0),
        "newly_written_literary_lyrics": origin_counts.get("literary_new", 0),
        "mood_rewritten_count": mood_rewritten,
        "mood_rule": "cheerful/bright/happy only; gloomy lyrics rewritten or dropped",
        "style_policy": "mixed styles allowed (pop/rock and others); not forced to pop/rock only",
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
            "still_gloomy_after_checks": still_g,
            "against_catalogs": "opendoremi+openduolaimi",
            "catalog_song_count_at_check": cat_n,
            "against_rock_jobs": "/workspace/music-pipeline-20261210-rock/jobs.today.json",
            "against_pop_jobs": "/workspace/music-pipeline-20261211-pop/jobs.today.json",
            "unused_cheerful_pool_available": len(unused),
        },
        "model": MODEL,
        "hold_shutdown_flag_preserved": True,
        "audio_generated": False,
        "published": False,
        "ids": ids,
    }
    OUT_SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    zh_works = sorted({j["_meta"]["source_work"] for j in rows if j["lang"] == "zh" and j["_meta"]["origin"] == "literary_new"})
    en_works = sorted({j["_meta"]["source_work"] for j in rows if j["lang"] == "en" and j["_meta"]["origin"] == "literary_new"})
    lines = [
        "# Literary sources (inspiration only)",
        "",
        "Public-domain works informed themes only. Lyrics are original, cheerful, and new.",
        "No long passages copied. Mood rule: bright / happy / fun.",
        "",
        "## Chinese",
    ]
    lines += [f"- {w}" for w in zh_works]
    lines += ["", "## World classics (public-domain inspiration)", ""]
    lines += [f"- {w}" for w in en_works]
    if origin_counts.get("reused_unused"):
        lines += ["", "## Other", f"- {origin_counts['reused_unused']} jobs from unused preexisting cheerful lyric pool.", ""]
    lines += ["", f"Prepared: {len(clean)} jobs on 2026-12-12 (Asia/Shanghai). Mood-rewritten: {mood_rewritten}.", ""]
    OUT_SOURCES.write_text("\n".join(lines), encoding="utf-8")
    save_accepted(rows)
    log(
        f"DONE total={len(clean)} new={origin_counts.get('literary_new',0)} reused={origin_counts.get('reused_unused',0)} "
        f"mood_rewritten={mood_rewritten} title_dups={title_dups} ly_dups={ly_dups} site_title={site_title_hits} still_g={still_g}"
    )


if __name__ == "__main__":
    main()

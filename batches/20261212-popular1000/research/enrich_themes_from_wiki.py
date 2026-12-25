#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations
import json, re, hashlib
from pathlib import Path
from collections import Counter

ROOT = Path('/workspace/music-pipeline-20261212-popular1000')
RES = ROOT / 'research'
src = json.loads((RES / 'popular_songs_summary.v2-themes.json').read_text())
songs = src['songs']
wm = json.loads((RES / 'wiki_matched.json').read_text())
wiki_full = RES / 'wiki_full'

# index wiki_full by normalized title token
def norm(s):
    s = (s or '').lower()
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", '', s)
    return s

full_map = {}
for p in wiki_full.glob('*.txt'):
    name = p.stem
    # strip en_ / zh_ prefix
    titleish = re.sub(r'^(en|zh)_', '', name)
    titleish = re.sub(r'\(song\)$', '', titleish, flags=re.I).strip()
    full_map[norm(titleish)] = p
    full_map[norm(name)] = p

print('wiki_full_files', len(list(wiki_full.glob('*.txt'))), 'index', len(full_map))

# theme extraction heuristics from wikipedia text
THEME_PATS = [
    re.compile(r'(?:the song |it |lyrics |lyrically )?(?:is |are |was |were )?(?:about|describes?|explores?|depicts?|chronicles?|narrates?|centers? on|focuses? on|deals with|tells (?:of|the story of)) ([^.\n]{20,180})', re.I),
    re.compile(r'(?:主题|歌词语境|歌词讲述|歌词描写|表达了|讲述了|描写了|诉说)([。；\n]{0}|[^。；\n]{8,120})'),
    re.compile(r'(?:In an interview|According to)[^.\n]{0,80}(?:said|explained|stated)[^.\n]{0,40}(?:about|that) ([^.\n]{20,160})', re.I),
]

def extract_theme(text: str, lang: str) -> str | None:
    if not text: return None
    # prefer Composition / Lyrics / Critical sections if present
    chunks = []
    for marker in ['Composition', 'Lyrics', 'Critical reception', 'Background', 'Theme', '词曲', '创作', '歌曲主题', '歌词']:
        i = text.find(marker)
        if i >= 0: chunks.append(text[i:i+2500])
    body = '\n'.join(chunks) if chunks else text[:4000]
    for pat in THEME_PATS:
        m = pat.search(body)
        if m:
            s = m.group(0 if m.lastindex is None else 1).strip()
            s = re.sub(r'\s+', ' ', s)
            s = s.strip(' :,-')
            if len(s) < 12: continue
            # paraphrase lightly: keep as short factual summary, not verbatim dump
            if lang == 'zh':
                if not re.search(r'[\u4e00-\u9fff]', s):
                    # english extract for zh song — keep english brief or skip
                    if len(s) > 160: s = s[:157] + '...'
                    return s
                return s[:120]
            else:
                if len(s) > 180: s = s[:177] + '...'
                # Capitalize
                return s[0].upper() + s[1:] if s else None
    # fallback: first sentence containing about/love/party/dance etc if short intro
    intro = text[:1200]
    for sent in re.split(r'(?<=[.。])\s+', intro):
        if re.search(r'\b(about|love|party|dance|celebrate|summer|heart|story)\b|爱情|跳舞|庆祝|夏天|故事|告白', sent, re.I):
            sent = re.sub(r'\s+', ' ', sent).strip()
            if 20 <= len(sent) <= 200:
                return sent
    return None

updated = 0
still_unv = 0
for song in songs:
    cur = song.get('lyric_theme_mood_summary') or ''
    if '未核实' not in cur and 'unverified' not in cur.lower():
        continue
    title = song['title']
    lang = song.get('language') or 'en'
    text = None
    # try wiki_matched by index
    idx = str(song.get('index'))
    if idx in wm:
        text = wm[idx].get('extract') or ''
    # try wiki_full
    p = full_map.get(norm(title))
    if p is None:
        # try fuzzy: startswith
        nt = norm(title)
        for k,v in full_map.items():
            if nt and (nt in k or k in nt) and abs(len(k)-len(nt)) < 12:
                p = v; break
    if p is not None:
        full = p.read_text(encoding='utf-8', errors='replace')
        text = (text or '') + '\n' + full
    theme = extract_theme(text or '', lang)
    if theme:
        # avoid copying gloom labels into our research as if cheerful; keep factual
        song['lyric_theme_mood_summary'] = theme
        song['theme_source'] = 'wiki_extract'
        updated += 1
    else:
        still_unv += 1
        if lang == 'zh':
            song['lyric_theme_mood_summary'] = '主题未核实'
        else:
            song['lyric_theme_mood_summary'] = 'theme unverified'

themes = [s['lyric_theme_mood_summary'] for s in songs]
unv = sum(1 for t in themes if '未核实' in t or 'unverified' in t.lower())
meta = {
    'method': src.get('theme_rewrite', {}).get('method', '') + '; enriched from wiki_full extracts where pattern matched',
    'verified_count': len(songs) - unv,
    'unverified_count': unv,
    'distinct_summaries': len(set(themes)),
    'updated_this_pass': updated,
    'row6_fix': src.get('theme_rewrite', {}).get('row6_fix', ''),
}
src['theme_rewrite'] = meta
out = RES / 'popular_songs_summary.v2-themes.json'
out.write_text(json.dumps(src, ensure_ascii=False, indent=2))
# CSV
import csv
csv_path = RES / 'popular_songs_summary.v2-themes.csv'
fields = ['index','title','artist','language','style_genre','lyric_theme_mood_summary','source_platforms','best_rank_among_sources']
with csv_path.open('w', encoding='utf-8', newline='') as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    for s in songs:
        w.writerow({k: (';'.join(s[k]) if k=='source_platforms' else s.get(k,'')) for k in fields})
print(json.dumps(meta, ensure_ascii=False, indent=2))
print('top_dupes', Counter(themes).most_common(5))

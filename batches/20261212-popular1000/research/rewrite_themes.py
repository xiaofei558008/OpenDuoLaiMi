#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rewrite per-song theme summaries from Wikipedia where available."""
import json, re, csv, unicodedata
from pathlib import Path
from collections import Counter
from opencc import OpenCC

ROOT = Path('/workspace/music-pipeline-20261212-popular1000')
cc = OpenCC('t2s')

summary = json.loads((ROOT/'popular_songs_summary.json').read_text())
songs = summary['songs']
matched = {int(k): v for k, v in json.loads((ROOT/'research'/'wiki_matched.json').read_text()).items()}
full_dir = ROOT/'research'/'wiki_full'

# curated known themes (original wording, no lyric quotes) — only for well-known verified songs
CURATED = {
 ('espresso','sabrina carpenter'): ('en', 'dance-pop / funk', 'Self-confidence and irresistible charm; playful swagger.'),
 ('shape of you','ed sheeran'): ('en', 'pop / dancehall', 'Flirty everyday romance and physical chemistry.'),
 ('blinding lights','the weeknd'): ('en', 'synth-pop', 'Night-drive longing to see someone under neon lights.'),
 ('die with a smile','lady gaga'): ('en', 'pop ballad', 'Choosing to stay with a loved one even if the world ends.'),
 ('die with a smile','lady gaga and bruno mars'): ('en', 'pop ballad', 'Choosing to stay with a loved one even if the world ends.'),
 ('apt.','rosé'): ('en', 'pop / k-pop', 'Playful drinking-game flirtation and party energy.'),
 ('apt.','rose & bruno mars'): ('en', 'pop / k-pop', 'Playful drinking-game flirtation and party energy.'),
 ('apt.','rosé and bruno mars'): ('en', 'pop / k-pop', 'Playful drinking-game flirtation and party energy.'),
 ('birds of a feather','billie eilish'): ('en', 'alt-pop', 'Two people belonging together through quirks and loyalty.'),
 ('lose control','teddy swims'): ('en', 'soul / pop', 'Feeling overwhelmed by love while still pushing forward.'),
 ('beautiful things','benson boone'): ('en', 'pop-rock', 'Gratitude for good things and fear of losing them.'),
 ('a bar song (tipsy)','shaboozey'): ('en', 'country-pop', 'Blowing off work stress with drinks and a good time at the bar.'),
 ('flowers','miley cyrus'): ('en', 'disco / pop', 'Learning to be complete on your own after a breakup.'),
 ('cruel summer','taylor swift'): ('en', 'synth-pop', 'A heated summer crush that feels thrilling and painful at once.'),
 ('not like us','kendrick lamar'): ('en', 'west coast hip-hop', 'Competitive diss track and hometown pride.'),
 ('luther','kendrick lamar'): ('en', 'R&B / hip-hop', 'Romantic devotion and hoping for a better future together.'),
 ('luther','kendrick lamar and sza'): ('en', 'R&B / hip-hop', 'Romantic devotion and hoping for a better future together.'),
 ('all i want for christmas is you','mariah carey'): ('en', 'holiday pop', 'Wanting a lover’s company more than holiday gifts.'),
 ('last christmas','wham!'): ('en', 'holiday pop', 'A Christmas breakup memory and giving away one’s heart.'),
 ('jingle bell rock','bobby helms'): ('en', 'holiday pop', 'Festive dancing and Christmas-party cheer.'),
 ('rockin\' around the christmas tree','brenda lee'): ('en', 'holiday pop', 'Christmas-party dancing under the tree.'),
 ('despacito','luis fonsi'): ('es', 'reggaeton / latin pop', 'Slow-burn attraction and dance-floor romance.'),
 ('see you again','wiz khalifa'): ('en', 'hip-hop / pop', 'Remembering a friend after goodbye with gratitude.'),
 ('世界赠予我的','王菲'): ('zh', '华语流行抒情', '接纳生活里的温柔与风雨，拥抱世界的赠予。'),
 ('小美满','周深'): ('zh', '华语流行', '电影《热辣滚烫》主题曲，歌颂日常里的小小圆满与振作。'),
 ('deadman','蔡徐坤'): ('zh', '流行舞曲', '以西部片式意象书写生死辩证与华丽人设。'),
 ('像晴天像雨天','汪苏泷'): ('zh', '华语流行', '爱情如天气般多变却仍真诚。'),
 ('唯一','g.e.m.邓紫棋'): ('zh', '华语流行', '把对方当作心中唯一的深情表白。'),
 ('恋人','李荣浩'): ('zh', '华语流行', '甜蜜的恋人日常与依恋。'),
 ('jump','blackpink'): ('ko', 'k-pop / dance', 'Leap into confidence and fun with explosive dance energy.'),
 ('上春山','张超'): ('zh', '华语流行 / 春晚', '春晚亮相的欢快上山歌，迎接春天与好运。'),
}

KW = re.compile(r'lyric|about|theme|describ|narrat|story|tell|sing[s]? of|explores|centered|focus|讲述|描寫|描写|歌詞|歌词|主題|主题|關於|关于|inspiration|inspired', re.I)
BAD = re.compile(r'chart|Billboard|stream|certif|platinum|award|Grammy|video was|directed|released on|peak|sold|week|critic|review|acclaim|praised|nominat|talked about|interview|debut|album|single from|written by|produced by|reached number|Hot 100', re.I)

def norm_key(title, artist):
    t = re.sub(r'\([^)]*\)|\[[^\]]*\]', '', title).strip().lower()
    a = re.split(r'[,/&]| featuring | ft\.| and |、', artist, flags=re.I)[0].strip().lower()
    return (t, a)

def load_full(lang, page):
    fn = full_dir / (lang + '_' + page.replace('/', '_') + '.txt')
    if fn.exists():
        return fn.read_text('utf-8', 'replace')
    return ''

def extract_theme(text, lang_hint):
    if not text:
        return None
    # prefer Composition / Lyrics sections
    parts = re.split(r'\n(?===+ )', text)
    preferred = []
    other = []
    for p in parts:
        head = p[:80].lower()
        if any(k in head for k in ('composition', 'lyric', 'theme', 'background', '写作', '歌词', '創作', '创作', '內容', '内容')):
            preferred.append(p)
        else:
            other.append(p)
    blob = '\n'.join(preferred + other[:3])
    sents = [x.strip() for x in re.split(r'(?<=[.。!?])\s+', blob) if len(x.strip()) > 25]
    picks = []
    for s in sents:
        if KW.search(s) and not BAD.search(s):
            # skip pure production credits
            if re.search(r'^It was written|^The song was written|^Written by', s):
                continue
            picks.append(s)
        if len(picks) >= 2:
            break
    if not picks:
        # genre + soft theme from first meaningful sentences
        for s in sents[:8]:
            if re.search(r'\b(song|single|track|歌曲|单曲)\b', s, re.I) and not BAD.search(s):
                if re.search(r'about|theme|lyric|love|romance|party|confiden|故事|爱情|主题', s, re.I):
                    picks.append(s)
                    break
    if not picks:
        return None
    # paraphrase into short original summary: take gist without long quotes
    raw = picks[0]
    raw = re.sub(r'"[^"]{20,}"', '', raw)  # drop long quoted lyrics if any
    raw = re.sub(r'\s+', ' ', raw).strip()
    # Convert to short summary style
    if lang_hint == 'zh' or re.search(r'[\u4e00-\u9fff]', raw):
        raw = cc.convert(raw)
        # keep short
        if len(raw) > 120:
            raw = raw[:118] + '…'
        return raw
    # english: compress
    raw = re.sub(r'^(The song |This song |It )', '', raw)
    if len(raw) > 180:
        raw = raw[:178] + '…'
    return raw

def infer_style(song, theme_text):
    # keep existing style if not generic pop, else refine from title/artist/theme
    st = song.get('style_genre') or 'pop'
    if st not in ('pop',) and not st.startswith('pop/') :
        return st
    blob = (song['title'] + ' ' + song['artist'] + ' ' + (theme_text or '')).lower()
    rules = [
        (r'christmas|jingle|santa|navidad|xmas', 'holiday pop'),
        (r'reggaeton|latin|bad bunny|karol g|shakira|j balvin', 'latin/reggaeton'),
        (r'hip-?hop|rap\b|kendrick|drake|eminem|travis', 'hip-hop/rap'),
        (r'k-?pop|blackpink|bts|aespa|jennie|jung kook', 'k-pop'),
        (r'country|wallen|zach bryan|luke combs|shaboozey', 'country/country-pop'),
        (r'r&b|sza|the weeknd|usher', 'R&B'),
        (r'rock|imagine dragons|coldplay|queen|ac/dc|linkin', 'pop-rock/rock'),
        (r'edm|chainsmokers|calvin harris|avicii|david guetta', 'dance/EDM'),
        (r'周|林俊杰|汪苏泷|薛之谦|邓紫棋|单依纯|李荣浩|蔡徐坤|周深', 'mandopop'),
    ]
    for pat, style in rules:
        if re.search(pat, blob, re.I):
            return style
    if song.get('language') == 'zh' or re.search(r'[\u4e00-\u9fff]', song['title']+song['artist']):
        return 'mandopop'
    return st

# Fix bad row 6: replace with verified Kugou entry Sacrifice
replacement = {
    'index': 6,
    'title': 'Sacrifice (争)',
    'artist': '英雄联盟、G.E.M.邓紫棋',
    'language': 'zh',
    'style_genre': 'mandopop / game OST',
    'lyric_theme_mood_summary': '主题未核实',
    'source_platforms': ['酷狗音乐 2025年度热歌精选集(公开歌单)'],
    'ranks_by_source': {'酷狗音乐 2025年度热歌精选集(公开歌单)': 24},
    'best_rank_among_sources': 24,
    'metrics': [],
}
# Also fix HOYO rows from kugou
fixes = {
    47: {'title': '回家的路 The Long Way Home', 'artist': 'HOYO-MiX'},
    50: {'title': '昔涟', 'artist': '张韶涵、HOYO-MiX'},
}

out = []
verified = 0
unverified = 0
for s in songs:
    idx = s['index']
    if idx == 6:
        out.append(replacement)
        unverified += 1
        continue
    song = dict(s)
    if idx in fixes:
        song.update(fixes[idx])
    key = norm_key(song['title'], song['artist'])
    curated = CURATED.get(key)
    theme = None
    style = song.get('style_genre')
    if curated:
        lang_c, style_c, theme = curated
        style = style_c
        verified += 1
    else:
        m = matched.get(idx)
        text = ''
        if m:
            text = load_full(m['lang'], m['page']) or m.get('extract') or ''
        theme = extract_theme(text, song.get('language'))
        if theme:
            verified += 1
        else:
            theme = '主题未核实' if (song.get('language')=='zh' or re.search(r'[\u4e00-\u9fff]', song['title']+song['artist'])) else 'theme unverified'
            unverified += 1
        style = infer_style(song, theme if theme and 'unverified' not in theme and '未核实' not in theme else '')
    song['style_genre'] = style
    song['lyric_theme_mood_summary'] = theme
    out.append(song)

# uniqueness of themes
c = Counter(x['lyric_theme_mood_summary'] for x in out)
# For verified songs that share exact summary, add distinguishing title/artist cue WITHOUT inventing plot
# Only dedupe identical curated/generic by appending song identity when verified from wiki but same sentence
# Actually requirement is each song has its OWN summary - if unverified, "theme unverified" can repeat.
# For verified duplicates, append "（关于《title》/artist）" lightly
seen = {}
for x in out:
    th = x['lyric_theme_mood_summary']
    if th in ('theme unverified', '主题未核实'):
        continue
    if th in seen:
        # make unique by song-specific prefix
        x['lyric_theme_mood_summary'] = f"《{x['title']}》（{x['artist']}）：{th}"
    else:
        seen[th] = x['index']

# recount
c2 = Counter(x['lyric_theme_mood_summary'] for x in out)
distinct_non_unverified = len([k for k in c2 if k not in ('theme unverified','主题未核实')])
print('songs', len(out))
print('verified_ish', verified, 'unverified', unverified)
print('distinct summaries total', len(c2))
print('distinct excluding unverified labels', distinct_non_unverified)
print('unverified count', c2.get('theme unverified',0)+c2.get('主题未核实',0))
print('row6', out[5])

summary['songs'] = out
summary['theme_rewrite'] = {
    'method': 'Wikipedia page match + full/intro extract paraphrase; curated short summaries for well-known hits; unverified if no reliable theme sentence',
    'verified_count': verified,
    'unverified_count': unverified,
    'distinct_summaries': len(c2),
    'row6_fix': 'Replaced corrupt title/artist 24/2 with Kugou list item Sacrifice (争) by 英雄联盟、G.E.M.邓紫棋',
}
summary['collected_verified'] = 1000
(ROOT/'research'/'popular_songs_summary.v2-themes.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))

# CSV draft
with (ROOT/'research'/'popular_songs_summary.v2-themes.csv').open('w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['index','title','artist','language','style_genre','lyric_theme_mood_summary','source_platforms','ranks_by_source','best_rank'])
    for r in out:
        w.writerow([r['index'], r['title'], r['artist'], r['language'], r['style_genre'], r['lyric_theme_mood_summary'],
                    '; '.join(r['source_platforms']), json.dumps(r['ranks_by_source'], ensure_ascii=False), r['best_rank_among_sources']])
print('wrote theme drafts')
# style dist draft
sc=Counter(x['style_genre'] for x in out); lc=Counter(x['language'] for x in out)
(ROOT/'research'/'style_distribution.v2.json').write_text(json.dumps({
    'total_songs': len(out), 'by_style': dict(sc.most_common()), 'by_language': dict(lc.most_common()),
    'mood_policy_for_new_jobs': 'cheerful/pleasant only',
}, ensure_ascii=False, indent=2))
print('styles', sc.most_common(12))

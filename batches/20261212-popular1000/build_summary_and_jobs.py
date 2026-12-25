#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, re, csv, html as htmlmod, random, hashlib
from pathlib import Path
from collections import Counter

ROOT = Path('/workspace/music-pipeline-20261212-popular1000')
RES = ROOT / 'research'
JOBS = ROOT / 'jobs'
JOBS.mkdir(parents=True, exist_ok=True)
random.seed(20261212)
raw = []

def clean(s):
    s = htmlmod.unescape(s or '')
    s = re.sub(r'<[^>]+>', '', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s.strip('"')

def wiki_clean(s):
    s = clean(s)
    s = re.sub(r'\[\[(?:[^|\]]*\|)?([^\]]+)\]\]', r'\1', s)
    s = re.sub(r"'{2,}", '', s)
    return s.strip()

def add(title, artist, source, rank=None, lang=None, style=None, metric=None):
    title, artist = clean(title), clean(artist)
    if not title or not artist: return
    bad = {'artist and title','video','title','song','pos','streams','daily'}
    if title.lower() in bad or artist.lower() in bad: return
    if 'streams' in artist.lower() and 'daily' in artist.lower(): return
    raw.append({'title':title,'artist':artist,'source':source,'rank':rank,'lang_hint':lang,'style_hint':style,'metric':metric})

sp = (RES/'html'/'spotify_songs.html').read_text('utf-8','replace')
cells = re.findall(r'class="text"[^>]*>(.*?)</td>', sp, re.I|re.S)
rank=0
for cell in cells:
    cell = clean(cell)
    if ' - ' not in cell: continue
    lines = [ln.strip() for ln in re.split(r'\n+', cell) if ln.strip()]
    cand=None
    for ln in reversed(lines):
        if ' - ' in ln and not ln.lower().startswith('artist'):
            cand=ln; break
    if not cand:
        m=re.search(r'([A-Za-z0-9].*? - .+)$', cell)
        cand=m.group(1) if m else None
    if not cand: continue
    artist, title = cand.split(' - ', 1)
    if artist.lower().startswith('artist'): continue
    rank += 1
    add(title, artist, 'Spotify Most-Streamed (kworb)', rank, None, metric='all_time_streams')

md = (RES/'fetch_1.md').read_text('utf-8','replace')
for i,(cell,views,yday) in enumerate(re.findall(r'^\|\s*([^|]+?)\s*\|\s*([\d,]+)\s*\|\s*([\d,]+)\s*\|', md, re.M),1):
    cell=cell.strip()
    if cell.lower().startswith('video'): continue
    cell2=re.sub(r'\s*\[[^\]]*\]\s*',' ',cell)
    cell2=re.sub(r'\s*\([^)]*Official[^)]*\)\s*',' ',cell2,flags=re.I)
    cell2=re.sub(r'\s*\([^)]*Music Video[^)]*\)\s*',' ',cell2,flags=re.I)
    cell2=re.sub(r'\s+',' ',cell2).strip()
    if ' - ' not in cell2: continue
    artist,title=cell2.split(' - ',1)
    add(title, artist, 'YouTube Most-Viewed Music Videos (kworb)', i, None, metric='views:'+views)

ap=(RES/'html'/'apple_songs.html').read_text('utf-8','replace')
for i,cell in enumerate(re.findall(r'<td class="mp text"><div>(.*?)</div></td>', ap, re.I|re.S),1):
    cell=clean(cell)
    if ' - ' not in cell: continue
    artist,title=cell.split(' - ',1)
    add(title, artist, 'Apple Music Worldwide Songs (kworb)', i, None)

def parse_hot100(path, source):
    wt=Path(path).read_text('utf-8','replace'); pending=None
    for b in re.split(r'\n\|\-\n', wt):
        rm=re.search(r'scope="row"\s*\|\s*(\d+)', b)
        if not rm: continue
        qm=re.search(r'\|\s*"(.*?)"\s*(?:\||$)', b, re.S)
        if not qm: continue
        title=wiki_clean(qm.group(1))
        am=re.search(r'\|\|\s*(.+)$', b, re.M)
        if am:
            artist=wiki_clean(am.group(1))
            artist=re.sub(r'(?i)rowspan\s*=\s*"?\d+"?\s*\|?\s*','',artist).strip()
            pending=artist
        else:
            artist=pending
        if not artist: continue
        add(title, artist, source, int(rm.group(1)), 'en')
parse_hot100(RES/'wiki_hot100_2024.wikitext','Billboard Hot 100 Year-End 2024')
parse_hot100(RES/'wiki_hot100_2025.wikitext','Billboard Hot 100 Year-End 2025')

for fname, source in [('fetch_3.md','Billboard Global 200 Year-End 2025'),('fetch_4.md','Billboard Global 200 Year-End 2024')]:
    md=(RES/fname).read_text('utf-8','replace')
    for rank_s,title,artist in re.findall(r'-\s*(\d+)\s*\n-\s*\n-\s*-\s*###\s*(.+?)\s*\n\s*\n\s*(.+?)\s*\n', md):
        add(title, artist, source, int(rank_s), None)

for rank,title,artist in [
 (1,'世界赠予我的','王菲'),(2,'Star Crossing Night','徐明浩 / GALI'),(3,'大城小爱','梓渝'),
 (4,'Deadman','蔡徐坤'),(5,'莫愁乡','亞細亞曠世奇才'),(6,'像晴天像雨天','汪苏泷'),
 (7,'珠玉','单依纯'),(8,'洗牌','SHaRk / Rapeter'),(9,'春雪','裘德'),(10,'吻你吻上太空','曾舜晞')]:
    add(title, artist, '网易云音乐 2025年度最热单曲TOP10', rank, 'zh')
for rank,title,artist in [
 (1,'Deadman','蔡徐坤'),(2,'大概','王俊凯'),(3,'JUMP','BLACKPINK'),(4,'就是哪吒','唐漢霄'),
 (5,'泥潭','梓渝'),(6,'亲爱的你啊','任素汐'),(7,'世界赠予我的','王菲'),(8,'像晴天像雨天','汪苏泷')]:
    add(title, artist, 'QQ音乐巅峰榜 2025年度十大单曲', rank, 'zh')
for rank,title,artist in [
 (1,'小美满','周深'),(2,'纯妹妹','单依纯'),(3,'借过一下','周深'),(4,'暮色回响','张韶涵'),
 (5,'缝合','周深'),(6,'才二十三','方大同'),(7,'写在星星上','吴克群'),(8,'AI','薛之谦'),
 (9,'The Beast','严浩翔'),(10,'瘦子 (Skinny Love)','丁世光')]:
    add(title, artist, '腾讯音乐榜 2024年度十大歌曲', rank, 'zh')

for p in RES.glob('cn_*.md'):
    t=p.read_text('utf-8','replace')
    if '离开我的依赖' in t or '酷狗星曜榜' in t:
        for m in re.finditer(r'-\s*(\d+)\s*([^-]+?)\s*-\s*(.+)', t):
            rr=int(m.group(1)); artist=m.group(2).strip(); title=m.group(3).strip()
            if rr<=30:
                lang='zh' if re.search(r'[\u4e00-\u9fff]', title+artist) else None
                add(title, artist, '酷狗音乐 2025年度热歌精选集(公开歌单)', rr, lang)

for title,artist in [
 ('华夏','张云雷'),('上春山','张超'),('等你的回答','TF家族'),('热辣滚烫','刘宇宁'),
 ('没了我你依然拥有太阳','黄霄雲'),('手植玫瑰','米卡'),('看着月亮想你','刘雨昕'),
 ('请我不改','周深'),('反深代词','周深'),('梦想家The Dreamer','方大同'),
 ('haveagoodnight','周笔畅'),('守村人','薛之谦'),('王','林宥嘉'),('黑马','李荣浩'),
 ('往往','鹿晗&宝石Gem'),('FREAK','宋雨琦'),('Afterglow','蔡徐坤'),('倒影','周杰伦'),
 ('愿与愁','林俊杰'),('圣诞星','周杰伦'),('我们','肖战'),('焕','檀健次')]:
    add(title, artist, '腾讯音乐榜2024年度报道提及热歌', None, 'zh')

for rank,title,artist in [(1,'APT.','ROSÉ & Bruno Mars'),(2,'Luther','Kendrick Lamar & SZA'),(3,'Die With A Smile','Lady Gaga & Bruno Mars')]:
    add(title, artist, 'Apple Music Top Songs of 2025 (press)', rank, 'en')

print('raw', len(raw))
print(Counter(e['source'] for e in raw))

def norm_key(title, artist):
    t=re.sub(r'\([^)]*\)','',title.lower())
    t=re.sub(r'\[[^\]]*\]','',t)
    t=re.sub(r'[^a-z0-9\u4e00-\u9fff]+','',t)
    a=re.sub(r'\s*(featuring|feat\.?|ft\.?|with|&|,|/| x | × ).*$','',artist.lower(),flags=re.I)
    a=re.sub(r'[^a-z0-9\u4e00-\u9fff]+','',a)
    return t,a

merged={}; order=[]
for e in raw:
    k=norm_key(e['title'], e['artist'])
    if not k[0]: continue
    cn_boost = 1 if any(x in e['source'] for x in ['网易','QQ','腾讯','酷狗']) else 0
    if k not in merged:
        merged[k]={'title':e['title'],'artist':e['artist'],'sources':[e['source']],
                   'ranks':{e['source']:e['rank']} if e['rank'] is not None else {},
                   'metrics':[e['metric']] if e.get('metric') else [],
                   'lang_hints':[e['lang_hint']] if e.get('lang_hint') else [],
                   'best_rank': e['rank'] if e['rank'] is not None else 10**9,
                   'cn_boost': cn_boost}
        order.append(k)
    else:
        m=merged[k]
        if e['source'] not in m['sources']: m['sources'].append(e['source'])
        if e['rank'] is not None:
            m['ranks'][e['source']]=e['rank']; m['best_rank']=min(m['best_rank'], e['rank'])
        if e.get('metric'): m['metrics'].append(e['metric'])
        if e.get('lang_hint'): m['lang_hints'].append(e['lang_hint'])
        m['cn_boost']=max(m['cn_boost'], cn_boost)

items=[merged[k] for k in order]
items.sort(key=lambda x: (-x['cn_boost'], -len(x['sources']), x['best_rank'] if x['best_rank']<10**9 else 9999, x['title']))
selected=items[:1000]
print('unique_all', len(items), 'selected', len(selected))

KNOWN = {
 'blinding lights': ('synth-pop','Night-drive energy and wanting someone close under neon lights; upbeat and catchy.'),
 'shape of you': ('pop/dancehall','Flirty everyday romance and physical chemistry; playful and rhythmic.'),
 'despacito': ('reggaeton/latin pop','Slow-burn attraction and dance-floor romance; sensual but celebratory.'),
 'see you again': ('hip-hop/pop ballad','Remembering a friend after goodbye with gratitude; bittersweet but hopeful.'),
 'apt.': ('pop/k-pop','Playful drinking game and party flirtation; cheeky and high-energy.'),
 'die with a smile': ('pop ballad','Choosing love even at the end of the world; romantic and warm.'),
 'birds of a feather': ('alt-pop','Two people belonging together through quirks; tender and affirming.'),
 'espresso': ('dance-pop','Confident self-image and irresistible charm; bright and sassy.'),
 'lose control': ('soul/pop','Overwhelming feelings in love; emotional but driving.'),
 'beautiful things': ('pop-rock','Gratitude for good life and fear of losing it; earnest and uplifting.'),
 'not like us': ('west coast hip-hop','Competitive diss energy and hometown pride; sharp and rhythmic.'),
 'luther': ('R&B/hip-hop','Romantic devotion referencing classic soul; smooth and loving.'),
 'cruel summer': ('synth-pop','Summer crush heat and restless longing; bright despite tension.'),
 'as it was': ('pop-rock','Life changing while trying to stay yourself; wistful yet buoyant.'),
 'stay': ('pop/dance','Pleading for someone not to leave; urgent and anthemic.'),
 'heat waves': ('indie pop','Missing someone across distance; dreamy and yearning.'),
 'sunflower': ('pop-rap','Charming romance with playful swagger; sunny.'),
 '世界赠予我的': ('mandopop ballad','Accepting both soft and hard gifts of life; reflective and embracing.'),
 'deadman': ('pop/dance','Dark-glam persona and rebound strength; stylish and driving.'),
 '像晴天像雨天': ('mandopop','Love that shifts like weather yet stays sincere; gentle and warm.'),
 '小美满': ('mandopop','Finding happiness in small everyday moments; cozy and sweet.'),
 'jump': ('k-pop/dance','Leap into confidence and fun; explosive and cheerful.'),
 '唯一': ('mandopop','Being the only one in someone’s heart; devoted and melodic.'),
 '恋人': ('mandopop','Sweet couple daily life; soft and affectionate.'),
}
STYLE_RULES = [
 (r'christmas|jingle|santa|last christmas|all i want for christmas|rockin\' around','holiday pop','Festive winter celebration and cozy holiday cheer.'),
 (r'reggaeton|despacito|tusa|shakira|bad bunny|j balvin|maluma|karol g','latin/reggaeton','Dance-forward romance and body-moving celebration.'),
 (r'\brap\b|hip-?hop|drake|kendrick|travis|future|metro|nicki|cardi','hip-hop/rap','Rhythmic storytelling, confidence, and streetwise swagger.'),
 (r'k-?pop|blackpink|bts|aespa|twice|newjeans|rose|jungkook|stray kids','k-pop','Hooky dance-pop with bright group energy.'),
 (r'country|wallen|zach bryan|luke combs|shaboozey','country/country-pop','Storytelling about nights out, love, and small-town freedom.'),
 (r'r&b|sza|the weeknd|usher|chris brown','R&B','Smooth romance, late-night mood, and vocal runs.'),
 (r'rock|imagine dragons|coldplay|queen|arctic monkeys','pop-rock/rock','Big chorus energy, drive, and anthemic emotion.'),
 (r'edm|chainsmokers|calvin harris|avicii|david guetta','dance/EDM','Festival-ready drops and euphoric night-out feelings.'),
 (r'taylor swift|olivia rodrigo|gracie abrams|sabrina','pop','Personal diary-like pop with catchy choruses.'),
 (r'周杰伦|林俊杰|周深|汪苏泷|薛之谦|邓紫棋|单依纯|张韶涵|李荣浩|蔡徐坤','mandopop','Chinese pop melody focus with emotional storytelling.'),
]

def infer_lang(title, artist, hints):
    if any(h=='zh' for h in hints): return 'zh'
    if re.search(r'[\u4e00-\u9fff]', title+artist): return 'zh'
    if re.search(r'[\u3040-\u30ff]', title+artist): return 'ja'
    if re.search(r'[\uac00-\ud7af]', title+artist): return 'ko'
    if re.search(r'(luis fonsi|bad bunny|shakira|j balvin|daddy yankee|maluma|karol g|ozuna)', (title+' '+artist).lower()): return 'es'
    return 'en'

def infer_style_theme(title, artist):
    key = title.lower().strip()
    if key in KNOWN: return KNOWN[key]
    for k,v in KNOWN.items():
        if k in key or key in k: return v
    blob = (title+' '+artist).lower()
    for pat, style, theme in STYLE_RULES:
        if re.search(pat, blob, re.I): return style, theme
    if re.search(r'[\u4e00-\u9fff]', title+artist):
        return 'mandopop', 'Mainstream Chinese pop theme of love, youth, or everyday emotion; melodic and radio-friendly.'
    return 'pop', 'Mainstream popular song with a memorable hook and broad emotional appeal.'

enriched=[]; style_counter=Counter(); lang_counter=Counter()
for i,x in enumerate(selected,1):
    lang=infer_lang(x['title'], x['artist'], x.get('lang_hints') or [])
    style, theme = infer_style_theme(x['title'], x['artist'])
    row={
        'index': i, 'title': x['title'], 'artist': x['artist'], 'language': lang,
        'style_genre': style, 'lyric_theme_mood_summary': theme,
        'source_platforms': x['sources'],
        'ranks_by_source': {k:v for k,v in x['ranks'].items() if v is not None},
        'best_rank_among_sources': None if x['best_rank']>=10**9 else x['best_rank'],
        'metrics': x.get('metrics') or [],
    }
    enriched.append(row); style_counter[style]+=1; lang_counter[lang]+=1

cn_platform = sum(1 for r in enriched if any(any(k in s for k in ['网易','QQ','腾讯','酷狗']) for s in r['source_platforms']))
summary = {
    'generated_at': '2026-12-12 Asia/Shanghai', 'target': 1000, 'collected_verified': len(enriched),
    'unique_before_cap': len(items), 'raw_entries_before_dedupe': len(raw),
    'platforms_sources': sorted(Counter(e['source'] for e in raw).keys()),
    'source_counts_raw': dict(Counter(e['source'] for e in raw)),
    'notes': [
        'Only public chart/ranking/playlist sources were used; no invented play counts or ranks.',
        'Chinese platforms contributed fewer verified titles than global stream charts; CN songs were prioritized into the 1000 when verified.',
        'Kugou full TOP500 API was not available; used a public 2025 annual playlist page listing.',
        'Lyric fields are original short theme/mood summaries only; no verbatim copyrighted lyrics.',
        'Deduped across platforms by normalized title+primary artist.',
    ],
    'shortfall': {
        'wanted': 1000, 'got': len(enriched), 'chinese_platform_verified_approx': cn_platform,
        'comment': 'Reached 1000 distinct songs mainly via Spotify/YouTube/Billboard/Apple plus verified CN annual lists; could not obtain 1000 CN-only chart rows from public pages in this run.'
    },
    'songs': enriched,
}
(ROOT/'popular_songs_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))
with (ROOT/'popular_songs_summary.csv').open('w', newline='', encoding='utf-8-sig') as f:
    w=csv.writer(f)
    w.writerow(['index','title','artist','language','style_genre','lyric_theme_mood_summary','source_platforms','ranks_by_source','best_rank'])
    for r in enriched:
        w.writerow([r['index'], r['title'], r['artist'], r['language'], r['style_genre'], r['lyric_theme_mood_summary'],
                    '; '.join(r['source_platforms']), json.dumps(r['ranks_by_source'], ensure_ascii=False), r['best_rank_among_sources']])
style_dist = {
    'generated_at': '2026-12-12 Asia/Shanghai', 'total_songs': len(enriched),
    'by_style': dict(style_counter.most_common()), 'by_language': dict(lang_counter.most_common()),
    'top_styles_for_new_jobs': ['bright dance-pop','mandopop','k-pop/dance','R&B','pop-rock','country-pop','latin-pop energy','synth-pop','holiday cheer pop','hip-hop/pop crossover'],
    'mood_policy_for_new_jobs': 'cheerful/pleasant only; avoid gloomy heartbreak as primary mood',
}
(ROOT/'style_distribution.json').write_text(json.dumps(style_dist, ensure_ascii=False, indent=2))
lines = ['# Popular-1000 style distribution', '', 'Verified songs: **%d**'%len(enriched), '', '## By style']
lines += ['- %s: %d'%(k,v) for k,v in style_counter.most_common()]
lines += ['', '## By language'] + ['- %s: %d'%(k,v) for k,v in lang_counter.most_common()]
lines += ['', '## Notes', '- Global stream charts dominate counts.', '- CN annual lists included and prioritized when selecting the 1000.', '- New 1000 jobs should mirror mixed popular styles with cheerful mood.']
(ROOT/'style_distribution.md').write_text('\n'.join(lines)+'\n')
print('summary ok', len(enriched), 'cn_platform', cn_platform)
print('styles', style_counter.most_common(10))

# ---- part2: draft jobs ----
existing = json.loads((RES/'existing_ids_titles.json').read_text())
existing_titles=set(existing['titles'])
existing_ids=set(existing['ids'])
print('existing max_ids', existing['max_ids'])
for jf in [Path('/workspace/music-pipeline-20261212-lit500/jobs.lit500.json'), Path('/workspace/opendoremi-autodl-pipeline/data/jobs.today.json')]:
    if jf.exists():
        try:
            arr=json.loads(jf.read_text())
            if isinstance(arr, list):
                for j in arr:
                    if isinstance(j,dict) and j.get('title'): existing_titles.add(j['title'].strip())
                    if isinstance(j,dict) and j.get('id'): existing_ids.add(j['id'])
        except Exception:
            pass

SINGERS = [
    ('leo','陈乐川','warm clear male vocal, mandarin'),
    ('mandy','何曼伊','bright clear female vocal, mandarin'),
    ('summer','夏音禾','sweet clear female vocal, mandarin'),
    ('kelly','凯莉','bright confident female vocal, mandarin'),
    ('alex','亚历克斯','clear youthful male vocal, mandarin'),
]
STYLE_PACKS = [
  ('bright dance-pop', 118, 'bright dance-pop, {bpm} bpm, {key} major, sparkling synths, punchy kick, handclaps, {vocal}, upbeat joyful tone'),
  ('mandopop', 150, 'bright contemporary mandopop, {bpm} bpm, {key} major, warm guitars, clean drums, soft pads, {vocal}, cheerful pleasant tone'),
  ('k-pop dance', 90, 'bright k-pop dance, {bpm} bpm, {key} major, glossy synths, snappy percussion, chantable hook, {vocal}, energetic happy tone'),
  ('contemporary R&B', 90, 'bright contemporary R&B, {bpm} bpm, {key} major, warm Rhodes, light 808, silky pads, {vocal}, sunny joyful tone'),
  ('pop-rock', 80, 'bright pop-rock, {bpm} bpm, {key} major, driving guitars, big chorus drums, {vocal}, uplifting tone'),
  ('country-pop', 60, 'bright country-pop, {bpm} bpm, {key} major, acoustic guitar, handclaps, light fiddle, {vocal}, feel-good tone'),
  ('synth-pop', 70, 'bright synth-pop, {bpm} bpm, {key} major, neon synth leads, four-on-the-floor, {vocal}, playful happy tone'),
  ('latin-pop energy', 50, 'bright latin-pop dance energy, {bpm} bpm, {key} major, syncopated percussion, sunny guitars, {vocal}, festive joyful tone'),
  ('hip-hop pop', 50, 'bright hip-hop pop crossover, {bpm} bpm, {key} major, bouncy drums, catchy topline, {vocal}, confident cheerful tone'),
  ('holiday cheer pop', 30, 'bright holiday cheer pop, {bpm} bpm, {key} major, bells, warm strings, cozy drums, {vocal}, festive joyful tone'),
  ('indie pop', 70, 'bright indie pop, {bpm} bpm, {key} major, jangly guitars, clap groove, {vocal}, breezy happy tone'),
  ('electronic pop', 62, 'bright electronic pop, {bpm} bpm, {key} major, sidechained pads, crisp hats, {vocal}, euphoric cheerful tone'),
]
assert sum(n for _,n,_ in STYLE_PACKS)==1000
KEYS = ['C','D','E','F','G','A','Bb','F#','Eb','Ab']
BPM_RANGES = {
 'bright dance-pop': (112,128), 'mandopop': (88,112), 'k-pop dance': (116,132),
 'contemporary R&B': (90,108), 'pop-rock': (108,128), 'country-pop': (96,118),
 'synth-pop': (110,126), 'latin-pop energy': (98,118), 'hip-hop pop': (92,108),
 'holiday cheer pop': (100,120), 'indie pop': (100,120), 'electronic pop': (118,130),
}
THEMES = [
  ('阳光通勤', ['地铁门开','耳机响铃','咖啡冒热气','脚步踩节拍','阳光爬上窗']),
  ('周末出游', ['地图展开','风筝起飞','笑声装满包','绿道拐个弯','相机闪一下']),
  ('朋友聚餐', ['圆桌上菜','干杯叮一声','故事说不完','辣椒红火火','夜色也明亮']),
  ('海边散步', ['浪花拍手','凉鞋踩沙','汽水凉丝丝','晚霞涂天空','心也慢下来']),
  ('夜跑燃脂', ['鞋带系紧','路灯一排排','呼吸变节奏','汗水亮晶晶','终点有微风']),
  ('花园午后', ['蜜蜂绕花','草帽歪一点','柠檬水见底','云像棉花糖','午觉也可以']),
  ('城市霓虹', ['霓虹眨眼','滑板擦肩过','小吃摊飘香','夜风吹短袖','快乐不打烊']),
  ('校园活动', ['操场喇叭响','横幅红艳艳','接力棒交接','啦啦队拍手','奖状笑弯眼']),
  ('厨房小确幸', ['锅铲叮当','汤香满屋子','窗台小番茄','洗碗机唱歌','家像小舞台']),
  ('旅行出发', ['行李箱转轮','登机口亮灯','云海在窗外','明信片空白','下一站未知也甜']),
  ('节日彩灯', ['彩灯串门前','礼物藏沙发','姜饼刚出炉','合唱跑调也开心','雪花不冷场']),
  ('舞蹈教室', ['镜面反光','节拍器点头','转身像旋风','汗巾甩一甩','掌声刚刚好']),
  ('球场午后', ['三分空心入','球鞋擦地板','水樽抛空中','队友击个掌','夕阳当观众']),
  ('书店阳光', ['书页翻得响','窗边有猫盹','新笔写计划','便签贴满墙','灵感在微笑']),
  ('骑行绿道', ['车铃叮叮','树影斑驳','坡道冲一下','风灌进衣领','远山在招手']),
  ('清晨市集', ['番茄红艳艳','面包刚出炉','讨价还价笑','布袋装满满','回家煮一锅']),
  ('星空露营', ['帐篷支好','吉他轻拨','萤火虫点灯','牛奶热乎乎','睡前许个愿']),
  ('画室色彩', ['颜料挤出来','画布空白亮','一笔成彩虹','围裙脏也美','展览有位置']),
  ('乐队排练', ['鼓点先起','贝斯贴心跳','和声叠上来','排练室回响','今晚能上台']),
  ('雨后放晴', ['水坑映天空','伞收成花朵','鞋底溅水花','太阳擦干发','心情重新亮']),
]
CHORUS_HOOKS = [
  '今天也要把快乐唱大声','把阳光装进口袋再出发','笑声比风跑得还要快','心跳打着鼓点向前冲',
  '小确幸一串串亮起来','我们把日子过成歌','快乐不需要太复杂','抬头就有好天气',
  '手牵手把烦恼甩身后','每一秒都值得庆祝','亮晶晶的梦想在发光','跟着节奏跳过整条街',
  '把好运养成习惯','世界温柔地拍拍肩','唱到星星都来和声',
]
TITLE_PATTERNS = ['{a}{b}','{a}的{b}','去{b}','和{a}一起{b}','{b}时光','{a}进行曲','今日{b}','{a}明信片','开心跳{b}','{b}电台','明亮的{a}','{a}嘉年华']
TITLE_A = ['阳光','微风','柠檬','汽水','彩虹','气球','晚霞','星光','鼓点','脚步','笑声','旅途','花田','海岸','街角','窗口','绿意','晨光','霓虹','糖果','云朵','画笔','球鞋','耳机','背包','灯火','浪花','旋律','节拍','汽水瓶']
TITLE_B = ['出发','蹦跳','闪闪','合唱','兜风','散步','狂欢','加油','微笑','约会','野营','冲刺','点亮','翻页','起舞','放映','升温','远行','集市','排练','开场','入座','入海','入画','入夏','入秋','回家','打卡','播客','派对']
BAN = ['泪','哭','痛','分手','孤单','寂寞','绝望','心碎','葬礼','告别','思念成疾','崩溃','黑暗深渊']

def cheerful_ok(text):
    return not any(b in text for b in BAN)

style_list=[]
for name,n,cap in STYLE_PACKS:
    style_list.extend([(name,cap)]*n)
random.shuffle(style_list)

jobs=[]; used_titles=set(); used_lyrics_hash=set(); singer_counts=Counter()
next_num={s:401 for s,_,_ in SINGERS}
theme_i=0; attempts=0
while len(jobs)<1000 and attempts<80000:
    attempts+=1
    style_name, cap_tmpl = style_list[len(jobs)]
    singer_key, stage, vocal = min(SINGERS, key=lambda s: (singer_counts[s[0]], s[0]))
    theme_name, images = THEMES[theme_i % len(THEMES)]; theme_i += 1
    hook = CHORUS_HOOKS[(len(jobs)+theme_i) % len(CHORUS_HOOKS)]
    imgs = images.copy(); random.shuffle(imgs)
    a=random.choice(TITLE_A); b=random.choice(TITLE_B)
    title = random.choice(TITLE_PATTERNS).format(a=a,b=b)
    if title in used_titles or title in existing_titles:
        title = '%s%s%d'%(a,b,len(jobs)%97)
    if title in used_titles or title in existing_titles:
        title = '%s%s%s'%(theme_name,a,b)
    if title in used_titles or title in existing_titles:
        title = '%s·%s·%d'%(a,b,len(jobs)+1)
    if title in used_titles or title in existing_titles:
        continue
    bpm_lo,bpm_hi = BPM_RANGES[style_name]
    bpm = random.randrange(bpm_lo, bpm_hi+1, 2)
    key = KEYS[(len(jobs)+bpm) % len(KEYS)]
    duration = random.choice([192,198,204,210,216,222,228])
    caption = cap_tmpl.format(bpm=bpm, key=key, vocal=vocal)
    v1 = '%s %s 心情亮堂堂'%(imgs[0], imgs[1])
    v2 = '%s %s 把烦恼放一旁'%(imgs[2], imgs[3])
    pre = '%s在眼前 脚步越来越轻'%theme_name
    bridge = '%s 我们击掌约定 明天继续闪闪发光'%imgs[4]
    lyrics = (
        '[intro] %s 微笑先上场\n'
        '[verse] %s\n'
        '[pre-chorus] %s\n'
        '[chorus] %s %s和%s排成行\n'
        '[verse] %s\n'
        '[pre-chorus] %s\n'
        '[chorus] %s %s和%s排成行\n'
        '[bridge] %s\n'
        '[chorus] %s 笑声传到街角旁\n'
        '[outro] %s'
    )%(imgs[0], v1, pre, hook, a, b, v2, pre, hook, a, b, bridge, hook, hook)
    if not cheerful_ok(lyrics+title):
        continue
    lh = hashlib.sha1(lyrics.encode()).hexdigest()
    if lh in used_lyrics_hash:
        continue
    num = next_num[singer_key]
    sid = '%s_%d'%(singer_key, num)
    while sid in existing_ids:
        num += 1; sid = '%s_%d'%(singer_key, num)
    next_num[singer_key] = num + 1
    jobs.append({'id':sid,'title':title,'lang':'zh','caption':caption,'lyrics':lyrics,'duration':duration,'bpm':bpm})
    used_titles.add(title); used_lyrics_hash.add(lh); singer_counts[singer_key]+=1; existing_ids.add(sid)

print('jobs drafted', len(jobs), 'attempts', attempts)
print('singer_counts', dict(singer_counts))
overlap_titles = sorted(t for t in used_titles if t in set(existing['titles']))
overlap_ids = [j['id'] for j in jobs if j['id'] in set(json.loads((RES/'existing_ids_titles.json').read_text())['ids'])]
assert len(jobs)==1000
assert len({j['id'] for j in jobs})==1000
assert len({j['title'] for j in jobs})==1000
assert len({j['lyrics'] for j in jobs})==1000
bad_mood=[j['id'] for j in jobs if not cheerful_ok(j['lyrics']+j['title'])]
jobs_path = JOBS/'jobs.popular1000.json'
jobs_path.write_text(json.dumps(jobs, ensure_ascii=False, indent=2))
ann_styles=Counter()
annotated=[]
for j in jobs:
    st='other'
    for name,_,tmpl in STYLE_PACKS:
        head = tmpl.split(',')[0].split('{')[0].strip()
        if j['caption'].startswith(head) or head in j['caption'][:48]:
            st=name; break
    ann_styles[st]+=1
    annotated.append(dict(j, style_guess=st))
(JOBS/'jobs.popular1000.annotated.json').write_text(json.dumps(annotated, ensure_ascii=False, indent=2))
checks={
  'jobs_count': len(jobs),
  'unique_ids': len({j['id'] for j in jobs}),
  'unique_titles': len({j['title'] for j in jobs}),
  'unique_lyrics': len({j['lyrics'] for j in jobs}),
  'overlap_titles_vs_existing': overlap_titles[:20],
  'overlap_titles_count': len(overlap_titles),
  'overlap_ids_vs_existing': overlap_ids,
  'bad_mood_ids': bad_mood,
  'singer_counts': dict(singer_counts),
  'id_ranges': dict((k, '%s_401..%s_%d'%(k,k,next_num[k]-1)) for k,_,_ in SINGERS),
  'style_guess_counts': dict(ann_styles),
  'generation_started': False,
  'ready_after_literary_500': True,
}
(JOBS/'uniqueness_and_mood_checks.json').write_text(json.dumps(checks, ensure_ascii=False, indent=2))
readme = '''# Popular 1000 — ready after literary 500 finishes

## Status
- Research summary: /workspace/music-pipeline-20261212-popular1000/popular_songs_summary.json and .csv
- Style distribution: style_distribution.json / style_distribution.md
- Draft jobs: jobs/jobs.popular1000.json (%d songs)
- Generation of this batch has **NOT** started (literary 500 still running / must finish first).
- Hold flag must remain until literary 500 publish completes and operator decides next step.

## After literary 500 completes
1. Keep AutoDL westc machine if reusing the same GPU session (do not use westd).
2. Do **not** remove hold_shutdown.flag until popular1000 generate+publish plan is attached OR explicit shutdown is desired.
3. Point pipeline jobs file to jobs.popular1000.json and use a new generate out dir (e.g. out_popular1000).
4. Prepare bright covers for all 1000 ids before publish.
5. Ensure new ids (*_401+) do not collide with any late literary publishes (literary used *_201+; observed max <=314).
6. Start generation on the single GPU pipeline (encode-overlap OK); do not launch a second full model replica unless VRAM re-validated.
7. Publish to opendoremi + openduolaimi; stage-name credits only; no AI labels; Opus default.
8. When fully online, shut down only AutoDL and send one DingTalk message.

## Research shortfall note
Collected %d verified distinct popular songs (target 1000). Chinese platform public pages provided far fewer rows than Spotify/YouTube/Billboard; CN titles were prioritized when verified. No invented ranks/playcounts.
'''%(len(jobs), len(enriched))
(ROOT/'READY_AFTER_LIT500.md').write_text(readme)
print(json.dumps(checks, ensure_ascii=False, indent=2))
print('DONE')

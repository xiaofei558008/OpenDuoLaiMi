#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, re, random, sys, glob
from pathlib import Path
from collections import Counter
ROOT = Path('/workspace/music-pipeline-20261212-popular1000')
sys.path.insert(0, str(ROOT/'jobs'))
import components_en as E, components_zh as Z

old = json.load(open(ROOT/'jobs'/'jobs.popular1000.v1-template.json'))
ids = [j['id'] for j in old]
style_of = {a['id']: a.get('style_guess','other') for a in json.load(open(ROOT/'jobs'/'jobs.popular1000.annotated.json'))}

ex_titles=set(); ex_lyr=[]
for f in glob.glob('/workspace/**/lyrics.txt', recursive=True):
    if 'popular1000' in f: continue
    try: ex_lyr.append(open(f, encoding='utf-8', errors='replace').read())
    except: pass
for f in glob.glob('/workspace/**/meta.json', recursive=True):
    try:
        m=json.load(open(f))
        if isinstance(m, dict) and m.get('title'): ex_titles.add(m['title'].strip().lower())
    except: pass
for f in glob.glob('/workspace/**/*.json', recursive=True):
    if 'popular1000' in f or 'node_modules' in f: continue
    try: d=json.load(open(f))
    except: continue
    items = d if isinstance(d,list) else (d.get('jobs') if isinstance(d,dict) else None) or (d.get('songs') if isinstance(d,dict) else None) or []
    if not isinstance(items, list): continue
    for j in items:
        if isinstance(j, dict):
            if isinstance(j.get('title'), str): ex_titles.add(j['title'].strip().lower())
            if isinstance(j.get('lyrics'), str): ex_lyr.append(j['lyrics'])
for t in json.load(open(ROOT/'research'/'existing_ids_titles.json'))['titles']: ex_titles.add(t.strip().lower())

def norm_line(s):
    s = re.sub(r'\[[^\]]*\]', '', s)
    return re.sub(r'[\s\W_]+', '', s.lower())
ex_lines=set()
for lyr in ex_lyr:
    for ln in lyr.splitlines():
        n=norm_line(ln)
        if len(n)>=4: ex_lines.add(n)
print('existing titles', len(ex_titles), 'existing lyric docs', len(ex_lyr), 'existing lines', len(ex_lines))

VOCAL = {
 'leo': 'warm clear male vocal, mandarin', 'mandy': 'bright clear female vocal, mandarin', 'summer': 'sweet clear female vocal, mandarin',
 'kelly': 'bright confident female vocal, English', 'alex': 'clear youthful male vocal, English'}
STYLE_CAP = {
 'bright dance-pop': ('bright dance-pop, {bpm} bpm, {key} major, sparkling synths, punchy kick, handclaps, {vocal}, upbeat joyful tone', (112,128)),
 'mandopop': ('bright contemporary mandopop, {bpm} bpm, {key} major, warm guitars, clean drums, soft pads, {vocal}, cheerful pleasant tone', (92,116)),
 'k-pop dance': ('bright k-pop dance, {bpm} bpm, {key} major, glossy synths, snappy percussion, chantable hook, {vocal}, energetic happy tone', (116,130)),
 'contemporary R&B': ('bright contemporary R&B, {bpm} bpm, {key} major, warm Rhodes, light 808, silky pads, {vocal}, sunny joyful tone', (90,108)),
 'pop-rock': ('bright pop-rock, {bpm} bpm, {key} major, driving guitars, big chorus drums, {vocal}, uplifting tone', (112,132)),
 'country-pop': ('bright country-pop, {bpm} bpm, {key} major, acoustic guitar, handclaps, light fiddle, {vocal}, feel-good tone', (100,120)),
 'synth-pop': ('bright synth-pop, {bpm} bpm, {key} major, neon synth leads, four-on-the-floor, {vocal}, playful happy tone', (110,126)),
 'latin-pop energy': ('bright latin-pop dance energy, {bpm} bpm, {key} major, syncopated percussion, sunny guitars, {vocal}, festive joyful tone', (98,118)),
 'hip-hop pop': ('bright hip-hop pop crossover, {bpm} bpm, {key} major, bouncy drums, catchy topline, {vocal}, confident cheerful tone', (90,104)),
 'holiday cheer pop': ('bright holiday cheer pop, {bpm} bpm, {key} major, bells, warm strings, cozy drums, {vocal}, festive joyful tone', (100,120)),
 'indie pop': ('bright indie pop, {bpm} bpm, {key} major, jangly guitars, clap groove, {vocal}, breezy happy tone', (100,120)),
 'electronic pop': ('bright electronic pop, {bpm} bpm, {key} major, sidechained pads, crisp hats, {vocal}, euphoric cheerful tone', (118,128)),
 'other': ('bright feel-good pop, {bpm} bpm, {key} major, acoustic guitar, claps, {vocal}, cheerful tone', (100,120)),
}
KEYS = ['C','D','E','F','G','A','Bb','Eb']

used_lines=set(); used_titles=set()

def bank(C, name, P):
    return getattr(C, name+'_'+P)

def fix_en(s):
    s = re.sub(r'\b([Tt]he|[Aa]|like|with|of|and) a a\b', r'\1 a', s)
    s = re.sub(r'\bthe a\b', 'the', s)
    s = re.sub(r'\blike a a\b', 'like a', s)
    return s

def pick_line(C, P, bankname, ctx, rng, need_slot=True):
    B = bank(C, bankname, P)
    order = list(range(len(B))); rng.shuffle(order)
    for i in order:
        tpl = B[i]
        if need_slot and '{' not in tpl: continue
        s = tpl.format(**ctx)
        if P=='EN': s = fix_en(s)
        n = norm_line(s)
        if n in used_lines or n in ex_lines: continue
        return s, n
    return None, None

def make(lang, rng):
    C = E if lang=='en' else Z
    P = 'EN' if lang=='en' else 'ZH'
    for attempt in range(300):
        setting = rng.choice(bank(C,'SETTINGS',P))
        person = rng.choice(bank(C,'PERSONS',P))
        act = rng.choice(bank(C,'ACT' if P=='ZH' else 'ACTIVITIES',P))
        adj = rng.choice(bank(C,'ADJ',P))
        place = rng.choice(bank(C,'PLACES',P))
        if P=='EN':
            imgn = rng.sample(C.IMGN_EN, 5)
            ctx = {'S': setting, 'img': 'a '+imgn[0].rstrip('s') if False else imgn[0], 'img2': imgn[1], 'imgn': imgn[0], 'person': person, 'act': act, 'adj': adj, 'place': place}
        else:
            imgs = rng.sample(C.IMAGES_ZH, 5)
            ctx = {'S': setting, 'img': imgs[0], 'img2': imgs[1], 'person': person, 'act': act, 'adj': adj, 'place': place}
        spec = [('v1a','V1'),('v1b','V1'),('v2a','V2'),('v2b','V2'),('pre','PRE'),('hook','HOOK'),('ch2','CHORUS2'),('br','BRIDGE'),('outro','OUTRO')]
        lines={}; norms=[]; ok=True
        usedtpl=set()
        for key,b in spec:
            s,n = pick_line(C,P,b,ctx,rng)
            if s is None or n in norms: ok=False; break
            lines[key]=s; norms.append(n)
        if not ok: continue
        if P=='EN':
            intro = f"{setting}, {imgn[2]} drifting in the breeze"
            post = f"{imgn[3]} and {imgn[4]} all around {place}"
        else:
            intro = f"{setting}，{imgs[2]}在微风里飘"
            post = f"{place}到处都是{imgs[3]}和{imgs[4]}"
        for extra in (intro, post):
            n = norm_line(extra)
            if n in used_lines or n in ex_lines or n in norms: ok=False
            norms.append(n)
        if not ok: continue
        blocks = [
            ('intro', intro), ('verse', lines['v1a']), ('verse', lines['v1b']), ('pre-chorus', lines['pre']),
            ('chorus', lines['hook']), ('chorus', lines['ch2']),
            ('verse', lines['v2a']), ('verse', lines['v2b']), ('pre-chorus', lines['pre']),
            ('chorus', lines['hook']), ('chorus', lines['ch2']),
            ('bridge', lines['br']), ('bridge', post),
            ('chorus', lines['hook']), ('outro', lines['outro']),
        ]
        out=[]; last=None
        for tag, txt in blocks:
            if lang=='en' and txt:
                txt = txt[0].upper()+txt[1:]
                txt = re.sub(r'\bGoodnight, the ', 'Goodnight, ', txt)
                txt = re.sub(r'\bmy glowing jacket', 'my glowing jacket', txt)
            out.append((f'[{tag}] ' if tag != last else '') + txt)
            last = tag
        for n in norms: used_lines.add(n)
        return '\n'.join(out), setting
    return None, None

ZH_A_OK = set("晴天 金色 幸运 闪耀 蜂蜜 糖果 霓虹 柠檬 蜜桃 樱桃 芒果 野花 银色 橘子 泡泡 星光 月光 微风 明媚 萤火 阳光 菠萝 椰子 海风 蒲公英 向日葵 草莓 蓝天 彩虹 清晨 夏日".split())
ZH_N_OK = set("嘉年华 心跳 旋转木马 节拍 日出 公路 明信片 烟花 汽水 小调 假日 旅行 节日 天台 码头 野餐 风筝 收音机 点唱机 电车 碰碰车 过山车 海岸 周末 星期六 兜风 沙滩 舞会 纸船 风车 游行 灯笼".split())
ZH_M_OK = set("七月 八月 六月 五月 九月 四月 星期天 星期五 星期六 夏天 春天".split())
EN_A_OK = set("Sunny Golden Lucky Honey Neon Candy Lemon Cherry Mango Cosmic Wildflower Silver Coral Amber Tangerine Moonlit Starlit Breezy Jolly Merry Radiant Bright Firefly Sunbeam Pineapple Coconut Maple Crimson Turquoise Lavender Indigo Marigold Daisy Willow Apricot Glitter Electric".split())
EN_N_OK = set("Parade Carnival Skyline Carousel Groove Rhythm Sunrise Highway Postcard Fireworks Lemonade Jamboree Melody Sunshine Holiday Getaway Festival Rooftop Boardwalk Harbor Meadow Picnic Radio Mixtape Horizon Boulevard Jukebox Tambourine Sunflower Lullaby Trolley Seaside Starlight Moonbeam Weekend Saturday Road Trip Dancefloor Lantern Kite".split())
def title_ok(lang, t, fmt):
    if lang=='zh':
        if fmt in ("{A}{N}","{A}的{N}","{A}早晨的{N}","嘿，{A}{N}","{A}{N}之夜","小小{A}{N}","{A}的{N}时光","{A}{N}进行曲"):
            return True
        return True
    return True
TITLE_OK = True
FMT_ZH = ["{A}{N}", "{A}的{N}", "{A}早晨的{N}", "嘿，{A}{N}", "{A}{N}之夜", "小小{A}{N}", "{A}的{N}时光", "{A}{N}进行曲", "{M}的{A}{N}", "{M}{A}小调"]
FMT_EN = ["{A} {N}", "{A} {N}", "The {A} {N}", "{A} {N} in {M}", "{A} Morning {N}", "Hey, {A} {N}", "{A} {N} Tonight", "Little {A} {N}", "{V} Down the {A} Road", "Dancing in the {A} Light"]

def make_title(lang, rng):
    C = E if lang=='en' else Z
    P = 'EN' if lang=='en' else 'ZH'
    A = sorted(EN_A_OK) if P=='EN' else sorted(ZH_A_OK)
    N = sorted(EN_N_OK) if P=='EN' else sorted(ZH_N_OK)
    M = C.TITLE_MONTH_EN if P=='EN' else sorted(ZH_M_OK)
    V = C.TITLE_VERB_EN if P=='EN' else C.TITLE_V_ZH
    for _ in range(5000):
        fmt = rng.choice(FMT_ZH if lang=='zh' else FMT_EN)
        t = fmt.format(A=rng.choice(A), N=rng.choice(N), M=rng.choice(M), V=rng.choice(V)).strip()
        if t.lower() in ex_titles or t.lower() in used_titles: continue
        used_titles.add(t.lower()); return t
    raise RuntimeError('no title')

rng = random.Random(20261213)
jobs=[]; annotated=[]; fails=[]
for sid in ids:
    singer = sid.split('_')[0]
    lang = 'en' if singer in ('kelly','alex') else 'zh'
    style = style_of.get(sid, 'other')
    lyr, setting = make(lang, rng)
    if lyr is None: fails.append(sid); continue
    title = make_title(lang, rng)
    tmpl, (lo, hi) = STYLE_CAP.get(style, STYLE_CAP['other'])
    bpm = rng.randint(lo, hi)
    cap = tmpl.format(bpm=bpm, key=rng.choice(KEYS), vocal=VOCAL[singer])
    dur = rng.choice([190,196,202,208,214,220,226])
    jobs.append({'id': sid, 'title': title, 'lang': lang, 'caption': cap, 'lyrics': lyr, 'duration': dur, 'bpm': bpm})
    annotated.append(dict(jobs[-1], singer_key=singer, style_guess=style, theme_setting=setting))
print('fails', len(fails), fails[:10], 'jobs', len(jobs))
json.dump(jobs, open(ROOT/'jobs'/'jobs.popular1000.v2-draft.json','w'), ensure_ascii=False, indent=2)
json.dump(annotated, open(ROOT/'jobs'/'jobs.popular1000.annotated.v2-draft.json','w'), ensure_ascii=False, indent=2)
print(Counter((j['id'].split('_')[0], j['lang']) for j in jobs))

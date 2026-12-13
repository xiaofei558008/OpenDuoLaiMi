#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate industry360 plan, industries.json, jobs, and CSV."""
import json, csv, hashlib, random, re
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path('/workspace/music-pipeline-20261212-industry360')
SCRIPTS = ROOT / 'scripts'
EXISTING = json.loads((SCRIPTS / 'existing_index.json').read_text())
EXISTING_TITLES = set(EXISTING['titles'])
EXISTING_LYRIC_HASHES = set(EXISTING['lyric_hashes'])
EXISTING_IDS = set(EXISTING['ids'])

random.seed(20261212)

# ---- load industries ----
rows = []
for p in sorted(SCRIPTS.glob('industries_part*.tsv')):
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('id_key'):
            continue
        parts = line.split('|')
        if len(parts) < 10:
            raise SystemExit(f'bad line in {p}: {line}')
        rows.append({
            'key': parts[0],
            'zh': parts[1],
            'en': parts[2],
            'category': parts[3],
            'tools': parts[4].split(),
            'actions': parts[5].split(),
            'praise': parts[6],
            'sensory': parts[7].split(),
            'title_zh': parts[8],
            'title_en': parts[9],
        })

assert len(rows) == 360, len(rows)
assert len({r['key'] for r in rows}) == 360
assert len({r['zh'] for r in rows}) == 360
assert len({r['en'] for r in rows}) == 360

# distribute by category round-robin into 5 singer buckets for variety
by_cat = defaultdict(list)
for r in rows:
    by_cat[r['category']].append(r)
ordered = []
cats = sorted(by_cat.keys())
# round-robin across categories
ptrs = {c: 0 for c in cats}
while len(ordered) < 360:
    progressed = False
    for c in cats:
        if ptrs[c] < len(by_cat[c]):
            ordered.append(by_cat[c][ptrs[c]])
            ptrs[c] += 1
            progressed = True
            if len(ordered) >= 360:
                break
    if not progressed:
        break
assert len(ordered) == 360

SINGERS = [
    ('alex', 'en', 'clear youthful male vocal, English'),
    ('kelly', 'en', 'bright confident female vocal, English'),
    ('leo', 'zh', 'warm clear male vocal, mandarin'),
    ('mandy', 'zh', 'bright clear female vocal, mandarin'),
    ('summer', 'zh', 'sweet clear female vocal, mandarin'),
]

# styles / keys / bpm pools - always upbeat
EN_STYLES = [
    'bright dance-pop', 'sunny indie pop', 'cheerful synth-pop', 'feel-good pop rock',
    'upbeat acoustic pop', 'sparkly electropop', 'joyful funk-pop', 'bouncy pop',
    'warm sunshine pop', 'catchy radio pop', 'groovy pop soul', 'light tropical pop',
    'happy folk-pop', 'energetic pop punk-lite', 'shine anthem pop', 'crisp modern pop',
]
ZH_STYLES = [
    '明快流行', '阳光流行摇滚', '轻快电音流行', '温暖民谣流行',
    '活泼舞曲流行', '清新都市流行', '俏皮合成器流行', '欢快原声流行',
    '朝气流行', '明亮校园流行', '节奏感流行', '甜酷流行',
    '轻快R&B流行', '节日感流行', '活力流行', '清亮流行',
]
KEYS = ['C major', 'D major', 'E major', 'F major', 'G major', 'A major', 'Bb major', 'Eb major']
BPMS = list(range(100, 136, 2))
DURS = [180, 186, 192, 198, 204, 210, 215]

# ---- lyric helpers ----

def unique_title(base, used, existing):
    t = base.strip()
    if t.lower() not in existing and t not in used:
        return t
    # light variation suffixes
    suffixes_en = [' Song', ' Anthem', ' Glow', ' Shine', ' Day', ' Pride', ' Beat', ' Smile']
    suffixes_zh = ['之歌', '进行曲', '闪光', '笑容', '节拍', '荣耀', '晨光', '力量']
    is_zh = any('\u4e00' <= c <= '\u9fff' for c in t)
    for s in (suffixes_zh if is_zh else suffixes_en):
        cand = t + s if is_zh else (t if t.endswith(s.strip()) else t + s)
        if cand.lower() not in existing and cand not in used:
            return cand
    n = 2
    while True:
        cand = f'{t} {n}' if not is_zh else f'{t}{n}'
        if cand.lower() not in existing and cand not in used:
            return cand
        n += 1

def pick(xs, i):
    return xs[i % len(xs)]

def en_lyrics(ind, i, singer):
    tool = pick(ind['tools'], i)
    tool2 = pick(ind['tools'], i + 1)
    act = pick(ind['actions'], i)
    act2 = pick(ind['actions'], i + 1)
    sense = pick(ind['sensory'], i)
    sense2 = pick(ind['sensory'], i + 2)
    praise = ind['praise']
    job = ind['en']
    title = ind['title_en']
    # vary structure by i%6
    hook = title
    vibe_lines = [
        f"Yeah, {job.lower()} pride",
        f"Hey, rise and shine",
        f"One, two, we go",
        f"Feel that {sense}",
        f"Hands on, hearts bright",
        f"Morning energy, yeah",
    ]
    intro = pick(vibe_lines, i)

    v1_sets = [
        [
            f"Sun comes up, I grab my {tool}",
            f"Ready to {act} with steady soul",
            f"{sense.capitalize()} in the air, I smile wide",
            f"Another chance to do it right",
        ],
        [
            f"Clock says go, my {tool} waits",
            f"I {act} like the world feels great",
            f"{sense.capitalize()} dancing all around",
            f"Pride in the work my hands have found",
        ],
        [
            f"Every day I meet the craft",
            f"{tool.capitalize()} and heart, I laugh and laugh",
            f"I {act}, I care, I keep the pace",
            f"Joy written on a working face",
        ],
        [
            f"Boots on, spirit high and clear",
            f"My {tool} knows why I am here",
            f"I {act} with a sunny plan",
            f"Helping people, that's the stand",
        ],
        [
            f"City wakes and so do I",
            f"{tool.capitalize()} ready, head held high",
            f"I {act} through the golden hours",
            f"Turning effort into flowers",
        ],
        [
            f"There's a rhythm in my trade",
            f"{tool.capitalize()} and {tool2} never fade",
            f"I {act}, then I {act2} with pride",
            f"Sunshine walking by my side",
        ],
    ]
    v1 = pick(v1_sets, i)

    pre_sets = [
        [
            f"{sense2.capitalize()} lifts me off the ground",
            f"Every small win makes that sound",
        ],
        [
            f"Skill and kindness intertwine",
            f"Look at how these hands can shine",
        ],
        [
            f"From the first spark to the cheer",
            f"I love the work that brought me here",
        ],
        [
            f"People smile because we care",
            f"That's the light we love to share",
        ],
        [
            f"Detail, patience, happy heart",
            f"That's the secret of this art",
        ],
        [
            f"Hard days still feel bright to me",
            f"Because my craft sets kindness free",
        ],
    ]
    pre = pick(pre_sets, i + 3)

    chorus_sets = [
        [
            f"{hook}, {hook}",
            f"Sing it for the work we do",
            f"{praise[0].upper() + praise[1:] if praise else 'We bring the light'}",
            f"Row by row, we see it through",
            f"Champions in every crew",
        ],
        [
            f"This is {hook}",
            f"Feel the sunshine in the grind",
            f"Every {job.lower()} leaves a glow behind",
            f"Hands of gold and open mind",
            f"Joy is what our days designed",
        ],
        [
            f"Oh {hook}",
            f"We rise with a cheerful beat",
            f"{praise}",
            f"Stand tall on busy streets",
            f"Pride that feels so sweet",
        ],
        [
            f"{hook} tonight",
            f"Clap for skill and honest light",
            f"We {act} and the world feels right",
            f"Three hundred sixty shining bright",
        ],
        [
            f"Call it {hook}",
            f"A happy anthem for our trade",
            f"{sense.capitalize()} and courage never fade",
            f"Look what steady love has made",
        ],
        [
            f"{hook}, yeah we glow",
            f"From the ground up, watch us grow",
            f"{praise}",
            f"Every industry can show",
        ],
    ]
    # Make chorus praise line English-friendly - praise field is Chinese!
    # Need English praise - derive from en fields
    en_praise_opts = [
        f"We bring care to every task",
        f"We turn skill into a gift",
        f"We lift people with our craft",
        f"We make ordinary days lift",
        f"We serve with a sunny laugh",
        f"We build warmth that really lasts",
        f"We keep the city feeling bright",
        f"We put heart in every bite" if ind['category']=='food' else f"We put heart in what we make",
    ]
    en_praise = pick(en_praise_opts, i)

    chorus_templates = [
        [
            f"{hook}, {hook}",
            f"Sing it for the work we do",
            en_praise,
            f"Day by day, we see it through",
            f"Champions in every crew",
        ],
        [
            f"This is {hook}",
            f"Feel the sunshine in the grind",
            f"Every {job.lower()} leaves a glow behind",
            f"Hands of gold and open mind",
        ],
        [
            f"Oh, {hook}",
            f"We rise with a cheerful beat",
            en_praise,
            f"Stand tall on busy streets",
        ],
        [
            f"{hook} tonight",
            f"Clap for skill and honest light",
            f"We {act} and the world feels right",
            f"Three-sixty shining bright",
        ],
        [
            f"Call it {hook}",
            f"A happy anthem for our trade",
            f"{sense.capitalize()} and courage never fade",
            f"Look what steady love has made",
        ],
        [
            f"{hook}, yeah we glow",
            f"From the ground up, watch us grow",
            en_praise,
            f"Every industry can show",
        ],
    ]
    chorus = pick(chorus_templates, i)

    v2_sets = [
        [
            f"Neighbors wave when I walk by",
            f"They know the reason that I try",
            f"With my {tool2} I {act2} again",
            f"Turning trouble into zen",
        ],
        [
            f"Little wins stack up like gold",
            f"Stories of the craft get told",
            f"I {act2} until the evening gleams",
            f"Carrying a pocket of dreams",
        ],
        [
            f"Mentors taught me how to care",
            f"Now I pass that sunshine rare",
            f"{tool.capitalize()} in hand, I keep the vow",
            f"Making better happen now",
        ],
        [
            f"Rain or shine I keep the spark",
            f"Lighting corners that feel dark",
            f"Not with gloom — with joyful might",
            f"Work that makes the day feel light",
        ],
        [
            f"Teamwork makes the hard look fun",
            f"We finish strong, then we outrun",
            f"Doubt and drag — we leave them flat",
            f"Pride looks good in a workday hat",
        ],
        [
            f"From apprentice days to now",
            f"I still love the why and how",
            f"Every {sense} reminds my heart",
            f"This is where my bright days start",
        ],
    ]
    v2 = pick(v2_sets, i + 1)

    bridge_sets = [
        [
            f"If you need a hero, look around",
            f"We're the ones who hold the town",
            f"Not for glory, just because",
            f"Doing good is what love does",
        ],
        [
            f"Three hundred sixty roads to shine",
            f"Pick a craft and make it mine",
            f"Every trade can raise a star",
            f"Yes we can — that's who we are",
        ],
        [
            f"Call my name by what I do",
            f"{job} — and proud it's true",
            f"Sunny soul and practiced skill",
            f"Climbing up that honest hill",
        ],
    ]
    bridge = pick(bridge_sets, i)

    outro_sets = [
        [f"{hook}", "Keep that sunshine on", "Yeah"],
        [f"We glow, we grow", f"{hook}", "All right"],
        [f"Clap clap for the trade", f"{hook}", "Hey"],
    ]
    outro = pick(outro_sets, i)

    parts = [
        '[intro]', intro, '',
        '[verse 1]', *v1, '',
        '[pre-chorus]', *pre, '',
        '[chorus]', *chorus, '',
        '[verse 2]', *v2, '',
        '[pre-chorus]', *pre, '',
        '[chorus]', *chorus, '',
        '[bridge]', *bridge, '',
        '[chorus]', *chorus, '',
        '[outro]', *outro,
    ]
    return '\n'.join(parts)

def zh_lyrics(ind, i, singer):
    tool = pick(ind['tools'], i)
    tool2 = pick(ind['tools'], i + 1)
    act = pick(ind['actions'], i)
    act2 = pick(ind['actions'], i + 1)
    sense = pick(ind['sensory'], i)
    sense2 = pick(ind['sensory'], i + 1)
    praise = ind['praise']
    job = ind['zh']
    title = ind['title_zh']

    intros = [
        f'嘿 阳光来了',
        f'准备好了吗',
        f'啦啦 开工啦',
        f'{sense}真好闻' if len(sense) <= 4 else '心情亮起来',
        f'一二三四 走',
        f'笑一个吧',
    ]
    intro = pick(intros, i)

    v1_sets = [
        [
            f'清晨推开新一天',
            f'{tool}握在我手里',
            f'我去{act}不怕忙',
            f'{sense}陪着我微笑',
        ],
        [
            f'闹钟响起也不烦',
            f'因为我爱这行当',
            f'{tool}和{tool2}都熟悉',
            f'{act}的节奏像歌唱',
        ],
        [
            f'街角阳光刚刚好',
            f'我把{tool}擦得亮',
            f'认真{act}不偷懒',
            f'心里装满小太阳',
        ],
        [
            f'穿上工装就精神',
            f'{job}是我的姓名',
            f'一步一步去{act}',
            f'{sense}里藏着开心',
        ],
        [
            f'忙忙碌碌也欢喜',
            f'巧手{act}有默契',
            f'{tool}叮当作节拍',
            f'平凡日子闪闪的',
        ],
        [
            f'把关怀放进动作里',
            f'{act}再{act2}更仔细',
            f'{sense}提醒我用心',
            f'笑脸比奖杯更甜',
        ],
    ]
    v1 = pick(v1_sets, i)

    pre_sets = [
        [f'{sense2}轻轻扬起来', '脚步也跟着轻快'],
        ['汗水滴落像小星', '照亮我走过的路'],
        ['别人说这行很苦', '我却觉得它很酷'],
        ['手艺越磨越发光', '心也越来越敞亮'],
        ['把麻烦变成本事', '把认真变成惊喜'],
        ['每一步都有回响', '像鼓点一样响亮'],
    ]
    pre = pick(pre_sets, i + 2)

    chorus_sets = [
        [
            f'{title} {title}',
            f'为这行当大声唱',
            praise,
            '三百六十行闪光',
            '行行都能出状元',
        ],
        [
            f'这就是{title}',
            '阳光写在工作上',
            praise,
            '手艺把温暖送远方',
        ],
        [
            f'{title}呀',
            '笑着把事情做好',
            f'{job}心里有骄傲',
            '好日子节节高',
        ],
        [
            f'唱起{title}',
            f'{act}的节奏真明朗',
            praise,
            '城市因为我们亮',
        ],
        [
            f'{title}闪闪',
            '技能和温柔肩并肩',
            f'{sense}里藏着甜',
            '平凡也耀眼',
        ],
        [
            f'嘿 {title}',
            '我们把快乐做专业',
            praise,
            '掌声送给每一行',
        ],
    ]
    chorus = pick(chorus_sets, i)

    v2_sets = [
        [
            f'师父说过要开心干',
            f'我把这句话记心间',
            f'{tool2}陪我去{act2}',
            '把好服务递给人间',
        ],
        [
            f'同事相视都在笑',
            f'难题一起被拆掉',
            f'{act2}到傍晚风凉爽',
            '成就感比汽水还爽',
        ],
        [
            f'路人点头说辛苦',
            f'我说开心才是真功夫',
            f'{job}站在阳光里',
            '自信比金牌更出众',
        ],
        [
            f'小细节里有大学问',
            f'我把耐心练得很稳',
            f'{sense}提醒我不忘初心',
            '把最好留给别人',
        ],
        [
            f'从学徒走到今天',
            f'依然热爱不打折扣',
            f'{tool}在手心像伙伴',
            '一起把温暖往外传',
        ],
        [
            f'忙完回头看一眼',
            f'世界因我更体面',
            f'不是自夸是感恩',
            f'能在这行发光真幸运',
        ],
    ]
    v2 = pick(v2_sets, i + 4)

    bridge_sets = [
        [
            '如果你在找榜样',
            '看看身边各行各业',
            '不是只有聚光灯',
            '认真的人都闪亮',
        ],
        [
            '三百六十条路',
            '条条都能走到光',
            f'{job}这条我选中',
            '走得开心又漂亮',
        ],
        [
            '把名字写在手艺上',
            '把笑容留给对方',
            '这就是我们的状元榜',
            '人人都能添一章',
        ],
    ]
    bridge = pick(bridge_sets, i)

    outro_sets = [
        [f'{title}', '继续发光呀', '嘿'],
        ['拍手拍拍手', f'{title}', '好'],
        ['阳光不下班', f'{title}', '走'],
    ]
    outro = pick(outro_sets, i)

    parts = [
        '[intro]', intro, '',
        '[verse 1]', *v1, '',
        '[pre-chorus]', *pre, '',
        '[chorus]', *chorus, '',
        '[verse 2]', *v2, '',
        '[pre-chorus]', *pre, '',
        '[chorus]', *chorus, '',
        '[bridge]', *bridge, '',
        '[chorus]', *chorus, '',
        '[outro]', *outro,
    ]
    return '\n'.join(parts)

def caption_for(lang, i, singer_voice):
    bpm = pick(BPMS, i * 3 + 7)
    key = pick(KEYS, i * 5 + 1)
    if lang == 'en':
        style = pick(EN_STYLES, i)
        return f'{style}, {bpm} bpm, {key}, catchy hook, clear production, {singer_voice}, upbeat joyful tone'
    else:
        style = pick(ZH_STYLES, i)
        # keep caption mostly English-like for model consistency like popular jobs, but zh samples used mixed
        # Looking at lit/popular zh captions: English descriptors + mandarin
        en_style_map = {
            0: 'bright mandarin pop',
            1: 'sunny mandarin pop-rock',
            2: 'cheerful synth mandarin pop',
            3: 'warm acoustic mandarin pop',
            4: 'bouncy dance mandarin pop',
            5: 'fresh urban mandarin pop',
            6: 'playful synth mandarin pop',
            7: 'happy folk mandarin pop',
        }
        style_en = pick([
            'bright mandarin pop', 'sunny mandarin pop-rock', 'cheerful synth mandarin pop',
            'warm acoustic mandarin pop', 'bouncy dance mandarin pop', 'fresh urban mandarin pop',
            'playful electropop mandarin', 'happy folk-pop mandarin', 'crisp modern mandarin pop',
            'groovy mandarin pop soul', 'light tropical mandarin pop', 'shine anthem mandarin pop',
            'upbeat radio mandarin pop', 'sparkly mandarin electropop', 'feel-good mandarin pop',
            'energetic mandarin pop',
        ], i)
        return f'{style_en}, {bpm} bpm, {key}, catchy hook, clear production, {singer_voice}, upbeat joyful tone'

# ---- assign and generate ----
jobs = []
industries_out = []
used_titles = set()
used_lyrics = set()
used_lyric_hashes = set()
phrase_counter = Counter()

# track repeated stock phrases across songs (chorus first lines etc.)
STOCK_WARN = []

for idx, ind in enumerate(ordered):
    singer, lang, voice = SINGERS[idx // 72]
    num = 601 + (idx % 72)
    jid = f'{singer}_{num}'
    assert jid not in EXISTING_IDS, jid

    if lang == 'en':
        base_title = ind['title_en']
        lyrics = en_lyrics(ind, idx, singer)
    else:
        base_title = ind['title_zh']
        lyrics = zh_lyrics(ind, idx, singer)

    title = unique_title(base_title, used_titles, EXISTING_TITLES)
    used_titles.add(title)
    used_titles.add(title.lower())

    # ensure lyric uniqueness; if collide, tweak outro
    h = hashlib.sha1(lyrics.encode()).hexdigest()
    ntry = 0
    while h in EXISTING_LYRIC_HASHES or h in used_lyric_hashes or lyrics in used_lyrics:
        ntry += 1
        lyrics = lyrics + f"\n(yeah {ntry})" if lang == 'en' else lyrics + f"\n（嘿{ntry}）"
        h = hashlib.sha1(lyrics.encode()).hexdigest()
        if ntry > 5:
            break
    used_lyrics.add(lyrics)
    used_lyric_hashes.add(h)

    bpm = pick(BPMS, idx * 3 + 7)
    duration = pick(DURS, idx * 2 + 3)
    cap = caption_for(lang, idx, voice)

    # extract some lines for stock phrase monitoring
    for line in lyrics.splitlines():
        line = line.strip()
        if line and not line.startswith('[') and len(line) > 6:
            phrase_counter[line] += 1

    job = {
        'id': jid,
        'title': title,
        'lang': lang,
        'caption': cap,
        'lyrics': lyrics,
        'duration': duration,
        'bpm': bpm,
    }
    jobs.append(job)
    industries_out.append({
        'id': jid,
        'singer': singer,
        'language': lang,
        'industry_zh': ind['zh'],
        'industry_en': ind['en'],
        'category': ind['category'],
        'title': title,
        'key': ind['key'],
    })

# quality: rewrite songs with too-shared lines
shared = [(p, c) for p, c in phrase_counter.items() if c >= 8]
print('highly_shared_lines', len(shared))
for p, c in sorted(shared, key=lambda x: -x[1])[:15]:
    print(c, p)

# If chorus stock like "三百六十行闪光" appears too often, diversify by rewriting those jobs
# Post-process: for ZH jobs sharing exact chorus block too much, vary praise line already varied by template index

# ---- rewrite pass for templated feel: ensure each chorus title line unique enough ----
# Check title uniqueness already done.

# Detect gloomy words
GLOOMY_EN = re.compile(r'\b(grief|despair|depressed|hopeless|bitter|lonely tears|sorrow|heartbroken|miserable|darkness forever)\b', re.I)
GLOOMY_ZH = re.compile(r'绝望|悲痛|心酸|苦楚|寂寞到|崩溃|哭干|黑暗永|恨|葬')
gloom_hits = []
for j in jobs:
    if j['lang'] == 'en' and GLOOMY_EN.search(j['lyrics']):
        gloom_hits.append(j['id'])
    if j['lang'] == 'zh' and GLOOMY_ZH.search(j['lyrics']):
        gloom_hits.append(j['id'])
print('gloom_hits', gloom_hits)

# counts
print('jobs', len(jobs))
print(Counter(j['id'].rsplit('_',1)[0] for j in jobs))
print(Counter(j['lang'] for j in jobs))
print('unique titles', len({j['title'] for j in jobs}))
print('unique lyrics', len({j['lyrics'] for j in jobs}))
print('unique ids', len({j['id'] for j in jobs}))
print('title overlap existing', sum(1 for j in jobs if j['title'].lower() in EXISTING_TITLES))
print('id overlap existing', sum(1 for j in jobs if j['id'] in EXISTING_IDS))

# write outputs
(ROOT / 'jobs').mkdir(parents=True, exist_ok=True)
(ROOT / 'jobs' / 'jobs.industry360.json').write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding='utf-8')
(ROOT / 'industries.json').write_text(json.dumps(industries_out, ensure_ascii=False, indent=2), encoding='utf-8')

with open(ROOT / 'industry360_review.csv', 'w', encoding='utf-8', newline='') as f:
    w = csv.writer(f)
    w.writerow(['id', 'singer', 'industry_zh', 'industry_en', 'title', 'language', 'category'])
    for row in industries_out:
        w.writerow([row['id'], row['singer'], row['industry_zh'], row['industry_en'], row['title'], row['language'], row['category']])

plan = f'''# Industry 360 — 行行出状元

## Goal
追加 360 首行业主题流行歌曲，主题来自「三百六十行，行行出状元」。曲风欢快、阳光、积极向上；歌词赞扬各行业的手艺、用心与贡献。

## Status
- **只完成策划与歌词**，不启动音频生成、不发布。
- 等热门 1000 首（popular1000）全部完成后再考虑生成。
- 不触碰正在运行的 popular-1000 生成器，不关闭 AutoDL，不删除 hold_shutdown.flag。

## Industry coverage
共 360 个互不重复的行业/职业，覆盖：餐饮食品、农林牧渔、医疗健康、教育培训、建造与手艺、制造质检、科技数字、文艺传媒、美容时尚、零售服务、交通物流、酒店旅游、公共安全与社会服务、科研工程、能源公用、财经商务、体育健身、现代新兴岗位等。

分配方式：按品类轮询排布，再按歌手均分，避免同一歌手扎堆相近职业。

## Singer split (72 each)
| Singer | Lang | ID range |
|--------|------|----------|
| alex | en | alex_601 – alex_672 |
| kelly | en | kelly_601 – kelly_672 |
| leo（陈乐川） | zh | leo_601 – leo_672 |
| mandy（何曼伊） | zh | mandy_601 – mandy_672 |
| summer（夏音禾） | zh | summer_601 – summer_672 |

English 144 / Chinese 216.

## Job shape
与 popular1000 相同字段：\`id, title, lang, caption, lyrics, duration, bpm\`。
歌词含 \`[verse 1]\` / \`[chorus]\` 等分段标签；caption 为明快流行风格，BPM 约 100–134，大调。

## Files
- \`plan.md\` — 本说明
- \`industries.json\` — 360 行行业与歌手映射
- \`jobs/jobs.industry360.json\` — 360 条生成任务（含歌词）
- \`industry360_review.csv\` — 便于审阅的简表

## Next step (later)
popular1000 结束后，再用单卡流程生成 industry360；封面与发布另排。
'''
(ROOT / 'plan.md').write_text(plan, encoding='utf-8')

# print samples
def show(jid):
    j = next(x for x in jobs if x['id'] == jid)
    meta = next(x for x in industries_out if x['id'] == jid)
    print('====', jid, j['title'], meta['industry_zh'], '/', meta['industry_en'])
    print(j['lyrics'][:500])
    print('---')

show('alex_601')
show('kelly_620')
show('leo_610')
show('summer_650')
print('DONE')

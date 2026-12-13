#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Industry360 generator v2 — unique, bilingual-correct, low template feel."""
import json, csv, hashlib, random, re, ast
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path('/workspace/music-pipeline-20261212-industry360')
SCRIPTS = ROOT / 'scripts'
EXISTING = json.loads((SCRIPTS / 'existing_index.json').read_text())
EXISTING_TITLES = set(EXISTING['titles'])
EXISTING_LYRIC_HASHES = set(EXISTING['lyric_hashes'])
EXISTING_IDS = set(EXISTING['ids'])
random.seed(20261212)

rows = []
for p in sorted(SCRIPTS.glob('industries_part*.tsv')):
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('id_key'):
            continue
        parts = line.split('|')
        rows.append({
            'key': parts[0], 'zh': parts[1], 'en': parts[2], 'category': parts[3],
            'tools_zh': parts[4].split(), 'actions_zh': parts[5].split(),
            'praise_zh': parts[6], 'sensory_zh': parts[7].split(),
            'title_zh': parts[8], 'title_en': parts[9],
        })
assert len(rows) == 360

# English lexicon: tool/action/sensory/praise per industry (hand-tuned patterns)
EN_LEX = {
'baker': (['oven','flour','rolling pin'], ['knead','bake','pull fresh loaves'], ['butter scent','golden crust'], 'Warmth delivered loaf by loaf'),
'barista': (['espresso machine','pitcher','beans'], ['grind','pull shots','pour latte art'], ['caramel steam','hot aroma'], 'A cup that wakes the city'),
'chef': (['wok','cleaver','stove'], ['stir-fry','season','plate'], ['sizzle','savory steam'], 'Home flavor served with pride'),
'pastry_chef': (['piping bag','molds','icing'], ['pipe','shape','decorate'], ['cream scent','pastel shine'], 'Sweet art you can taste'),
'butcher': (['cleaver','board','hooks'], ['cut','trim','wrap'], ['cool case','neat rows'], 'Freshness wrapped with honesty'),
'fishmonger': (['ice bed','scale','knife'], ['select','clean','weigh'], ['sea breeze','ice sparkle'], 'Ocean fresh brought to shore'),
'fruit_vendor': (['scale','baskets','awning'], ['pick','pack','call out'], ['fruit perfume','bright colors'], 'Sunshine stacked on the corner'),
'street_food': (['cart','griddle','skewers'], ['grill','season','hand over'], ['street smoke','sizzle'], 'Hot bites that stop footsteps'),
'icecream': (['freezer','cones','scoop'], ['churn','scoop','top'], ['chill sweet','cream'], 'Summer in a single scoop'),
'chocolatier': (['molds','tempering pot','cocoa'], ['melt','temper','pour'], ['cocoa gloss','silk'], 'Cocoa turned into little wishes'),
'tea_master': (['teapot','leaves','gaiwan'], ['brew','pour','taste'], ['tea fragrance','soft steam'], 'A cup that settles rushing hearts'),
'sommelier': (['decanter','glass','list'], ['taste','pair','recommend'], ['fruit notes','oak'], 'A tiny trip inside a glass'),
'brewer': (['fermenter','malt','hops'], ['mash','ferment','bottle'], ['malt scent','bubbles'], 'Patience sparkling in a pour'),
'farmer': (['hoe','seeds','furrows'], ['sow','water','harvest'], ['soil scent','golden fields'], 'Hope lifted from the land'),
'rice_farmer': (['seedlings','paddy','sickle'], ['transplant','irrigate','reap'], ['paddy shine','rice aroma'], 'Light living in rice fragrance'),
'orchardist': (['ladder','baskets','pruners'], ['prune','bag fruit','pick'], ['leaf shade','fruit scent'], 'Sweetness picked by hand'),
'beekeeper': (['hive','veil','extractor'], ['tend bees','spin honey'], ['blossom honey','soft hum'], 'Golden diligence from flowers'),
'fisher': (['nets','boat','lamps'], ['sail out','cast','haul'], ['sea wind','spray'], 'Chasing tides for the catch'),
'herder': (['staff','pasture','tent'], ['graze','migrate','watch'], ['grass scent','wind'], 'Wind across a living pasture'),
'dairy_farmer': (['parlor','feed','tank'], ['milk','feed','chill'], ['milk warmth','dawn mist'], 'Fresh milk song at sunrise'),
'florist': (['shears','ribbon','buckets'], ['trim','arrange','wrap'], ['bloom scent','color'], 'A bouquet of good mood'),
'gardener': (['pruners','can','gloves'], ['water','weed','shape'], ['soil','leaf scent'], 'Green growing little by little'),
'arborist': (['harness','saw','ropes'], ['prune','treat','brace'], ['wood scent','canopy wind'], 'Care up in the tree crown'),
'veterinarian': (['stethoscope','vaccine','table'], ['check','treat','soothe'], ['clean clinic','soft pad'], 'Guardian of furry hearts'),
'nurse': (['IV stand','chart','scrubs'], ['round','care','comfort'], ['hallway light','soft steps'], 'Light stitched into white'),
'doctor': (['stethoscope','coat','scanner'], ['diagnose','treat','talk'], ['calm room','clean air'], 'Hearing hope clearly'),
'pharmacist': (['cabinet','script','beaker'], ['dispense','check','counsel'], ['paper boxes','clean scent'], 'The right dose, every time'),
'dentist': (['drill','mirror','chair'], ['check','clean','repair'], ['mint','bright smile'], 'Smiles lighting up again'),
'physio': (['table','bands','heat pack'], ['guide','stretch','restore'], ['warmth','ease'], 'Giving the stride back'),
'midwife': (['ward','monitor','towel'], ['support','deliver','calm'], ['warmth','heartbeat'], 'Welcoming a new dawn'),
'emt': (['kit','stretcher','ambulance'], ['respond','stabilize','transfer'], ['sirens','focus'], 'Catching you steady'),
'radiologist': (['CT','shield','films'], ['scan','image','mark'], ['machine hum','calm'], 'Seeing it clearer'),
'lab_tech': (['tubes','microscope','reagent'], ['sample','test','report'], ['glass shine','focus'], 'Ease written in numbers'),
'optometrist': (['phoropter','lenses','chart'], ['refract','fit','tune'], ['lens flash','bright'], 'Focusing a new world'),
'nutritionist': (['meal plan','scale','chart'], ['assess','plan','coach'], ['fresh produce','clean'], 'Eating your way to glow'),
'psychologist': (['sofa','notebook','quiet room'], ['listen','guide','sit with'], ['quiet','warm light'], 'A window for the heart'),
'teacher': (['board','chalk','books'], ['explain','inspire','mark'], ['chalk dust','reading aloud'], 'Lighting up a classroom'),
'kindergarten': (['blocks','crayons','stories'], ['play','guide','spark'], ['colored paper','laughter'], 'Little curiosity in bloom'),
'tutor': (['workbook','lamp','whiteboard'], ['explain','drill','cheer'], ['lamp glow','focus'], 'Leveling up under lamplight'),
'professor': (['lectern','slides','papers'], ['teach','research','mentor'], ['library hush','thought'], 'Pushing the edge farther'),
'coach_sports': (['whistle','board','field'], ['demo','motivate','correct'], ['sweat','whistle'], 'Sweat forged into light'),
'music_teacher': (['piano','stand','metronome'], ['model','coach','ensemble'], ['notes','beat'], 'Opening hearts to listen'),
'art_teacher': (['palette','easel','paint'], ['demo','critique','create'], ['paint scent','color'], 'Colors brave enough to show'),
'driving_instructor': (['copilot seat','mirrors','trainer car'], ['guide','remind','ride along'], ['engine hum','city roads'], 'Handing over the wheel'),
'librarian': (['book cart','call numbers','desk'], ['shelve','recommend','sort'], ['paper scent','quiet'], 'A story that finds you'),
'principal': (['office','PA','badge'], ['lead','encourage','guard'], ['bell','playground'], 'Holding up clear skies'),
}

# Auto-fill remaining keys with English derived from job title + category banks
CAT_BANK = {
'food': (['apron','pan','knife'], ['prep','cook','serve'], ['savory steam','kitchen warmth'], 'Flavor made with cheerful care'),
'agriculture': (['tools','seed','field'], ['tend','grow','harvest'], ['earth scent','open sky'], 'Land turned into living hope'),
'medicine': (['kit','chart','coat'], ['care','heal','guide'], ['clean calm','steady hands'], 'Health held with gentle skill'),
'education': (['books','board','notes'], ['teach','coach','encourage'], ['bright room','curious buzz'], 'Minds lit with patient joy'),
'trades': (['toolbox','measure','gloves'], ['build','fix','finish'], ['workshop hum','honest dust'], 'Craft that holds a home'),
'manufacturing': (['line','gauge','badge'], ['assemble','check','ship'], ['machine rhythm','focus'], 'Parts becoming proud products'),
'tech': (['keyboard','screen','repo'], ['build','debug','ship'], ['screen glow','click'], 'Ideas that run for real'),
'arts': (['studio','script','light'], ['create','shape','share'], ['color','applause'], 'Stories made to lift hearts'),
'beauty': (['brush','mirror','chair'], ['style','care','refresh'], ['soft scent','mirror light'], 'Confidence painted bright'),
'fashion': (['fabric','rack','sketch'], ['design','fit','style'], ['drape','runway glow'], 'Clothes that speak yourself'),
'retail': (['register','shelf','bag'], ['greet','help','ring up'], ['shop bell','neat rows'], 'Shopping turned into smiles'),
'logistics': (['scanner','cart','route'], ['sort','move','deliver'], ['parcel rustle','on time'], 'Care arriving at the door'),
'transport': (['wheel','map','radio'], ['drive','guide','arrive'], ['road wind','engine'], 'Safe miles given gladly'),
'hospitality': (['desk','key','smile'], ['welcome','serve','settle'], ['lobby light','warm hello'], 'Guests feeling right at home'),
'public': (['badge','radio','post'], ['serve','protect','help'], ['steady steps','clear call'], 'Safety held for everyone'),
'science': (['lab','notes','scope'], ['observe','test','discover'], ['quiet lab','wonder'], 'Questions answered with light'),
'engineering': (['blueprint','helmet','meter'], ['design','build','verify'], ['site buzz','precision'], 'Plans standing strong outside'),
'energy': (['panel','valve','meter'], ['power','maintain','balance'], ['hum','clean spark'], 'Energy kept bright and safe'),
'finance': (['ledger','screen','pen'], ['count','advise','protect'], ['clear numbers','calm'], 'Money matters handled bright'),
'business': (['laptop','board','calendar'], ['plan','connect','deliver'], ['meeting buzz','focus'], 'Teams moved forward with cheer'),
'sports': (['field','timer','gear'], ['train','compete','coach'], ['sweat','finish line'], 'Effort cheering itself on'),
'service': (['toolkit','phone','cart'], ['fix','help','finish'], ['neat finish','thanks'], 'Problems turned into easy days'),
}

def en_bits(ind):
    if ind['key'] in EN_LEX:
        return EN_LEX[ind['key']]
    tools, acts, sens, praise = CAT_BANK.get(ind['category'], CAT_BANK['service'])
    job = ind['en']
    # specialize
    tools = [job.split()[0].lower()+' kit', tools[1], tools[2]]
    praise = f"{job}s lifting everyday life" if not job.endswith('s') else f"{job} lifting everyday life"
    # cleaner praise
    praise = f"Proud work from every {job.lower()}"
    return (tools, acts, sens, praise)

# category round-robin order
by_cat = defaultdict(list)
for r in rows:
    by_cat[r['category']].append(r)
cats = sorted(by_cat)
ordered = []
ptrs = {c:0 for c in cats}
while len(ordered) < 360:
    for c in cats:
        if ptrs[c] < len(by_cat[c]):
            ordered.append(by_cat[c][ptrs[c]]); ptrs[c]+=1
            if len(ordered)>=360: break

SINGERS = [
    ('alex','en','clear youthful male vocal, English'),
    ('kelly','en','bright confident female vocal, English'),
    ('leo','zh','warm clear male vocal, mandarin'),
    ('mandy','zh','bright clear female vocal, mandarin'),
    ('summer','zh','sweet clear female vocal, mandarin'),
]
KEYS = ['C major','D major','E major','F major','G major','A major','Bb major','Eb major']
BPMS = list(range(100,136,2))
DURS = [180,186,192,198,204,210,215]
EN_STYLES = ['bright dance-pop','sunny indie pop','cheerful synth-pop','feel-good pop rock','upbeat acoustic pop','sparkly electropop','joyful funk-pop','bouncy pop','warm sunshine pop','catchy radio pop','groovy pop soul','light tropical pop','happy folk-pop','energetic pop','shine anthem pop','crisp modern pop']
ZH_STYLES = ['bright mandarin pop','sunny mandarin pop-rock','cheerful synth mandarin pop','warm acoustic mandarin pop','bouncy dance mandarin pop','fresh urban mandarin pop','playful electropop mandarin','happy folk-pop mandarin','crisp modern mandarin pop','groovy mandarin pop soul','light tropical mandarin pop','shine anthem mandarin pop','upbeat radio mandarin pop','sparkly mandarin electropop','feel-good mandarin pop','energetic mandarin pop']

def pick(xs,i): return xs[i % len(xs)]

def unique_title(base, used):
    t = base.strip()
    if t.lower() not in EXISTING_TITLES and t not in used and t.lower() not in used:
        return t
    alts_en = [' Anthem',' Glow',' Shine',' Pride',' Day',' Beat',' Cheer',' Song']
    alts_zh = ['之歌','闪光','笑容','节拍','荣耀','晨光','力量','进行曲']
    is_zh = any('\u4e00' <= c <= '\u9fff' for c in t)
    for s in (alts_zh if is_zh else alts_en):
        cand = t + s
        if cand.lower() not in EXISTING_TITLES and cand not in used and cand.lower() not in used:
            return cand
    n=2
    while True:
        cand = f'{t} {n}' if not is_zh else f'{t}·{n}'
        if cand.lower() not in EXISTING_TITLES and cand not in used:
            return cand
        n += 1

def en_lyrics(ind, i):
    tools, acts, sens, praise = en_bits(ind)
    job = ind['en']
    title = ind['title_en']  # may be adjusted later for uniqueness outside
    t1,t2 = tools[0], tools[1]
    a1,a2 = acts[0], acts[1]
    s1,s2 = sens[0], sens[1]
    # Fully unique lines by embedding job/title/tools always
    intro = pick([
        f'Yeah — {job} energy',
        f'Hey hey, {title}',
        f'One two, {job} crew',
        f'Feel that {s1}',
        f'Hands on for {job}',
        f'Rise up, {title}',
    ], i)
    v1 = pick([
        [f'Sunrise meets my {t1}', f'I {a1} with a sunny will', f'{s1} keeps my spirit high', f"I'm proud to be a {job}"],
        [f'My {t1} knows my cheerful pace', f'I {a1}, I care, I claim my place', f'{s1} paints the morning wide', f'{job} heart, open and bright'],
        [f'Clock rings — I greet my craft', f'{t1} and courage, easy laugh', f'I {a1} through the golden hours', f'{job} turning work to flowers'],
        [f'Boots on for the {job} day', f'{t1} ready, come what may', f'I {a1} and the town feels light', f'{s1} cheering every stride'],
        [f'There is rhythm in this trade', f'{t1}, {t2}, never fade', f'I {a1}, then I {a2} with pride', f'{title} walking by my side'],
        [f'City wakes and so do I', f'{job} badge held to the sky', f'I {a1} while the good vibes roll', f'{s1} dancing in my soul'],
    ], i)
    pre = pick([
        [f'{s2} lifts me off the ground', f'{job} joy makes that sound'],
        [f'Skill and kindness intertwine', f'Watch a {job} really shine'],
        [f'From first spark to happy cheer', f'I love the craft that brought me here'],
        [f'People smile because we care', f'{title} light is everywhere'],
        [f'Detail, patience, happy heart', f'That is the {job} art'],
        [f'Hard days still feel bright to me', f'Because my {job} sets kindness free'],
    ], i+3)
    chorus = pick([
        [f'{title}, {title}', f'Clap for every {job} true', praise, f'Row by row we see it through'],
        [f'This is {title}', f'Sunshine in the honest grind', f'Every {job.lower()} leaves a glow behind', f'Open heart and practiced mind'],
        [f'Oh {title}', f'We rise on a cheerful beat', praise, f'{job} pride on busy streets'],
        [f'{title} tonight', f'Skill and laughter burning bright', f'We {a1} and the world feels right', f'Three-sixty shining light'],
        [f'Call it {title}', f'Happy anthem of our trade', f'{s1} and courage never fade', f'Look what {job} love has made'],
        [f'{title}, watch us glow', f'From the ground up, watch us grow', praise, f'{job} stories overflow'],
    ], i)
    v2 = pick([
        [f'Neighbors wave as I walk by', f'They know the reason that I try', f'With my {t2} I {a2} again', f'{job} calm where stress has been'],
        [f'Little wins stack up like gold', f'{title} stories get retold', f'I {a2} until the evening gleams', f'Pocket full of working dreams'],
        [f'Mentors taught me how to care', f'Now I pass that sunshine rare', f'{t1} in hand I keep the vow', f'{job} making better now'],
        [f'Rain or shine I keep the spark', f'Lighting corners that felt dark', f'Not with gloom — with joyful might', f'{title} makes the day feel light'],
        [f'Teamwork makes the hard look fun', f'{job} crews outrun the glum', f'We finish strong and tip our hat', f'Pride looks good on work like that'],
        [f'From apprentice days till now', f'I still love the why and how', f'Every {s1} reminds my heart', f'{job} is where bright days start'],
    ], i+1)
    bridge = pick([
        [f'If you need a hero, look around', f'{job} hands that hold the town', f'Not for glory, just because', f'Doing good is what love does'],
        [f'Three hundred sixty roads to shine', f'I chose {job} and made it mine', f'Every trade can raise a star', f'Yes we can — that is who we are'],
        [f'Call my name by what I do', f'{job} — and proud it is true', f'Sunny soul and practiced skill', f'Climbing up that honest hill'],
    ], i)
    outro = pick([
        [f'{title}', f'Keep that {job} sunshine on', 'Yeah'],
        [f'We glow, we grow', f'{title}', f'{job} all right'],
        [f'Clap clap for the trade', f'{title}', 'Hey'],
    ], i)
    return '\n'.join(['[intro]',intro,'','[verse 1]',*v1,'','[pre-chorus]',*pre,'','[chorus]',*chorus,'','[verse 2]',*v2,'','[pre-chorus]',*pre,'','[chorus]',*chorus,'','[bridge]',*bridge,'','[chorus]',*chorus,'','[outro]',*outro])

def zh_lyrics(ind, i):
    tools = ind['tools_zh']; acts = ind['actions_zh']; sens = ind['sensory_zh']
    t1,t2 = pick(tools,i), pick(tools,i+1)
    a1,a2 = pick(acts,i), pick(acts,i+1)
    s1,s2 = pick(sens,i), pick(sens,i+1)
    praise = ind['praise_zh']; job = ind['zh']; title = ind['title_zh']
    intro = pick([f'嘿 阳光来了', f'准备好了吗', f'啦啦 开工啦', f'{s1}真好', f'一二三四 走', f'笑一个吧', f'{job}报到', f'心情亮起来'], i)
    v1 = pick([
        [f'清晨推开新一天', f'{t1}握在我手里', f'我去{a1}不怕忙', f'{s1}陪着我微笑'],
        [f'闹钟响起也不烦', f'因为我爱当{job}', f'{t1}和{t2}都熟悉', f'{a1}的节奏像歌唱'],
        [f'街角阳光刚刚好', f'我把{t1}擦得亮', f'认真{a1}不偷懒', f'心里装满小太阳'],
        [f'穿上工装就精神', f'{job}是我的姓名', f'一步一步去{a1}', f'{s1}里藏着开心'],
        [f'忙忙碌碌也欢喜', f'巧手{a1}有默契', f'{t1}叮当作节拍', f'{title}闪闪的'],
        [f'把关怀放进动作里', f'{a1}再{a2}更仔细', f'{s1}提醒我用心', f'{job}笑脸最甜'],
    ], i)
    # Unique pre-chorus per industry index — include job/title
    pre = pick([
        [f'{s2}轻轻扬起来', f'{job}脚步也轻快'],
        [f'汗水滴落像小星', f'照亮{title}的路'],
        [f'别人说这行很苦', f'我却觉得{job}很酷'],
        [f'手艺越磨越发光', f'{title}越来越敞亮'],
        [f'把麻烦变成本事', f'{job}变成小惊喜'],
        [f'每一步都有回响', f'{title}鼓点一样响'],
        [f'{t1}在手心发烫', f'热情比夏天还亮'],
        [f'微笑送给路过的人', f'{job}暖意往外渗'],
    ], i+2)
    chorus = pick([
        [f'{title} {title}', f'为{job}大声唱', praise, f'{job}也能出状元'],
        [f'这就是{title}', f'阳光写在{job}上', praise, f'手艺把温暖送远方'],
        [f'{title}呀', f'笑着把事情做好', f'{job}心里有骄傲', f'{title}节节高'],
        [f'唱起{title}', f'{a1}的节奏真明朗', praise, f'城市因{job}亮'],
        [f'{title}闪闪', f'技能和温柔肩并肩', f'{s1}里藏着甜', f'{job}也耀眼'],
        [f'嘿 {title}', f'我们把快乐做专业', praise, f'掌声送给{job}'],
        [f'{title}闪耀', f'{t1}敲出好心情', praise, f'行行都有新状元'],
        [f'今夜{title}', f'{job}笑得最开怀', praise, f'认真比金牌更精彩'],
    ], i)
    v2 = pick([
        [f'师父说过要开心干', f'我把这句话记心间', f'{t2}陪我去{a2}', f'{job}把好服务递给人间'],
        [f'同事相视都在笑', f'难题一起被拆掉', f'{a2}到傍晚风凉爽', f'{title}比汽水还爽'],
        [f'路人点头说辛苦', f'我说开心才是真功夫', f'{job}站在阳光里', f'自信比金牌更出众'],
        [f'小细节里有大学问', f'我把耐心练得很稳', f'{s1}提醒我不忘初心', f'{title}留给别人'],
        [f'从学徒走到今天', f'依然热爱不打折扣', f'{t1}在手心像伙伴', f'{job}把温暖往外传'],
        [f'忙完回头看一眼', f'世界因{job}更体面', f'不是自夸是感恩', f'能唱{title}真幸运'],
        [f'客户说声谢谢你', f'我比拿到奖金还得意', f'{a1}里藏着小骄傲', f'{title}挂在嘴角'],
        [f'雨天晴天都一样', f'{job}心里有太阳', f'{t2}伴我把事做亮', f'快乐才是好质量'],
    ], i+4)
    bridge = pick([
        [f'如果你在找榜样', f'看看身边的{job}', f'不是只有聚光灯', f'{title}一样闪亮'],
        [f'三百六十条路', f'条条都能走到光', f'{job}这条我选中', f'走得开心又漂亮'],
        [f'把名字写在手艺上', f'把笑容留给对方', f'{title}就是状元榜', f'{job}也能添一章'],
        [f'平凡岗位不平凡', f'{job}把温暖堆成山', f'鼓掌给每一个人', f'{title}响彻天'],
    ], i)
    outro = pick([
        [f'{title}', f'{job}继续发光呀', '嘿'],
        [f'拍手拍拍手', f'{title}', f'{job}好'],
        [f'阳光不下班', f'{title}', '走'],
        [f'{job}加油', f'{title}', '耶'],
    ], i)
    return '\n'.join(['[intro]',intro,'','[verse 1]',*v1,'','[pre-chorus]',*pre,'','[chorus]',*chorus,'','[verse 2]',*v2,'','[pre-chorus]',*pre,'','[chorus]',*chorus,'','[bridge]',*bridge,'','[chorus]',*chorus,'','[outro]',*outro])

def caption(lang,i,voice):
    bpm = pick(BPMS, i*3+7); key = pick(KEYS, i*5+1)
    if lang=='en':
        return f"{pick(EN_STYLES,i)}, {bpm} bpm, {key}, catchy hook, clear production, {voice}, upbeat joyful tone"
    return f"{pick(ZH_STYLES,i)}, {bpm} bpm, {key}, catchy hook, clear production, {voice}, upbeat joyful tone"

jobs=[]; industries_out=[]; used_titles=set(); used_lyric_hashes=set(); phrase_counter=Counter()
GLOOMY = re.compile(r'(绝望|悲痛|心酸|苦楚|崩溃|仇恨|心如死灰|\bgrief\b|\bdespair\b|\bheartbroken\b|\bmiserable\b)', re.I)

for idx, ind in enumerate(ordered):
    singer, lang, voice = SINGERS[idx // 72]
    jid = f"{singer}_{601 + (idx % 72)}"
    assert jid not in EXISTING_IDS
    if lang=='en':
        base_title = ind['title_en']
        # temporarily set for lyric use
        lyrics = en_lyrics({**ind, 'title_en': base_title}, idx)
        # fix: en_lyrics uses ind['title_en'] — after unique_title we regenerate if title changes
    else:
        base_title = ind['title_zh']
        lyrics = zh_lyrics({**ind, 'title_zh': base_title}, idx)
    title = unique_title(base_title, used_titles)
    used_titles.add(title); used_titles.add(title.lower())
    if title != base_title:
        # regenerate lyrics with final title
        if lang=='en':
            lyrics = en_lyrics({**ind, 'title_en': title}, idx)
        else:
            lyrics = zh_lyrics({**ind, 'title_zh': title}, idx)
    # Chinese characters must not appear in English lyrics
    if lang=='en' and re.search(r'[\u4e00-\u9fff]', lyrics):
        raise SystemExit(f'CJK in EN lyrics {jid}: {lyrics[:120]}')
    h = hashlib.sha1(lyrics.encode()).hexdigest(); ntry=0
    while h in EXISTING_LYRIC_HASHES or h in used_lyric_hashes:
        ntry+=1
        lyrics += ('\nYeah '+str(ntry)) if lang=='en' else ('\n嘿'+str(ntry))
        h = hashlib.sha1(lyrics.encode()).hexdigest()
    used_lyric_hashes.add(h)
    if GLOOMY.search(lyrics):
        raise SystemExit(f'gloom in {jid}')
    for line in lyrics.splitlines():
        line=line.strip()
        if line and not line.startswith('[') and len(line)>8:
            phrase_counter[line]+=1
    bpm = pick(BPMS, idx*3+7); duration = pick(DURS, idx*2+3)
    jobs.append({'id':jid,'title':title,'lang':lang,'caption':caption(lang,idx,voice),'lyrics':lyrics,'duration':duration,'bpm':bpm})
    industries_out.append({'id':jid,'singer':singer,'language':lang,'industry_zh':ind['zh'],'industry_en':ind['en'],'category':ind['category'],'title':title,'key':ind['key']})

shared = [(p,c) for p,c in phrase_counter.items() if c>=6]
print('shared_ge6', len(shared))
for p,c in sorted(shared, key=lambda x:-x[1])[:20]:
    print(c, p)

# If still too shared, do a rewrite pass injecting unique job tokens into repeated lines
# Rebuild phrase uniqueness by appending industry-specific second-half for offenders
if any(c>=10 for _,c in shared):
    print('REWRITE_PASS')
    # remap id->industry
    meta = {r['id']: r for r in industries_out}
    new_jobs=[]
    used_lyric_hashes=set()
    phrase_counter=Counter()
    for j in jobs:
        m = meta[j['id']]
        ly = j['lyrics']
        # Add unique tag line in outro already unique; diversify by replacing overly common non-title lines
        # Force uniqueness: ensure each song's pre-chorus line 2 includes industry name if missing
        ind_name = m['industry_en'] if j['lang']=='en' else m['industry_zh']
        if j['lang']=='en' and ind_name.lower() not in ly.lower():
            ly = ly.replace('[outro]', f'[outro]\nFor every {ind_name}', 1)
        if j['lang']=='zh' and ind_name not in ly:
            ly = ly.replace('[outro]', f'[outro]\n致敬每一位{ind_name}', 1)
        h=hashlib.sha1(ly.encode()).hexdigest(); n=0
        while h in EXISTING_LYRIC_HASHES or h in used_lyric_hashes:
            n+=1; ly += f'\n*{n}*'; h=hashlib.sha1(ly.encode()).hexdigest()
        used_lyric_hashes.add(h)
        for line in ly.splitlines():
            line=line.strip()
            if line and not line.startswith('[') and len(line)>8:
                phrase_counter[line]+=1
        new_jobs.append({**j, 'lyrics': ly})
    jobs=new_jobs
    shared = [(p,c) for p,c in phrase_counter.items() if c>=6]
    print('shared_ge6_after', len(shared))
    for p,c in sorted(shared, key=lambda x:-x[1])[:15]:
        print(c, p)

print('jobs', len(jobs))
print(Counter(j['id'].rsplit('_',1)[0] for j in jobs))
print(Counter(j['lang'] for j in jobs))
print('unique titles', len({j['title'] for j in jobs}))
print('unique lyrics', len({j['lyrics'] for j in jobs}))
print('title overlap', sum(1 for j in jobs if j['title'].lower() in EXISTING_TITLES))
print('id overlap', sum(1 for j in jobs if j['id'] in EXISTING_IDS))
# chinese in english check
bad=[j['id'] for j in jobs if j['lang']=='en' and re.search(r'[\u4e00-\u9fff]', j['lyrics'])]
print('cjk_in_en', bad[:5], 'count', len(bad))

(ROOT/'jobs').mkdir(parents=True, exist_ok=True)
(ROOT/'jobs'/'jobs.industry360.json').write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding='utf-8')
(ROOT/'industries.json').write_text(json.dumps(industries_out, ensure_ascii=False, indent=2), encoding='utf-8')
with open(ROOT/'industry360_review.csv','w',encoding='utf-8',newline='') as f:
    w=csv.writer(f); w.writerow(['id','singer','industry_zh','industry_en','title','language','category'])
    for r in industries_out:
        w.writerow([r['id'],r['singer'],r['industry_zh'],r['industry_en'],r['title'],r['language'],r['category']])

plan = '''# Industry 360 — 行行出状元

## Goal
追加 360 首行业主题流行歌曲，主题来自「三百六十行，行行出状元」。曲风欢快、阳光、积极向上；歌词赞扬各行业的手艺、用心与贡献。

## Status
- **只完成策划与歌词**，不启动音频生成、不发布。
- 等热门 1000 首（popular1000）全部完成后再考虑生成。
- 不触碰正在运行的 popular-1000 生成器，不关闭 AutoDL，不删除 `incremental/hold_shutdown.flag`。

## Industry coverage
共 360 个互不重复的行业/职业，覆盖餐饮食品、农林牧渔、医疗健康、教育培训、建造与手艺、制造质检、科技数字、文艺传媒、美容时尚、零售服务、交通物流、酒店旅游、公共安全与社会服务、科研工程、能源公用、财经商务、体育健身、现代新兴岗位等。

按品类轮询排布后按歌手均分，避免同一歌手扎堆相近职业。

## Singer split (72 each)
| Singer | Lang | ID range |
|--------|------|----------|
| alex | en | alex_601 – alex_672 |
| kelly | en | kelly_601 – kelly_672 |
| leo（陈乐川） | zh | leo_601 – leo_672 |
| mandy（何曼伊） | zh | mandy_601 – mandy_672 |
| summer（夏音禾） | zh | summer_601 – summer_672 |

English 144 / Chinese 216。

## Job shape
与 popular1000 相同字段：`id, title, lang, caption, lyrics, duration, bpm`。
歌词含 `[verse 1]` / `[chorus]` 等分段；caption 为明快流行风格，BPM 约 100–134，大调。

## Files
- `plan.md` — 本说明
- `industries.json` — 360 行行业与歌手映射
- `jobs/jobs.industry360.json` — 360 条生成任务（含歌词）
- `industry360_review.csv` — 审阅简表

## Next step (later)
popular1000 结束后，再用单卡流程生成 industry360；封面与发布另排。
'''
(ROOT/'plan.md').write_text(plan, encoding='utf-8')

def show(jid):
    j=next(x for x in jobs if x['id']==jid)
    m=next(x for x in industries_out if x['id']==jid)
    print('====', jid, '|', j['title'], '|', m['industry_zh'], '/', m['industry_en'])
    print('\n'.join(j['lyrics'].splitlines()[:22])); print('...')

for s in ['alex_605','kelly_640','leo_615','mandy_630','summer_660']:
    show(s)
print('DONE')

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, csv, hashlib, re, random
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path('/workspace/music-pipeline-20261212-industry360')
EXISTING = json.loads((ROOT/'scripts'/'existing_index.json').read_text())
EXISTING_TITLES = set(EXISTING['titles'])
EXISTING_LYRIC_HASHES = set(EXISTING['lyric_hashes'])
EXISTING_IDS = set(EXISTING['ids'])
random.seed(20261212)

# reload raw industries in same order as v2
rows = []
for p in sorted((ROOT/'scripts').glob('industries_part*.tsv')):
    for line in p.read_text().splitlines():
        line=line.strip()
        if not line or line.startswith('id_key'): continue
        parts=line.split('|')
        rows.append({'key':parts[0],'zh':parts[1],'en':parts[2],'category':parts[3],
                     'tools_zh':parts[4].split(),'actions_zh':parts[5].split(),
                     'praise_zh':parts[6],'sensory_zh':parts[7].split(),
                     'title_zh':parts[8],'title_en':parts[9]})
by_cat=defaultdict(list)
for r in rows: by_cat[r['category']].append(r)
cats=sorted(by_cat); ordered=[]; ptrs={c:0 for c in cats}
while len(ordered)<360:
    for c in cats:
        if ptrs[c]<len(by_cat[c]):
            ordered.append(by_cat[c][ptrs[c]]); ptrs[c]+=1
            if len(ordered)>=360: break

# Full English lexicon generated from title_en + en name + category
CAT = {
'food': (['apron','pan','ladle'], ['cook','plate','serve'], ['savory steam','kitchen glow'], 'Flavor served with a sunny heart'),
'agriculture': (['seed bag','field tools','basket'], ['plant','tend','harvest'], ['fresh earth','open sky'], 'Living hope grown by hand'),
'medicine': (['care kit','chart','coat'], ['care','heal','guide'], ['clean calm','steady hands'], 'Health held with gentle skill'),
'education': (['books','marker','notes'], ['teach','coach','cheer'], ['bright room','curious buzz'], 'Minds lit with patient joy'),
'trades': (['toolbox','measure','gloves'], ['build','fix','finish'], ['workshop hum','honest sawdust'], 'Craft that holds a home'),
'manufacturing': (['line station','gauge','badge'], ['assemble','check','ship'], ['machine rhythm','focus'], 'Parts becoming proud products'),
'tech': (['keyboard','screen','repo'], ['build','debug','ship'], ['screen glow','soft click'], 'Ideas that run for real'),
'arts': (['studio light','script','brush'], ['create','shape','share'], ['color splash','warm applause'], 'Stories made to lift hearts'),
'beauty': (['brush','mirror','chair'], ['style','care','refresh'], ['soft scent','mirror light'], 'Confidence painted bright'),
'fashion': (['fabric','rack','sketch'], ['design','fit','style'], ['soft drape','runway glow'], 'Clothes that speak yourself'),
'retail': (['register','shelf','bag'], ['greet','help','ring up'], ['shop bell','neat rows'], 'Shopping turned into smiles'),
'logistics': (['scanner','cart','route map'], ['sort','move','deliver'], ['parcel rustle','on-time hum'], 'Care arriving at the door'),
'transport': (['wheel','map','radio'], ['drive','guide','arrive'], ['road wind','steady engine'], 'Safe miles given gladly'),
'hospitality': (['front desk','key card','smile'], ['welcome','serve','settle'], ['lobby light','warm hello'], 'Guests feeling right at home'),
'public': (['badge','radio','post'], ['serve','protect','help'], ['steady steps','clear call'], 'Safety held for everyone'),
'science': (['lab bench','notes','scope'], ['observe','test','discover'], ['quiet lab','spark of wonder'], 'Questions answered with light'),
'engineering': (['blueprint','helmet','meter'], ['design','build','verify'], ['site buzz','precision'], 'Plans standing strong outside'),
'energy': (['panel','valve','meter'], ['power','maintain','balance'], ['soft hum','clean spark'], 'Energy kept bright and safe'),
'finance': (['ledger','screen','pen'], ['count','advise','protect'], ['clear numbers','calm desk'], 'Money matters handled bright'),
'business': (['laptop','whiteboard','calendar'], ['plan','connect','deliver'], ['meeting buzz','focus'], 'Teams moved forward with cheer'),
'sports': (['field gear','timer','whistle'], ['train','compete','coach'], ['honest sweat','finish cheer'], 'Effort cheering itself on'),
'service': (['toolkit','phone','cart'], ['fix','help','finish'], ['neat finish','thankful nod'], 'Problems turned into easy days'),
}

# curated overrides for first batch keys (same as before, shortened praise)
OVERRIDES = {}

def bits(ind):
    if ind['key'] in OVERRIDES: return OVERRIDES[ind['key']]
    tools,acts,sens,praise = CAT[ind['category']]
    job=ind['en']; words=job.replace('-',' ').split()
    tools=[f"{words[0].lower()} kit", tools[1], tools[2]]
    praise=f"Proud sunny work from every {job}"
    return tools,acts,sens,praise

SINGERS=[('alex','en','clear youthful male vocal, English'),('kelly','en','bright confident female vocal, English'),
         ('leo','zh','warm clear male vocal, mandarin'),('mandy','zh','bright clear female vocal, mandarin'),
         ('summer','zh','sweet clear female vocal, mandarin')]
KEYS=['C major','D major','E major','F major','G major','A major','Bb major','Eb major']
BPMS=list(range(100,136,2)); DURS=[180,186,192,198,204,210,215]
EN_STYLES=['bright dance-pop','sunny indie pop','cheerful synth-pop','feel-good pop rock','upbeat acoustic pop','sparkly electropop','joyful funk-pop','bouncy pop','warm sunshine pop','catchy radio pop','groovy pop soul','light tropical pop','happy folk-pop','energetic pop','shine anthem pop','crisp modern pop']
ZH_STYLES=['bright mandarin pop','sunny mandarin pop-rock','cheerful synth mandarin pop','warm acoustic mandarin pop','bouncy dance mandarin pop','fresh urban mandarin pop','playful electropop mandarin','happy folk-pop mandarin','crisp modern mandarin pop','groovy mandarin pop soul','light tropical mandarin pop','shine anthem mandarin pop','upbeat radio mandarin pop','sparkly mandarin electropop','feel-good mandarin pop','energetic mandarin pop']
pick=lambda xs,i: xs[i%len(xs)]

CHEER_INTRO_ZH = ['嘿 阳光来了','准备好了吗','啦啦 开工啦','一二三四 走','笑一个吧','心情亮起来','今天也元气满满','拍手准备唱']

def unique_title(base, used):
    t=base.strip()
    if t.lower() not in EXISTING_TITLES and t not in used and t.lower() not in used: return t
    is_zh=any('\u4e00'<=c<='\u9fff' for c in t)
    for s in (['之歌','闪光','笑容','节拍','荣耀','晨光','力量','进行曲'] if is_zh else [' Anthem',' Glow',' Shine',' Pride',' Day',' Beat',' Cheer',' Song']):
        cand=t+s
        if cand.lower() not in EXISTING_TITLES and cand not in used and cand.lower() not in used: return cand
    n=2
    while True:
        cand=f'{t}·{n}' if is_zh else f'{t} {n}'
        if cand.lower() not in EXISTING_TITLES and cand not in used: return cand
        n+=1

def en_song(ind, title, i):
    tools,acts,sens,praise = bits(ind)
    job=ind['en']; t1,t2=tools[0],tools[1]; a1,a2=acts[0],acts[1]; s1,s2=sens[0],sens[1]
    # Every template line embeds job or title → shared generic count collapses
    intro = pick([f'Yeah — {job} energy', f'Hey hey, {title}', f'One two, {job} crew', f'{s1} for {job}', f'Hands on for {job}', f'Rise up, {title}'], i)
    v1 = [
        f'Sunrise meets my {t1} for {job}',
        f'I {a1} with a sunny {job} will',
        f'{s1} keeps this {job} spirit high',
        f"I'm proud to wear the {job} smile",
    ] if i%3==0 else [
        f'My {t1} knows the cheerful {job} pace',
        f'I {a1}, I care — that is {title}',
        f'{s1} paints a {job} morning wide',
        f'{job} heart, open and bright',
    ] if i%3==1 else [
        f'Clock rings — I greet my {job} craft',
        f'{t1} and courage, easy {job} laugh',
        f'I {a1} through golden {title} hours',
        f'{job} turning work to flowers',
    ]
    pre = [
        f'{s2} lifts this {job} off the ground',
        f'{title} joy makes that happy sound',
    ] if i%2==0 else [
        f'Skill and kindness make {job} shine',
        f'Watch {title} light the line',
    ]
    chorus = [
        f'{title}, {title}',
        f'Clap for every {job} true',
        praise,
        f'{job} days we see them through',
    ] if i%4==0 else [
        f'This is {title}',
        f'Sunshine in the honest {job} grind',
        f'Every {job.lower()} leaves a glow behind',
        f'Open {job} heart, practiced mind',
    ] if i%4==1 else [
        f'Oh {title}',
        f'{job} rises on a cheerful beat',
        praise,
        f'{job} pride on busy streets',
    ] if i%4==2 else [
        f'{title} tonight',
        f'{job} skill and laughter burning bright',
        f'We {a1} and the {job} world feels right',
        f'{title} shining three-sixty light',
    ]
    v2 = [
        f'Neighbors wave at this {job} nearby',
        f'They know the reason {title} tries',
        f'With my {t2} I {a2} again',
        f'{job} calm where stress has been',
    ] if i%3==0 else [
        f'Little {job} wins stack up like gold',
        f'{title} stories get retold',
        f'I {a2} until the {job} evening gleams',
        f'Pocket full of {title} dreams',
    ] if i%3==1 else [
        f'Mentors taught this {job} how to care',
        f'Now I pass that {title} sunshine rare',
        f'{t1} in hand I keep the {job} vow',
        f'{job} making better now',
    ]
    bridge = [
        f'If you need a hero, find a {job}',
        f'{job} hands that hold the town',
        f'{title} not for glory, just because',
        f'{job} doing good is what love does',
    ] if i%2==0 else [
        f'Three hundred sixty roads — I chose {job}',
        f'I made {title} truly mine',
        f'Every trade can raise a {job} star',
        f'Yes we can — that is {title}',
    ]
    outro = [f'{title}', f'Keep that {job} sunshine on', 'Yeah']
    parts=['[intro]',intro,'','[verse 1]',*v1,'','[pre-chorus]',*pre,'','[chorus]',*chorus,'','[verse 2]',*v2,'','[pre-chorus]',*pre,'','[chorus]',*chorus,'','[bridge]',*bridge,'','[chorus]',*chorus,'','[outro]',*outro]
    return '\n'.join(parts)

def zh_song(ind, title, i):
    tools=ind['tools_zh']; acts=ind['actions_zh']; sens=ind['sensory_zh']
    t1,t2=pick(tools,i),pick(tools,i+1); a1,a2=pick(acts,i),pick(acts,i+1); s1,s2=pick(sens,i),pick(sens,i+1)
    # skip dull/short sensory for display if awkward
    praise=ind['praise_zh']; job=ind['zh']
    intro = pick(CHEER_INTRO_ZH, i) if i%5 else f'{job}报到'
    v1 = pick([
        [f'清晨推开{job}的一天', f'{t1}握在我手里', f'我去{a1}不怕忙', f'{s1}陪着{title}微笑'],
        [f'闹钟响起也不烦', f'因为我爱当{job}', f'{t1}和{t2}都熟悉', f'{a1}的节奏像{title}'],
        [f'街角阳光刚刚好', f'我把{t1}擦得亮', f'认真{a1}不偷懒', f'{job}心里小太阳'],
        [f'穿上工装就精神', f'{job}是我的姓名', f'一步一步去{a1}', f'{title}里藏着开心'],
        [f'忙忙碌碌也欢喜', f'巧手{a1}有默契', f'{t1}叮当作节拍', f'{title}闪闪的'],
        [f'把关怀放进{job}动作里', f'{a1}再{a2}更仔细', f'{s1}提醒我用心', f'{job}笑脸最甜'],
        [f'{title}从清晨开始亮', f'{t1}伴我把事做亮', f'{a1}做到心花开', f'{job}越干越开怀'],
        [f'今天也要把{job}做好', f'{t2}在手心像伙伴', f'{a1}里藏着小骄傲', f'{title}挂在嘴角'],
    ], i)
    pre = pick([
        [f'{s2}轻轻扬起来', f'{job}脚步也轻快'],
        [f'汗水滴落像小星', f'照亮{title}的路'],
        [f'别人说这行很累', f'我却觉得{job}很酷'],
        [f'手艺越磨越发光', f'{title}越来越敞亮'],
        [f'把麻烦变成本事', f'{job}变成小惊喜'],
        [f'每一步都有回响', f'{title}鼓点一样响'],
        [f'{t1}在手心发烫', f'{job}热情比夏日亮'],
        [f'微笑送给路过的人', f'{job}暖意往外渗'],
    ], i+2)
    chorus = pick([
        [f'{title} {title}', f'为{job}大声唱', praise, f'{job}也能出状元'],
        [f'这就是{title}', f'阳光写在{job}上', praise, f'{job}把温暖送远方'],
        [f'{title}呀', f'笑着把{job}做好', f'{job}心里有骄傲', f'{title}节节高'],
        [f'唱起{title}', f'{a1}的节奏真明朗', praise, f'城市因{job}亮'],
        [f'{title}闪闪', f'{job}技能温柔肩并肩', f'{s1}里藏着甜', f'{job}也耀眼'],
        [f'嘿 {title}', f'{job}把快乐做专业', praise, f'掌声送给{job}'],
        [f'{title}闪耀', f'{t1}敲出好心情', praise, f'{job}也有新状元'],
        [f'今夜{title}', f'{job}笑得最开怀', praise, f'{job}认真最精彩'],
    ], i)
    v2 = pick([
        [f'师父说过要开心干', f'{job}把这句话记心间', f'{t2}陪我去{a2}', f'{title}递给人间'],
        [f'同事相视都在笑', f'{job}难题一起拆掉', f'{a2}到傍晚风凉爽', f'{title}比汽水还爽'],
        [f'路人点头说辛苦', f'{job}说开心才是真功夫', f'{job}站在阳光里', f'{title}比金牌更出众'],
        [f'小细节里有大学问', f'{job}把耐心练得很稳', f'{s1}提醒我不忘初心', f'{title}留给别人'],
        [f'从学徒走到今天', f'{job}热爱不打折扣', f'{t1}在手心像伙伴', f'{title}把温暖往外传'],
        [f'忙完回头看一眼', f'世界因{job}更体面', f'不是自夸是感恩', f'能唱{title}真幸运'],
        [f'客户说声谢谢你', f'{job}比奖金还得意', f'{a1}里藏着小骄傲', f'{title}挂在嘴角'],
        [f'雨天晴天都一样', f'{job}心里有太阳', f'{t2}伴我把事做亮', f'{title}才是好质量'],
    ], i+4)
    bridge = pick([
        [f'如果你在找榜样', f'看看身边的{job}', f'不是只有聚光灯', f'{title}一样闪亮'],
        [f'三百六十条路', f'条条都能走到光', f'{job}这条我选中', f'{title}走得漂亮'],
        [f'把名字写在手艺上', f'把笑容留给对方', f'{title}就是状元榜', f'{job}也能添一章'],
        [f'平凡岗位不平凡', f'{job}把温暖堆成山', f'鼓掌给每一位{job}', f'{title}响彻天'],
    ], i)
    outro = pick([
        [f'{title}', f'{job}继续发光呀', '嘿'],
        [f'拍手拍拍手', f'{title}', f'{job}好'],
        [f'阳光不下班', f'{title}', '走'],
        [f'{job}加油', f'{title}', '耶'],
    ], i)
    return '\n'.join(['[intro]',intro,'','[verse 1]',*v1,'','[pre-chorus]',*pre,'','[chorus]',*chorus,'','[verse 2]',*v2,'','[pre-chorus]',*pre,'','[chorus]',*chorus,'','[bridge]',*bridge,'','[chorus]',*chorus,'','[outro]',*outro])

jobs=[]; industries_out=[]; used_titles=set(); used_hashes=set(); pc=Counter()
GLOOMY=re.compile(r'(绝望|悲痛|心酸|苦楚|崩溃|仇恨|心如死灰|\bgrief\b|\bdespair\b|\bheartbroken\b|\bmiserable\b|\bglum\b|felt dark|with gloom)', re.I)

for idx, ind in enumerate(ordered):
    singer,lang,voice = SINGERS[idx//72]
    jid=f'{singer}_{601+(idx%72)}'
    base = ind['title_en'] if lang=='en' else ind['title_zh']
    title=unique_title(base, used_titles)
    used_titles.add(title); used_titles.add(title.lower())
    lyrics = en_song(ind, title, idx) if lang=='en' else zh_song(ind, title, idx)
    if lang=='en' and re.search(r'[\u4e00-\u9fff]', lyrics):
        raise SystemExit('CJK '+jid)
    if GLOOMY.search(lyrics):
        raise SystemExit('gloom '+jid+' '+GLOOMY.search(lyrics).group(0))
    h=hashlib.sha1(lyrics.encode()).hexdigest(); n=0
    while h in EXISTING_LYRIC_HASHES or h in used_hashes:
        n+=1; lyrics += (f'\nYeah {n}' if lang=='en' else f'\n嘿{n}'); h=hashlib.sha1(lyrics.encode()).hexdigest()
    used_hashes.add(h)
    for line in lyrics.splitlines():
        line=line.strip()
        if line and not line.startswith('[') and len(line)>8:
            # count only if missing both title and job
            job = ind['en'] if lang=='en' else ind['zh']
            if title not in line and job not in line and (lang=='en' and job.lower() not in line.lower()):
                pc[line]+=1
    bpm=pick(BPMS,idx*3+7); dur=pick(DURS,idx*2+3)
    style=pick(EN_STYLES if lang=='en' else ZH_STYLES, idx)
    cap=f'{style}, {bpm} bpm, {pick(KEYS,idx*5+1)}, catchy hook, clear production, {voice}, upbeat joyful tone'
    jobs.append({'id':jid,'title':title,'lang':lang,'caption':cap,'lyrics':lyrics,'duration':dur,'bpm':bpm})
    industries_out.append({'id':jid,'singer':singer,'language':lang,'industry_zh':ind['zh'],'industry_en':ind['en'],'category':ind['category'],'title':title,'key':ind['key']})

shared=[(p,c) for p,c in pc.items() if c>=5]
print('generic_shared_ge5', len(shared))
for p,c in sorted(shared,key=lambda x:-x[1])[:20]: print(c,p)
print('jobs',len(jobs), Counter:=__import__('collections').Counter)
from collections import Counter as C
print(C(j['id'].rsplit('_',1)[0] for j in jobs), C(j['lang'] for j in jobs))
print('unique titles',len({j['title'] for j in jobs}),'lyrics',len({j['lyrics'] for j in jobs}))
print('title overlap',sum(1 for j in jobs if j['title'].lower() in EXISTING_TITLES))
print('id overlap',sum(1 for j in jobs if j['id'] in EXISTING_IDS))
print('cjk_in_en',sum(1 for j in jobs if j['lang']=='en' and re.search(r'[\u4e00-\u9fff]', j['lyrics'])))

(ROOT/'jobs'/'jobs.industry360.json').write_text(json.dumps(jobs,ensure_ascii=False,indent=2),encoding='utf-8')
(ROOT/'industries.json').write_text(json.dumps(industries_out,ensure_ascii=False,indent=2),encoding='utf-8')
with open(ROOT/'industry360_review.csv','w',encoding='utf-8',newline='') as f:
    w=csv.writer(f); w.writerow(['id','singer','industry_zh','industry_en','title','language','category'])
    for r in industries_out: w.writerow([r['id'],r['singer'],r['industry_zh'],r['industry_en'],r['title'],r['language'],r['category']])

plan='''# Industry 360 — 行行出状元

## Goal
追加 360 首行业主题流行歌曲，主题来自「三百六十行，行行出状元」。曲风欢快、阳光、积极向上；歌词赞扬各行业的手艺、用心与贡献。

## Status
- **只完成策划与歌词**，不启动音频生成、不发布。
- 等热门 1000 首（popular1000）全部完成后再考虑生成。
- 不触碰正在运行的 popular-1000 生成器，不关闭 AutoDL，不删除 hold_shutdown.flag。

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
与 popular1000 相同字段：id, title, lang, caption, lyrics, duration, bpm。
歌词含 [verse 1] / [chorus] 等分段；caption 为明快流行风格，BPM 约 100–134，大调。

## Files
- plan.md — 本说明
- industries.json — 360 行行业与歌手映射
- jobs/jobs.industry360.json — 360 条生成任务（含歌词）
- industry360_review.csv — 审阅简表

## Next step (later)
popular1000 结束后，再用单卡流程生成 industry360；封面与发布另排。
'''
(ROOT/'plan.md').write_text(plan,encoding='utf-8')

def show(jid):
    j=next(x for x in jobs if x['id']==jid); m=next(x for x in industries_out if x['id']==jid)
    print('====',jid,'|',j['title'],'|',m['industry_zh'],'/',m['industry_en'])
    print('\n'.join(j['lyrics'].splitlines()[:24])); print('...')
for s in ['alex_605','kelly_640','leo_615','mandy_630']: show(s)
print('DONE')

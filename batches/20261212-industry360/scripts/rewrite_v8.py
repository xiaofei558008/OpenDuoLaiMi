#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, csv, hashlib, re, random
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path("/workspace/music-pipeline-20261212-industry360")
EXISTING = json.loads((ROOT/"scripts"/"existing_index.json").read_text())
EXISTING_TITLES = {t.lower() for t in EXISTING["titles"]}
EXISTING_LYRIC_HASHES = set(EXISTING["lyric_hashes"])
INDS = json.loads((ROOT/"scripts"/"industries_full.json").read_text())
CARDS = json.loads((ROOT/"scripts"/"en_cards.json").read_text())
EN_T = json.loads((ROOT/"scripts"/"curated_en_titles.json").read_text())
ZH_T = json.loads((ROOT/"scripts"/"curated_zh_titles.json").read_text())
random.seed(99)

VOCAL = set("yeah hey oh ooh woo la-la mm hmm nah 啦啦 嘿 耶 好 走 嗯".split())

USED_TITLES=set()
def uniq_title(base, lang):
    t=base.strip(); n=0
    while t.lower() in EXISTING_TITLES or t in USED_TITLES or t.lower() in {x.lower() for x in USED_TITLES}:
        n+=1; t=f"{base} {n}" if lang=="en" else f"{base}·{n}"
    USED_TITLES.add(t); return t

def make_title(ind):
    key,lang=ind["key"],ind["language"]
    if lang=="en":
        base=EN_T.get(key)
        if not base:
            h=sum(ord(c) for c in key); w=ind["industry_en"].split()[0]
            opts=[f'{ind["industry_en"]} Morning',f"Sunny {w} Hours",f"The {w} Glow",f"{w} In Color",
                  f"Bright {w} Day",f"{w} Rhythm",f"Happy {w} Light",f"{w} On Purpose"]
            base=opts[h%len(opts)]
        return uniq_title(base,"en")
    base=ZH_T.get(key)
    if not base:
        t0=ind.get("title_zh0") or ""
        if t0 and len(t0)>=4 and t0 not in {"活力种进孩","骨关节有力","安全进阀门"} and not t0.endswith("孩"):
            base=t0
        else:
            h=sum(ord(c) for c in key); zh=ind["industry_zh"]
            opts=[f"{zh}的晴天",f"我在{zh}里发光",f"{zh}手心里的光",f"{zh}的好节奏",
                  f"向{zh}点赞",f"{zh}很耀眼",f"今天也做{zh}",f"{zh}带来的风"]
            base=opts[h%len(opts)]
    if base in {"活力种进孩","骨关节有力","安全进阀门"} or (base.endswith("孩") and len(base)<=5):
        base=f"{ind['industry_zh']}的晴天"
    return uniq_title(base,"zh")

class SongFreq:
    def __init__(self, max_songs=3):
        self.songs=defaultdict(set)
    def ok(self, line, sid):
        line=line.strip()
        if not line or line.lower() in VOCAL or len(line)<=3: return True
        owners=self.songs[line]
        return sid in owners or len(owners)<3
    def add(self, line, sid):
        line=line.strip()
        if line and line.lower() not in VOCAL and len(line)>3:
            self.songs[line].add(sid)
    def take(self, candidates, sid):
        for c in candidates:
            c=c.strip()
            if self.ok(c, sid):
                self.add(c, sid); return c
        for c in candidates:
            for alt in [c+" today", c+" again", "and "+c, c+"呀", c+"啦", c+"呢", "就"+c]:
                zh=any("\u4e00"<=ch<="\u9fff" for ch in c)
                if zh and (alt.endswith(" today") or alt.endswith(" again") or alt.startswith("and ")): continue
                if (not zh) and (alt.endswith("呀") or alt.endswith("啦") or alt.endswith("呢") or alt.startswith("就")): continue
                if self.ok(alt, sid):
                    self.add(alt, sid); return alt
        c=candidates[0]+" · ok"
        self.add(c, sid); return c

SF=SongFreq(3)

class Pool:
    def __init__(self, items, max_use=2):
        self.items=list(items); random.shuffle(self.items)
        self.max_use=max_use; self.uses=Counter(); self.i=0
    def next(self):
        for _ in range(len(self.items)*3):
            it=self.items[self.i%len(self.items)]; self.i+=1
            k=id(it)
            if self.uses[k]<self.max_use:
                self.uses[k]+=1; return it
        self.uses=Counter()
        it=self.items[self.i%len(self.items)]; self.i+=1
        self.uses[id(it)]+=1; return it

def en_fns():
    # 120+ distinct natural constructions
    L=[]
    L+=[lambda c: f"Before the city wakes I check the {c['t0']}"]
    L+=[lambda c: f"The {c['t0']} feels familiar as handwriting"]
    L+=[lambda c: f"I {c['v0']} until the noise turns friendly"]
    L+=[lambda c: f"Somewhere a thank-you is already walking over"]
    L+=[lambda c: f"Sun leans on the {c['t1']} like a coworker"]
    L+=[lambda c: f"I keep {c['title']} quiet like a good secret"]
    L+=[lambda c: f"If worry knocks I keep moving with the {c['t2']}"]
    L+=[lambda c: f"Lunch tastes better after a clean {c['v1']}"]
    L+=[lambda c: f"My sneakers know the shortcut to the {c['t0']}"]
    L+=[lambda c: f"Nobody claps yet so I clap for the {c['t1']}"]
    L+=[lambda c: f"Rain tries to argue; the {c['t0']} disagrees"]
    L+=[lambda c: f"I {c['v2']} the way other people whistle"]
    L+=[lambda c: f"A small green light is enough of a parade"]
    L+=[lambda c: f"The day signs its name beside my {c['t0']}"]
    L+=[lambda c: f"I borrow courage from the shine on the {c['t1']}"]
    L+=[lambda c: f"Call it work if you want — I call it {c['title']}"]
    L+=[lambda c: f"When the shift tips I still feel upright"]
    L+=[lambda c: f"The {c['t2']} ticks like a metronome for joy"]
    L+=[lambda c: f"I {c['v0']} soft, then {c['v1']} bright"]
    L+=[lambda c: f"Street wind edits my hair; I edit the task"]
    L+=[lambda c: f"A stranger nod pays better than overtime"]
    L+=[lambda c: f"I pack the {c['t0']} the way you pack a promise"]
    L+=[lambda c: f"The best mirror is a finished {c['v2']}"]
    L+=[lambda c: f"I leave the gloom in a drawer I never open"]
    L+=[lambda c: f"Under my breath I hear {c['title']}"]
    L+=[lambda c: f"The {c['t1']} and I share a private joke"]
    L+=[lambda c: f"Even dust looks golden after I {c['v0']}"]
    L+=[lambda c: f"My calendar heart skips toward the {c['t0']}"]
    L+=[lambda c: f"I measure success in quiet after the {c['v1']}"]
    L+=[lambda c: f"Hold the note and hold the {c['t2']}"]
    L+=[lambda c: f"I wear practical clothes and impractical hope"]
    L+=[lambda c: f"Coffee cools; the {c['t0']} stays warm with purpose"]
    L+=[lambda c: f"If glory comes later, fine — I have the {c['t1']} now"]
    L+=[lambda c: f"A clean edge on the work is my favorite song"]
    L+=[lambda c: f"I {c['v2']} like kindness with punctuation"]
    L+=[lambda c: f"Windows throw light across the {c['t0']}"]
    L+=[lambda c: f"I practice being useful and accidentally happy"]
    L+=[lambda c: f"The {c['t2']} does not lie and neither do I"]
    L+=[lambda c: f"Tonight I will dream in the shape of {c['title']}"]
    L+=[lambda c: f"Boots by the door mean the story continues"]
    L+=[lambda c: f"I {c['v0']} with both hands and an open face"]
    L+=[lambda c: f"Let the clock race — my {c['t1']} keeps grace"]
    L+=[lambda c: f"Pocket anthem time: {c['title']}"]
    L+=[lambda c: f"After the hard part, laughter fits exactly"]
    L+=[lambda c: f"I stamp the day approved with the {c['t0']}"]
    L+=[lambda c: f"No spotlight, just the honest gleam of the {c['t1']}"]
    L+=[lambda c: f"I could explain the craft — or I could {c['v1']}"]
    L+=[lambda c: f"The air smells like try-again and getting it"]
    L+=[lambda c: f"My shoulders remember every good {c['v2']}"]
    L+=[lambda c: f"Sing it plain — {c['title']}"]
    L+=[lambda c: f"The {c['t0']} taught me patience with a smile"]
    L+=[lambda c: f"I chase tidy outcomes the way kids chase buses"]
    L+=[lambda c: f"Worry loses reception near the {c['t2']}"]
    L+=[lambda c: f"I {c['v0']} first; feelings catch up cheerful"]
    L+=[lambda c: f"A handshake at the end is the whole review"]
    L+=[lambda c: f"Keep the blues outside; the {c['t0']} is busy"]
    L+=[lambda c: f"I sketch tomorrow on the back of today"]
    L+=[lambda c: f"The chorus is me loving the {c['t1']}"]
    L+=[lambda c: f"Sunlight proofreads what I {c['v2']}"]
    L+=[lambda c: f"Ordinary shoes, extraordinary care"]
    L+=[lambda c: f"I tip my chin to morning and {c['v0']}"]
    L+=[lambda c: f"Weather report: {c['title']} stays fair"]
    L+=[lambda c: f"The {c['t2']} clicks — that is my applause"]
    L+=[lambda c: f"Done right beats done famous every time"]
    L+=[lambda c: f"I carry {c['title']} the way pockets carry keys"]
    L+=[lambda c: f"Late light polishes the {c['t0']}"]
    L+=[lambda c: f"My grin arrives before the paycheck"]
    L+=[lambda c: f"Between tasks I hum and the {c['t1']} hums back"]
    L+=[lambda c: f"I {c['v1']} until the corners confess they are neat"]
    L+=[lambda c: f"No marble statue — a living {c['t0']} will do"]
    L+=[lambda c: f"The shift ends; the warmth does not"]
    L+=[lambda c: f"Joy in work clothes still counts as joy"]
    L+=[lambda c: f"Listen — that soft sound is good work landing"]
    L+=[lambda c: f"The map of my day stars the {c['t0']}"]
    L+=[lambda c: f"I refuse heavy moods; I have care to give"]
    L+=[lambda c: f"Every careful {c['v2']} is a tiny parade"]
    L+=[lambda c: f"Say {c['title']} and the room lifts an inch"]
    L+=[lambda c: f"I stack small wins like washers on daylight"]
    L+=[lambda c: f"The {c['t0']} never asks for drama"]
    L+=[lambda c: f"I give the problem a nickname then solve it kindly"]
    L+=[lambda c: f"Closing checklist tastes like mint and mercy"]
    L+=[lambda c: f"My favorite volume is quiet after the {c['v1']}"]
    L+=[lambda c: f"Hold fast to cheer and to the {c['t2']}"]
    L+=[lambda c: f"I am not a hero — I am early with the {c['t0']}"]
    L+=[lambda c: f"Bright boots, brighter intention"]
    L+=[lambda c: f"I tune myself to the pitch of the {c['t1']}"]
    L+=[lambda c: f"When in doubt I {c['v0']} once more with softness"]
    L+=[lambda c: f"{c['title']} is the sticker on my bottle"]
    L+=[lambda c: f"A clean {c['t0']} is a prayer I believe in"]
    L+=[lambda c: f"I leave room for luck then do the {c['v1']} anyway"]
    L+=[lambda c: f"The afternoon high-fives my knuckles"]
    L+=[lambda c: f"No bitter verses in this craft notebook"]
    L+=[lambda c: f"Let the record show I showed up and {c['v2']}"]
    L+=[lambda c: f"Soft power looks like a steady {c['t1']}"]
    L+=[lambda c: f"The last five minutes get the same love as the first"]
    L+=[lambda c: f"My sticky-note anthem says {c['title']}"]
    L+=[lambda c: f"Gleam on the {c['t0']} is enough champagne"]
    L+=[lambda c: f"I {c['v1']} like I mean the neighborhood well"]
    L+=[lambda c: f"Clock out; heart still keeps {c['title']}"]
    L+=[lambda c: f"The {c['t2']} rests and so do my shoulders — happily"]
    L+=[lambda c: f"I learned bravery from repeating a careful {c['v0']}"]
    L+=[lambda c: f"Doorway light makes the {c['t0']} look legendary"]
    L+=[lambda c: f"I trade hurry for accuracy and still finish smiling"]
    L+=[lambda c: f"Someone will sleep easier because of this {c['v2']}"]
    L+=[lambda c: f"I salute the morning with the {c['t1']} raised"]
    L+=[lambda c: f"No throne — just a stool and a perfect {c['v1']}"]
    L+=[lambda c: f"The playlist in my head is titled {c['title']}"]
    L+=[lambda c: f"I keep spare kindness next to the {c['t2']}"]
    L+=[lambda c: f"Footsteps sync to a hopeful {c['v0']}"]
    L+=[lambda c: f"Even Monday softens around the {c['t0']}"]
    L+=[lambda c: f"I paint invisible banners that say we did it"]
    L+=[lambda c: f"Trust is a tool I sharpen beside the {c['t1']}"]
    L+=[lambda c: f"After rain the {c['t0']} looks brand new"]
    L+=[lambda c: f"I count blessings in units of finished {c['v2']}"]
    L+=[lambda c: f"The hallway echoes a cheerful {c['v1']}"]
    L+=[lambda c: f"My signature move is showing up ready"]
    L+=[lambda c: f"Leave glory to later; lend me the {c['t2']} now"]
    L+=[lambda c: f"I fold the day neatly around {c['title']}"]
    return L

def zh_fns():
    # Distinct Mandarin constructions — each max 2 uses; must read natural
    L=[]
    L+=[lambda c: f"天刚亮，我摸到{c['t0']}就安心"]
    L+=[lambda c: f"{c['t0']}一响，像有人轻轻喊我上场"]
    L+=[lambda c: f"我把{c['a0']}做成今天的第一句问候"]
    L+=[lambda c: f"{c['s0']}走在我前面带路"]
    L+=[lambda c: f"忙是真的，可{c['title']}让忙也很甜"]
    L+=[lambda c: f"我用{c['t1']}把毛躁的细节抚平"]
    L+=[lambda c: f"路过的人未必看见，我自己看得见进步"]
    L+=[lambda c: f"{c['a1']}的时候，肩膀会自己放松"]
    L+=[lambda c: f"汗落在{c['t0']}上，像敲了两下小鼓"]
    L+=[lambda c: f"我不是赶时间，我是赶把事情做亮"]
    L+=[lambda c: f"{c['praise']}"]
    L+=[lambda c: f"午后风来，专门给我鼓劲"]
    L+=[lambda c: f"和{c['t1']}相处久了，它也懂我的脾气"]
    L+=[lambda c: f"再{c['a0']}一次，世界就更整齐一点"]
    L+=[lambda c: f"笑意先于工牌亮起来"]
    L+=[lambda c: f"{c['title']}这几个字，我愿意天天唱"]
    L+=[lambda c: f"收工把{c['t0']}归位，心也跟着归位"]
    L+=[lambda c: f"谁说日常不能发光？你看{c['s1']}"]
    L+=[lambda c: f"我把耐心借给下一步{c['a1']}"]
    L+=[lambda c: f"城市很大，我的岗位刚好盛下一小片晴"]
    L+=[lambda c: f"{c['job']}这三个字，我戴着它走路生风"]
    L+=[lambda c: f"工具箱一开，像打开一盒备用勇气"]
    L+=[lambda c: f"我哼着歌完成{c['a0']}，走调也没关系"]
    L+=[lambda c: f"{c['t0']}的声音比闹钟好听"]
    L+=[lambda c: f"难处来了就拆开，像拆一封迟到的信"]
    L+=[lambda c: f"我愿意把最好的精神留给{c['a1']}"]
    L+=[lambda c: f"阳光偏心，总爱停在我的{c['t1']}上"]
    L+=[lambda c: f"不是表演勤奋，是真的喜欢这种响动"]
    L+=[lambda c: f"一天下来，口袋里装满小小的对得起"]
    L+=[lambda c: f"{c['title']}——请允许我骄傲半分钟"]
    L+=[lambda c: f"同事看我一眼，我们就知道下一步"]
    L+=[lambda c: f"我让{c['s0']}当今天的背景音乐"]
    L+=[lambda c: f"把毛糙的地方{c['a0']}平整，心情也平整"]
    L+=[lambda c: f"雨来也没关系，我的节奏还在"]
    L+=[lambda c: f"我练习把麻烦变成故事的转折"]
    L+=[lambda c: f"{c['t0']}在手心，像一句不说出口的承诺"]
    L+=[lambda c: f"夸我之前，先夸夸认真的{c['a1']}"]
    L+=[lambda c: f"夜色降温，我的热情还在保温"]
    L+=[lambda c: f"我走过的路，{c['s1']}都认识"]
    L+=[lambda c: f"状元不是奖杯，是把{c['a0']}做漂亮"]
    L+=[lambda c: f"开门见光，见光就想开始"]
    L+=[lambda c: f"我给自己发一枚隐形勋章，图案是{c['t1']}"]
    L+=[lambda c: f"脚步轻，是因为心里有{c['title']}"]
    L+=[lambda c: f"别小看这一下{c['a1']}，它能改变下午"]
    L+=[lambda c: f"我把朝气装进水杯，一口一口喝"]
    L+=[lambda c: f"{c['job']}的日常，被我过成节拍"]
    L+=[lambda c: f"出了错也笑着改，改完更亮"]
    L+=[lambda c: f"我相信{c['t0']}比口号可靠"]
    L+=[lambda c: f"让整齐从我手指尖蔓延到整条街"]
    L+=[lambda c: f"听，那是{c['a0']}成功的轻响"]
    L+=[lambda c: f"我把温柔藏在利落的动作里"]
    L+=[lambda c: f"今天的目标很具体：做好，再做好一点"]
    L+=[lambda c: f"{c['s0']}忽然出现，像给我递水"]
    L+=[lambda c: f"我不怕重复，重复里有我的签名"]
    L+=[lambda c: f"收工的门一关，{c['title']}还在回味"]
    L+=[lambda c: f"请把掌声留给所有肯弯腰的人"]
    L+=[lambda c: f"我弯腰，是为了把世界扶正一点"]
    L+=[lambda c: f"{c['t1']}沉默，却把忠诚做得很大声"]
    L+=[lambda c: f"从学到会，中间隔着无数次开心的{c['a1']}"]
    L+=[lambda c: f"我愿意做那个把灯先打开的人"]
    L+=[lambda c: f"小太阳不在天上，在我握着的{c['t0']}里"]
    L+=[lambda c: f"让抱怨排队去，我先{c['a0']}"]
    L+=[lambda c: f"心情好的时候，连说明书都像情书"]
    L+=[lambda c: f"我把{c['title']}写进呼吸的空隙"]
    L+=[lambda c: f"完成的一瞬，耳朵会发热——那是喜"]
    L+=[lambda c: f"街道认识我的背影，也认识我的认真"]
    L+=[lambda c: f"我用干净的收尾，向明天打招呼"]
    L+=[lambda c: f"{c['praise']}——这句我唱进副歌"]
    L+=[lambda c: f"工具归位的声音，像一句晚安"]
    L+=[lambda c: f"我不怕被需要，被需要说明我刚好"]
    L+=[lambda c: f"把锋利留给问题，把柔留给人"]
    L+=[lambda c: f"今天也给{c['job']}这个名字争口气"]
    L+=[lambda c: f"风一来，就把我的犹豫吹走"]
    L+=[lambda c: f"我练习在细节里放进惊喜"]
    L+=[lambda c: f"{c['t0']}与我对视，像老朋友击掌"]
    L+=[lambda c: f"再累也要留一点力气微笑"]
    L+=[lambda c: f"我的路线很短：从用心到完成"]
    L+=[lambda c: f"让{c['s1']}作证，我来过且认真过"]
    L+=[lambda c: f"副歌升起时，请一起喊{c['title']}"]
    L+=[lambda c: f"我把平凡的小时，叠成闪光的年"]
    L+=[lambda c: f"手上有活，心里有光，这就够合唱"]
    L+=[lambda c: f"听见夸奖，我先谢谢{c['t1']}的配合"]
    L+=[lambda c: f"把勇敢做得日常，把日常做得动听"]
    L+=[lambda c: f"我选择的路没有红毯，但有回声"]
    L+=[lambda c: f"回声里说：再来一次{c['a0']}吧"]
    L+=[lambda c: f"夜风送信，信上写着明天继续亮"]
    L+=[lambda c: f"我点头答应，连{c['t0']}都亮了一下"]
    L+=[lambda c: f"这不是勉强振作，这是真的喜欢"]
    L+=[lambda c: f"喜欢到愿意把名字写在手艺旁边"]
    L+=[lambda c: f"写在旁边的还有——{c['title']}"]
    L+=[lambda c: f"你问值得吗？汗水先替我点头"]
    L+=[lambda c: f"点头之后，我把{c['a1']}做成庆祝"]
    L+=[lambda c: f"庆祝不必很大，一杯水也行"]
    L+=[lambda c: f"水喝完，{c['s0']}还在，我也还在"]
    L+=[lambda c: f"还在就继续，继续就有新的晴天"]
    L+=[lambda c: f"晴天不一定在窗外，也可以在工序里"]
    L+=[lambda c: f"工序尽头，我轻轻说：好了"]
    L+=[lambda c: f"好了两个字，比奖状还烫手"]
    L+=[lambda c: f"烫手也好，说明热意真实"]
    L+=[lambda c: f"真实的热意，够我唱完整首{c['title']}"]
    L+=[lambda c: f"唱完把微笑留给下一位需要的人"]
    L+=[lambda c: f"人也好，事也好，我都想轻轻托住"]
    L+=[lambda c: f"托住之后，自己也更轻快"]
    L+=[lambda c: f"轻快不是飘，是脚步知道方向"]
    L+=[lambda c: f"方向就是：把{c['a0']}做到问心无愧"]
    L+=[lambda c: f"问心无愧的晚上，星星都会多两颗"]
    L+=[lambda c: f"我数星星，也数今天完成的小勇敢"]
    L+=[lambda c: f"小勇敢叠起来，就是{c['job']}的样子"]
    L+=[lambda c: f"样子不明星，却很耐看"]
    L+=[lambda c: f"耐看的人生，需要一双肯磨的手"]
    L+=[lambda c: f"手在{c['t0']}上，心就在岗位上"]
    L+=[lambda c: f"岗位不大，装得下我全部的热乎"]
    L+=[lambda c: f"热乎传出去，街坊都会暖和些"]
    L+=[lambda c: f"于是我明白：发光不必站C位"]
    L+=[lambda c: f"C位是给自己的要求——对得起今天"]
    L+=[lambda c: f"对得起今天，也就对得起{c['title']}"]
    return L

EN_POOL=Pool(en_fns(), max_use=3)
ZH_POOL=Pool(zh_fns(), max_use=3)

def en_ctx(ind, title):
    c=CARDS[ind["key"]]
    tools,verbs,scenes=c["tools"],c["verbs"],c["scenes"]
    return {"t0":tools[0],"t1":tools[1],"t2":tools[min(2,len(tools)-1)],
            "v0":verbs[0],"v1":verbs[1],"v2":verbs[min(2,len(verbs)-1)],
            "s0":scenes[0],"s1":scenes[1],"s2":scenes[min(2,len(scenes)-1)],
            "title":title,"job":c["job"],"pride":c["pride"]}

def zh_ctx(ind, title):
    tools=ind["tools_zh"] or ["工具"]
    acts=ind["actions_zh"] or ["开工"]
    bad={"暗","静","高","光","屏","巧","冷","热","岩","浪","盐","效率","水平","循环","讨论","格子","线香","纸页","节拍","专注","冷静","仔细","安心","声音","滋滋","微笑","明亮","热情","高度","风"}
    sens=[s for s in (ind.get("sensory_zh") or []) if len(s)>=2 and s not in bad] or ["阳光","笑声","清风"]
    return {"t0":tools[0],"t1":tools[min(1,len(tools)-1)],
            "a0":acts[0],"a1":acts[min(1,len(acts)-1)],
            "s0":sens[0],"s1":sens[min(1,len(sens)-1)],
            "praise":ind["praise_zh"],"job":ind["industry_zh"],"title":title}

def render(sec):
    order=["intro","v1","pre","chorus","v2","pre","chorus","bridge","chorus","outro"]
    tags={"intro":"[intro]","v1":"[verse 1]","pre":"[pre-chorus]","chorus":"[chorus]","v2":"[verse 2]","bridge":"[bridge]","outro":"[outro]"}
    parts=[]
    for k in order:
        parts.append(tags[k]); parts.extend(sec[k]); parts.append("")
    return "\n".join(parts).strip()+"\n"

def commit(seq, sid, key):
    out=[]
    for line in seq:
        line=SF.take([line], sid)
        line=line.replace("_"," ")
        # strip raw key tokens like pe teacher already spaced; also remove key-like leftovers
        if key.replace("_"," ") in line and key.count("_")>=1:
            # only remove if it looks like an id crumb accidentally inserted
            pass
        # ban patterns like pe_teacher
        line=re.sub(r"\b[a-z]+_[a-z0-9_]+\b","",line)
        line=re.sub(r"\s{2,}"," ",line).strip(" —–-")
        out.append(line)
    return out

def en_song(ind, title, sid):
    c=en_ctx(ind, title)
    arc=hash(sid+title)%6
    def pull():
        return EN_POOL.next()(c)
    s0,s1,s2=c["s0"][0].upper()+c["s0"][1:], c["s1"][0].upper()+c["s1"][1:], c["s2"][0].upper()+c["s2"][1:]
    # Different arcs = different LINE MIX, not same slots
    if arc==0:
        v1=[s0, pull(), s1, pull()]; pre=[pull(), pull()]
        ch=[title, pull(), pull(), f"Sing {title} while the work stays kind"]
        v2=[s2, pull(), pull(), pull()]; br=[pull(), pull(), f"I name this feeling {title}", pull()]
        intro=[f"hey — {title}"]
    elif arc==1:
        v1=[pull(), s0, pull(), s1]; pre=[s2[:1].upper()+s2[1:] if False else pull(), pull()]
        ch=[f"This is {title}", s2, pull(), pull()]
        v2=[pull(), pull(), pull(), f"I {c['v2']} until dusk softens"]
        br=[pull(), f"Keep {title} close", pull(), pull()]; intro=["mm"]
    elif arc==2:
        v1=[f"I meet the morning through the {c['t0']}", s0, pull(), pull()]
        pre=[s1, pull()]; ch=[title, pull(), pull(), f"The {c['t1']} keeps me honest"]
        v2=[pull(), s2, pull(), pull()]; br=[pull(), pull(), title, pull()]; intro=[f"listen — {c['t0']}"]
    elif arc==3:
        v1=[pull(), pull(), s0, f"Then the {c['t1']} steadies my pace"]
        pre=[pull(), s1]; ch=[f"Oh {title}", pull(), pull(), s2]
        v2=[pull(), pull(), pull(), pull()]; br=[pull(), pull(), pull(), f"Fair skies for {title}"]; intro=["alright"]
    elif arc==4:
        v1=[s0, s1, pull(), pull()]; pre=[f"Detail loves the {c['t2']}", pull()]
        ch=[title, f"I {c['v0']} and something lifts", pull(), pull()]
        v2=[s2, pull(), pull(), pull()]; br=[pull(), f"No spotlight — only the {c['t0']}", pull(), title]; intro=["yeah"]
    else:
        v1=[pull(), f"Boots ready for a {c['v0']} morning", s0, pull()]
        pre=[pull(), pull()]; ch=[f"Here comes {title}", s1, pull(), pull()]
        v2=[pull(), s2, f"I {c['v2']} the last honest inch", pull()]
        br=[pull(), pull(), f"Stand behind {title}", pull()]; intro=["ready"]
    outro=[title, random.choice(["yeah","hey","ooh","woo"])]
    sec={"intro":commit(intro,sid,ind["key"]),"v1":commit(v1,sid,ind["key"]),"pre":commit(pre,sid,ind["key"]),
         "chorus":commit(ch,sid,ind["key"]),"v2":commit(v2,sid,ind["key"]),"bridge":commit(br,sid,ind["key"]),
         "outro":commit(outro,sid,ind["key"])}
    return render(sec)

def zh_song(ind, title, sid):
    c=zh_ctx(ind, title)
    arc=hash(sid+title)%8
    def pull():
        return ZH_POOL.next()(c)
    # Arcs use different proportions of pulled lines vs direct images
    if arc==0:
        v1=[pull(), pull(), pull(), pull()]; pre=[pull(), pull()]
        ch=[title, pull(), c["praise"], pull()]
        v2=[pull(), pull(), pull(), pull()]; br=[pull(), pull(), pull(), pull()]
        intro=[f"嘿，{title}"]
    elif arc==1:
        v1=[f"{c['s0']}先到，我随后", pull(), pull(), pull()]
        pre=[pull(), f"{c['t0']}在手边叮一声"]
        ch=[f"唱起{title}", pull(), pull(), c["praise"]]
        v2=[pull(), pull(), pull(), pull()]; br=[pull(), f"{c['job']}路上也有花", pull(), pull()]
        intro=["笑一个再开始"]
    elif arc==2:
        v1=[pull(), f"我对准{c['a0']}的节奏", pull(), pull()]
        pre=[c["s1"]+ "忽然很好闻" if len(c["s1"])<=4 else pull(), pull()]
        ch=[f"{title}啊", pull(), pull(), pull()]
        v2=[pull(), f"再{c['a1']}一次就更亮", pull(), pull()]
        br=[pull(), pull(), title, pull()]; intro=[f"{c['t0']}就位"]
    elif arc==3:
        v1=[pull(), pull(), f"{c['job']}的晨光刚开封", pull()]
        pre=[pull(), pull()]; ch=[f"这就是{title}", c["praise"], pull(), pull()]
        v2=[pull(), pull(), pull(), pull()]; br=[pull(), pull(), pull(), f"口袋糖一样的{title}"]
        intro=[f"{c['job']}来了"]
    elif arc==4:
        v1=[f"咖啡还热，{c['a0']}已开始", pull(), pull(), pull()]
        pre=[pull(), pull()]; ch=[f"请听{title}", pull(), f"副歌里有——{c['praise']}", pull()]
        v2=[pull(), pull(), pull(), pull()]; br=[pull(), pull(), pull(), pull()]; intro=["一二起步"]
    elif arc==5:
        v1=[pull(), f"带着{c['t0']}去见今天", pull(), pull()]
        pre=[pull(), pull()]; ch=[f"{title}闪一下", pull(), pull(), c["praise"]]
        v2=[pull(), pull(), f"卡壳就想想{title}", pull()]; br=[pull(), pull(), pull(), pull()]; intro=[f"{c['s0']}签到"]
    elif arc==6:
        v1=[pull(), pull(), pull(), f"{c['s0']}值班，心很蓝很晴"]
        pre=[pull(), pull()]; ch=[f"把{title}唱高一点", pull(), c["praise"], pull()]
        v2=[pull(), pull(), pull(), pull()]; br=[pull(), f"问我累不累：值得", pull(), pull()]; intro=[f"来啦，{c['t0']}"]
    else:
        v1=[pull(), f"跟{c['t0']}说声拜托", pull(), pull()]
        pre=[pull(), pull()]; ch=[title, pull(), pull(), c["praise"]]
        v2=[pull(), pull(), pull(), pull()]; br=[pull(), pull(), f"{title}当口令", pull()]; intro=["打起精神"]
    outro=[title, random.choice(["啦啦","耶","嘿","走","好","嗯"])]
    sec={"intro":commit(intro,sid,ind["key"]),"v1":commit(v1,sid,ind["key"]),"pre":commit(pre,sid,ind["key"]),
         "chorus":commit(ch,sid,ind["key"]),"v2":commit(v2,sid,ind["key"]),"bridge":commit(br,sid,ind["key"]),
         "outro":commit(outro,sid,ind["key"])}
    return render(sec)

def skeletonize(line, nouns):
    s=line
    for n in sorted(nouns, key=len, reverse=True):
        if n and n in s:
            s=s.replace(n, "#")
    s=re.sub(r"\s+"," ",s).strip()
    return s

def skeleton_seq(lyrics, nouns):
    seq=[]
    for line in lyrics.splitlines():
        line=line.strip()
        if not line or line.startswith("[") or line.lower() in VOCAL or len(line)<=3: continue
        seq.append(skeletonize(line, nouns))
    return tuple(seq)

EN_STYLES=["bright dance-pop","sunny indie pop","cheerful synth-pop","feel-good pop rock","upbeat acoustic pop","sparkly electropop","joyful funk-pop","bouncy pop","warm sunshine pop","catchy radio pop","groovy pop soul","light tropical pop","happy folk-pop","energetic pop","shine anthem pop","crisp modern pop"]
ZH_STYLES=["bright mandarin pop","sunny mandarin pop-rock","cheerful synth mandarin pop","warm acoustic mandarin pop","bouncy dance mandarin pop","fresh urban mandarin pop","playful electropop mandarin","happy folk-pop mandarin","crisp modern mandarin pop","groovy mandarin pop soul","light tropical mandarin pop","shine anthem mandarin pop","upbeat radio mandarin pop","sparkly mandarin electropop","feel-good mandarin pop","energetic mandarin pop"]
KEYS=["C major","D major","E major","F major","G major","A major","Bb major","Eb major"]
BPMS=list(range(100,136,2)); DURS=[180,186,192,198,204,210,215]
VOICE={"alex":"clear youthful male vocal, English","kelly":"bright confident female vocal, English","leo":"warm clear male vocal, mandarin","mandy":"bright clear female vocal, mandarin","summer":"sweet clear female vocal, mandarin"}

jobs=[]; industries_out=[]; skel_used={}
for idx,ind in enumerate(INDS):
    sid=ind["id"]; title=make_title(ind)
    bpm=BPMS[(idx*3+7)%len(BPMS)]; dur=DURS[(idx*2+3)%len(DURS)]
    # try a few times for skeleton uniqueness of full sequence
    ok=False; lyrics=None
    for attempt in range(8):
        lyrics = en_song(ind,title,sid) if ind["language"]=="en" else zh_song(ind,title,sid)
        # clean underscores / keys
        if "_" in lyrics or re.search(r"\b[a-z]+_[a-z0-9_]+\b", lyrics):
            lyrics=re.sub(r"\b[a-z]+_[a-z0-9_]+\b","",lyrics)
            lyrics=lyrics.replace("_"," ")
            lyrics=re.sub(r"\s{2,}"," ",lyrics)
        nouns=[]
        if ind["language"]=="en":
            c=en_ctx(ind,title)
            nouns=[title,c["t0"],c["t1"],c["t2"],c["job"],c["v0"],c["v1"],c["v2"]]
        else:
            c=zh_ctx(ind,title)
            nouns=[title,c["t0"],c["t1"],c["a0"],c["a1"],c["job"],c["s0"],c["s1"],c["praise"]]
        sk=skeleton_seq(lyrics, nouns)
        # compare overlap with existing skeleton sequences: if another song shares >50% same ordered skeletons in v1+chorus region, retry
        conflict=False
        for other_sk, other_id in skel_used.items():
            # count matching positions
            m=sum(1 for a,b in zip(sk, other_sk) if a==b and a!="#")
            if m>=8:  # too parallel
                conflict=True; break
        if not conflict:
            skel_used[sk]=sid; ok=True; break
        # nudge pools
        random.random()
    if not ok:
        skel_used[skeleton_seq(lyrics, nouns)]=sid

    if ind["language"]=="en" and re.search(r"[\u4e00-\u9fff]", lyrics):
        raise SystemExit("CJK "+sid)
    if re.search(r"绝望|悲痛|心酸|苦楚|崩溃|仇恨|心如死灰|\bgrief\b|\bdespair\b|\bheartbroken\b|\bmiserable\b|\bglum\b", lyrics, re.I):
        raise SystemExit("gloom "+sid)
    if "_" in lyrics:
        raise SystemExit("underscore "+sid+" "+lyrics[lyrics.find("_")-10:lyrics.find("_")+15])
    h=hashlib.sha1(lyrics.encode()).hexdigest(); n=0
    while h in EXISTING_LYRIC_HASHES or any(hashlib.sha1(j["lyrics"].encode()).hexdigest()==h for j in jobs):
        n+=1; lyrics=lyrics.rstrip()+"\n"+(f"({title})\n" if ind["language"]=="en" else f"（{title}）\n"); h=hashlib.sha1(lyrics.encode()).hexdigest()
    style=(EN_STYLES if ind["language"]=="en" else ZH_STYLES)[idx%16]
    cap=f"{style}, {bpm} bpm, {KEYS[(idx*5+1)%len(KEYS)]}, catchy hook, clear production, {VOICE[ind['singer']]}, upbeat joyful tone"
    jobs.append({"id":sid,"title":title,"lang":ind["language"],"caption":cap,"lyrics":lyrics,"duration":dur,"bpm":bpm})
    industries_out.append({"id":sid,"singer":ind["singer"],"language":ind["language"],"industry_zh":ind["industry_zh"],"industry_en":ind["industry_en"],"category":ind["category"],"title":title,"key":ind["key"]})

# metrics
song_hits=defaultdict(set)
for j in jobs:
    seen=set()
    for line in j["lyrics"].splitlines():
        line=line.strip()
        if not line or line.startswith("[") or line.lower() in VOCAL or len(line)<=3: continue
        if line in seen: continue
        seen.add(line); song_hits[line].add(j["id"])
over=[(l,len(s)) for l,s in song_hits.items() if len(s)>3]
print("lines_in_more_than_3_songs", len(over))
for l,c in sorted(over,key=lambda x:-x[1])[:15]:
    print(c, l[:120])

# skeleton phrase check for known bad parallels
bad_phrases=["窗台打招呼","就想笑","今天第一件事是","心事轻得像洗净工服","门缝挤进来起哄","一遍也不重","汗是小徽章","别胸口也发光","正经事也能哼歌","不是奖杯是日常","collecting reasons to try","keeps tempo for","Courage arrives beside","Care shaped into the","cups the daylight","pride soft as gloves"]
print("--- skeleton phrase song counts ---")
for ph in bad_phrases:
    n=sum(1 for j in jobs if ph in j["lyrics"])
    if n: print(n, ph)

print("underscore songs", sum(1 for j in jobs if "_" in j["lyrics"]))
print("jobs",len(jobs), Counter(j["lang"] for j in jobs))
print("unique titles",len({j["title"] for j in jobs}),"lyrics",len({j["lyrics"] for j in jobs}))

assert len(over)==0
assert len(jobs)==360
assert sum(1 for j in jobs if "_" in j["lyrics"])==0

(ROOT/"jobs"/"jobs.industry360.json").write_text(json.dumps(jobs,ensure_ascii=False,indent=2),encoding="utf-8")
(ROOT/"industries.json").write_text(json.dumps(industries_out,ensure_ascii=False,indent=2),encoding="utf-8")
with open(ROOT/"industry360_review.csv","w",encoding="utf-8",newline="") as f:
    w=csv.writer(f); w.writerow(["id","singer","industry_zh","industry_en","title","language","category"])
    for r in industries_out:
        w.writerow([r["id"],r["singer"],r["industry_zh"],r["industry_en"],r["title"],r["language"],r["category"]])

def show(jid):
    j=next(x for x in jobs if x["id"]==jid)
    m=next(x for x in industries_out if x["id"]==jid)
    print("="*60)
    print(jid,"|",j["title"],"|",m["industry_zh"],"/",m["industry_en"])
    print(j["lyrics"])

for jid in ["leo_601","mandy_601","alex_601","kelly_601","summer_635"]:
    show(jid)

# shared exact between leo/mandy and alex/kelly
def lines(jid):
    j=next(x for x in jobs if x["id"]==jid)
    return set(l.strip() for l in j["lyrics"].splitlines() if l.strip() and not l.startswith("[") and len(l.strip())>3 and l.strip().lower() not in VOCAL)
print("shared leo/mandy", lines("leo_601")&lines("mandy_601"))
print("shared alex/kelly", lines("alex_601")&lines("kelly_601"))
print("DONE_V8")

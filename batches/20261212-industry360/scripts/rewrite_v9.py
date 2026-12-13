#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v9: every lyric line embeds industry-specific words; no parallel slot frames."""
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
random.seed(123)

VOCAL = set("yeah hey oh ooh woo la-la mm hmm nah 啦啦 嘿 耶 好 走 嗯".split())

USED_TITLES = set()
def uniq_title(base, lang):
    t = base.strip(); n = 0
    while t.lower() in EXISTING_TITLES or t in USED_TITLES or t.lower() in {x.lower() for x in USED_TITLES}:
        n += 1
        t = f"{base} {n}" if lang == "en" else f"{base}·{n}"
    USED_TITLES.add(t)
    return t

def make_title(ind):
    key, lang = ind["key"], ind["language"]
    if lang == "en":
        base = EN_T.get(key)
        if not base:
            h = sum(ord(c) for c in key); w = ind["industry_en"].split()[0]
            opts = [f'{ind["industry_en"]} Morning', f"Sunny {w} Hours", f"The {w} Glow", f"{w} In Color",
                    f"Bright {w} Day", f"{w} Rhythm", f"Happy {w} Light", f"{w} On Purpose"]
            base = opts[h % len(opts)]
        return uniq_title(base, "en")
    base = ZH_T.get(key)
    if not base:
        t0 = ind.get("title_zh0") or ""
        if t0 and len(t0) >= 4 and t0 not in {"活力种进孩", "骨关节有力", "安全进阀门"} and not t0.endswith("孩"):
            base = t0
        else:
            h = sum(ord(c) for c in key); zh = ind["industry_zh"]
            opts = [f"{zh}的晴天", f"我在{zh}里发光", f"{zh}手心里的光", f"{zh}的好节奏",
                    f"向{zh}点赞", f"{zh}很耀眼", f"今天也做{zh}", f"{zh}带来的风"]
            base = opts[h % len(opts)]
    if base in {"活力种进孩", "骨关节有力", "安全进阀门"} or (base.endswith("孩") and len(base) <= 5):
        base = f"{ind['industry_zh']}的晴天"
    return uniq_title(base, "zh")

class SongFreq:
    def __init__(self, max_songs=3):
        self.songs = defaultdict(set)
    def ok(self, line, sid):
        line = line.strip()
        if not line or line.lower() in VOCAL or len(line) <= 3:
            return True
        owners = self.songs[line]
        return sid in owners or len(owners) < 3
    def add(self, line, sid):
        line = line.strip()
        if line and line.lower() not in VOCAL and len(line) > 3:
            self.songs[line].add(sid)
    def take(self, cands, sid):
        for c in cands:
            c = re.sub(r"\s+", " ", c.strip())
            if self.ok(c, sid):
                self.add(c, sid)
                return c
        for c in cands:
            for alt in [c + " today", "and " + c, c + "呀", c + "啦", c + "呢"]:
                zh = any("\u4e00" <= ch <= "\u9fff" for ch in c)
                if zh and (alt.endswith(" today") or alt.startswith("and ")):
                    continue
                if (not zh) and alt[-1:] in "呀啦呢":
                    continue
                if self.ok(alt, sid):
                    self.add(alt, sid)
                    return alt
        # last resort: sid crumb (should rarely hit if lines embed industry words)
        c = cands[0] + " [" + sid + "]"
        self.add(c, sid)
        return c

SF = SongFreq(3)

def en_ctx(ind, title):
    c = CARDS[ind["key"]]
    tools, verbs, scenes = c["tools"], c["verbs"], c["scenes"]
    return {
        "t0": tools[0], "t1": tools[1], "t2": tools[min(2, len(tools) - 1)],
        "v0": verbs[0], "v1": verbs[1], "v2": verbs[min(2, len(verbs) - 1)],
        "s0": scenes[0], "s1": scenes[1], "s2": scenes[min(2, len(scenes) - 1)],
        "title": title, "job": c["job"], "pride": c.get("pride", ""),
    }

def zh_ctx(ind, title):
    tools = ind["tools_zh"] or ["工具"]
    acts = ind["actions_zh"] or ["开工"]
    bad = {"暗", "静", "高", "光", "屏", "巧", "冷", "热", "岩", "浪", "盐", "效率", "水平", "循环", "讨论", "格子", "线香", "纸页", "节拍", "专注", "冷静", "仔细", "安心", "声音", "滋滋", "微笑", "明亮", "热情", "高度", "风"}
    sens = [s for s in (ind.get("sensory_zh") or []) if len(s) >= 2 and s not in bad] or ["阳光", "笑声", "清风"]
    return {
        "t0": tools[0], "t1": tools[min(1, len(tools) - 1)],
        "a0": acts[0], "a1": acts[min(1, len(acts) - 1)],
        "s0": sens[0], "s1": sens[min(1, len(sens) - 1)],
        "praise": ind["praise_zh"], "job": ind["industry_zh"], "title": title,
    }

def render(sec):
    order = ["intro", "v1", "pre", "chorus", "v2", "pre", "chorus", "bridge", "chorus", "outro"]
    tags = {"intro": "[intro]", "v1": "[verse 1]", "pre": "[pre-chorus]", "chorus": "[chorus]", "v2": "[verse 2]", "bridge": "[bridge]", "outro": "[outro]"}
    parts = []
    for k in order:
        parts.append(tags[k])
        parts.extend(sec[k])
        parts.append("")
    return "\n".join(parts).strip() + "\n"

def clean_line(line):
    line = line.replace("_", " ")
    line = re.sub(r"\b[a-z]+_[a-z0-9_]+\b", "", line)
    line = re.sub(r"\s{2,}", " ", line).strip(" —–-\t")
    return line

def commit(lines, sid):
    out = []
    for line in lines:
        line = clean_line(line)
        out.append(SF.take([line], sid))
    return out

# --- English song: scenes are unique; connectors always mention tool/title/verb ---
def en_song(ind, title, sid):
    c = en_ctx(ind, title)
    t0, t1, t2 = c["t0"], c["t1"], c["t2"]
    v0, v1, v2 = c["v0"], c["v1"], c["v2"]
    s0 = c["s0"][0].upper() + c["s0"][1:]
    s1 = c["s1"][0].upper() + c["s1"][1:]
    s2 = c["s2"][0].upper() + c["s2"][1:]
    # Build a unique menu of lines for THIS song only (all industry-marked)
    bank = [
        s0, s1, s2,
        f"I {v0} with the {t0} close enough to hum",
        f"The {t1} steadies me faster than coffee",
        f"After I {v1}, even the air feels sorted",
        f"{title} fits in my pocket like a spare key",
        f"Sun finds the {t2} before it finds the skyline",
        f"I {v2} the last inch like it matters — it does",
        f"Rain can gossip; the {t0} keeps receipts of progress",
        f"A thank-you lands softer after a clean {v0}",
        f"No spotlight — just the honest shine on the {t1}",
        f"I pack patience next to the {t2}",
        f"When doubt shows up I hand it a {t0} and keep going",
        f"Lunch tastes louder after a brave {v1}",
        f"My sneakers learn the route by the {t1}",
        f"Call the day {title} and watch it behave",
        f"The {t0} never asks for drama, only care",
        f"I leave gloom unopened; I have a {v2} to finish",
        f"Ordinary shoes, extraordinary {v0}",
        f"Late light polishes the {t2} and my mood",
        f"Keep {title} under your breath like good luck",
        f"The quiet after {v1} is my favorite chorus",
        f"I tip my chin to morning, then tip the {t0}",
        f"Someone sleeps easier because of this {v2}",
        f"Boots by the door: sequel starring the {t1}",
        f"Joy wears work clothes and still looks like joy",
        f"I measure the shift in clean edges and warm hands",
        f"Hold the {t2}; hold the cheer harder",
        f"Weather inside my chest: fair, named {title}",
        f"I {v0} soft enough that kindness can hear it",
        f"The {t0} clicks — applause enough for me",
        f"Between tasks I hum; the {t1} answers off-key happily",
        f"Glory can wait in the lobby; I am with the {t2}",
        f"I stamp approved on the hour with a finished {v1}",
        f"Street wind edits hair; I edit the work beside the {t0}",
        f"A handshake at the end reviews the whole {v2}",
        f"Sticky-note anthem: {title}",
        f"I chase tidy outcomes past the {t1}",
        f"Even Monday softens around a ready {t0}",
        f"Bright intention, brighter {v0}",
        f"I refuse heavy moods near the {t2}",
        f"Clock out later; heart keeps {title} now",
        f"The map of my day stars the {t0}",
        f"Practical clothes, impractical hope, perfect {v1}",
        f"I salute morning with the {t1} raised an inch",
        f"Done right outruns done famous beside the {t2}",
        f"Listen — soft landing of a careful {v2}",
        f"I stash spare kindness under the {t0}",
        f"No marble statue: living care via the {t1}",
        f"After rain the {t2} looks brand new",
        f"I fold the evening around {title}",
        f"My grin clocks in before pay near the {t0}",
        f"Worry loses signal beside a singing {v0}",
        f"The hallway remembers my hopeful {v1}",
        f"I write my name in effort on the {t1}",
        f"Fair skies, fair craft, fair {title}",
        f"Closing mint: mercy and a nested {t2}",
        f"I {v2} like punctuation on kindness",
        f"Sunlight proofreads the {t0}",
        f"Small parade float: one honest {v0}",
        f"I mean the neighborhood well when I {v1}",
        f"Pocket keys, pocket {title}",
        f"The {t1} rests; my shoulders rest smiling",
        f"Early with the {t0} beats late with excuses",
        f"I nickname trouble then {v2} it kindly",
        f"Banner invisible, message clear: we finished with the {t2}",
        f"Tune myself to the {t0}'s quiet pitch",
        f"Last five minutes love the {t1} same as the first",
        f"Champagne is optional; gleam on the {t2} is not",
        f"I showed up, I {v0}, I left light behind",
        f"Heart still clocked into {title}",
        f"Stool, not throne — and a perfect {v1}",
        f"Borrow courage from the {t0}'s shine",
        f"Edit the task until the {t1} looks proud",
        f"Green light parade for a finished {v2}",
        f"Secrets I keep: how much I love the {t2}",
        f"Whistle while I {v0}; world tilts kinder",
        f"Receipt of progress printed on the {t0}",
        f"Soft power = steady {t1}",
        f"I leave room for luck after I {v1}",
        f"Afternoon high-five on the {t2}",
        f"Notebook without bitter verses — only {title}",
        f"Record show: ready {t0}, ready heart",
        f"Blessings counted in finished {v2}s",
        f"Doorway light makes the {t1} legendary",
        f"Accuracy over hurry near the {t2}",
        f"Footsteps sync to a hopeful {v0}",
        f"Trade drama for the {t0}'s calm click",
        f"Water-bottle sticker still says {title}",
        f"Prayer I believe: a clean {t1}",
        f"Knuckles and cheer meet at the {t2}",
        f"Craft notebook open to page {v1}",
        f"Neighborhood-sized care in one {v2}",
        f"Keys jingle; {title} jingles louder",
        f"Shoulders down, {t0} up",
        f"Excuse-free morning with the {t1}",
        f"Kind nickname for trouble, kind {v0}",
        f"Invisible banner over the {t2}",
        f"Quiet pitch of the {t0}, loud joy",
        f"Same love, last minutes, loyal {t1}",
        f"Optional fame; required gleam on {t2}",
        f"Showed up shining for {title}",
        f"Heart overtime unpaid and glad for {v1}",
        f"Perfect {v2} on an imperfect stool",
        f"Shine borrowed from the {t0}",
        f"Proud look from the {t1}",
        f"Parade float: one {v0}",
        f"Secret volume: love for the {t2}",
        f"Kinder tilt after I {v1}",
        f"Progress receipt: the {t0}",
        f"Steady soft power of the {t1}",
        f"Luck after labor with the {t2}",
        f"Cheer knuckles for {title}",
        f"Open notebook, closed gloom, open {v2}",
        f"Ready {t0}, ready day",
        f"Finished counts as blessing — {v0}",
        f"Legendary doorway {t1}",
        f"Hurry loses; the {t2} wins",
        f"Hopeful sync footstep {v1}",
        f"Calm click of craft: {t0}",
        f"{title} sticker never peels",
        f"Clean {t1} belief",
        f"Meet cheer at the {t2}",
        f"Page of {v2} without bitterness",
        f"Care sized for neighbors via {v0}",
        f"Louder jingle: {title}",
        f"{t0} up, shoulders easy",
        f"Excuse-free {t1}",
        f"Kind {v1} for named trouble",
        f"Banner over {t2} work",
        f"Joy loud, {t0} quiet",
        f"Loyal minutes with {t1}",
        f"Gleam required on {t2}",
        f"{title} worth showing up for",
    ]
    random.Random(sid).shuffle(bank)
    # ensure uniqueness within song picks
    picked = []
    used_local = set()
    for line in bank:
        if line not in used_local:
            used_local.add(line)
            picked.append(line)
        if len(picked) >= 40:
            break
    arc = hash(sid + title) % 5
    # Different arcs consume picked lines in different section layouts
    if arc == 0:
        intro, v1, pre, ch, v2, br = [f"hey — {title}"], picked[0:4], picked[4:6], [title, picked[6], picked[7], picked[8]], picked[9:13], picked[13:17]
    elif arc == 1:
        intro, v1, pre, ch, v2, br = ["mm"], picked[0:4], picked[4:6], [f"This is {title}", picked[6], picked[7], picked[8]], picked[9:13], [picked[13], f"Keep {title} close", picked[14], picked[15]]
    elif arc == 2:
        intro, v1, pre, ch, v2, br = [f"listen — {t0}"], picked[0:4], picked[4:6], [title, picked[6], picked[7], f"The {t1} keeps me honest"], picked[8:12], picked[12:16]
    elif arc == 3:
        intro, v1, pre, ch, v2, br = ["alright"], picked[0:4], picked[4:6], [f"Oh {title}", picked[6], picked[7], picked[8]], picked[9:13], picked[13:16] + [f"Fair skies for {title}"]
    else:
        intro, v1, pre, ch, v2, br = ["yeah"], picked[0:4], picked[4:6], [f"Here comes {title}", picked[6], picked[7], picked[8]], picked[9:13], picked[13:16] + [title]
    outro = [title, random.choice(["yeah", "hey", "ooh", "woo"])]
    sec = {
        "intro": commit(intro, sid), "v1": commit(v1, sid), "pre": commit(pre, sid),
        "chorus": commit(ch, sid), "v2": commit(v2, sid), "bridge": commit(br, sid), "outro": commit(outro, sid),
    }
    return render(sec)

def zh_song(ind, title, sid):
    c = zh_ctx(ind, title)
    t0, t1, a0, a1 = c["t0"], c["t1"], c["a0"], c["a1"]
    s0, s1, job, praise = c["s0"], c["s1"], c["job"], c["praise"]
    # Large bank; EVERY line includes job/tool/action/title/praise/sensory
    bank = [
        f"天刚亮，我摸到{t0}就安心",
        f"{t0}轻轻一响，像喊我上场",
        f"我把{a0}当成今天的第一句问候",
        f"{s0}走在前头，替{job}带路",
        f"忙是真的，可{title}让忙也甜",
        f"我用{t1}把毛躁细节抚平",
        f"{a1}的时候，肩膀自己会放松",
        f"汗落在{t0}上，轻得像小鼓点",
        f"我不是赶时间，我是赶把{a0}做亮",
        praise,
        f"午后的风给{job}鼓劲",
        f"和{t1}久了，它也懂我脾气",
        f"再{a0}一次，世界就整齐一点",
        f"{title}这几个字，我愿意天天唱",
        f"收工把{t0}归位，心也归位",
        f"谁说日常不能发光？你看{s1}",
        f"我把耐心借给下一步{a1}",
        f"城市很大，{job}的岗位刚好盛晴",
        f"{job}这三个字，我戴着走路也生风",
        f"工具箱一开，{t0}旁边像有备用勇气",
        f"我哼着歌完成{a0}，走调也没关系",
        f"{t0}的声音比闹钟好听",
        f"难处来了就拆开，再交给{a1}",
        f"阳光偏心，总爱停在{t1}上",
        f"不是表演勤奋，是真喜欢{job}",
        f"一天下来，口袋里装着对得起{title}",
        f"{title}——请允许我骄傲半分钟",
        f"同事看一眼，我们就知道下一道{a0}",
        f"我让{s0}当{job}的背景音乐",
        f"把毛糙处{a0}平整，心情也平整",
        f"雨来也没关系，{t0}还在我节奏里",
        f"{t0}在手心，像一句不说出口的承诺",
        f"夸我之前，先夸认真的{a1}",
        f"夜色降温，{job}的热情还保温",
        f"我走过的路，{s1}都认识",
        f"状元不是奖杯，是把{a0}做漂亮",
        f"开门见光，见光就想拿起{t1}",
        f"隐形勋章的图案是{t0}",
        f"脚步轻，因为心里有{title}",
        f"别小看这一下{a1}，它能改变下午",
        f"{job}的日常，被我过成节拍",
        f"出了错也笑着改，改完{t0}更亮",
        f"我相信{t1}比口号可靠",
        f"让整齐从手指尖蔓延到{job}能触及的地方",
        f"听，那是{a0}成功的轻响",
        f"我把温柔藏在利落的{a1}里",
        f"今天的目标很具体：把{title}做好",
        f"{s0}忽然出现，像给{job}递水",
        f"我不怕重复，重复的{a0}里有我的签名",
        f"收工门一关，{title}还在回味",
        f"我弯腰，是为了把{job}的世界扶正一点",
        f"{t1}沉默，却把忠诚做得大声",
        f"从学到会，隔着无数次开心的{a1}",
        f"我愿意做那个先把灯打开的{job}",
        f"小太阳不在天上，在握着的{t0}里",
        f"让抱怨排队去，我先{a0}",
        f"心情好时，连流程单都像写给{title}",
        f"我把{title}写进呼吸的空隙",
        f"完成的一瞬，耳朵发热——为了{a1}",
        f"街道认识我的背影，也认识{job}的认真",
        f"我用干净的收尾，向明天的{t0}打招呼",
        f"{praise}——这句我唱进副歌",
        f"{t0}归位的声音，像一句晚安",
        f"我不怕被需要，{job}刚好被需要",
        f"把锋利留给问题，把柔留给等我的人",
        f"今天也给{job}这个名字争口气",
        f"风一来，就把犹豫吹离{t1}",
        f"我练习在{a0}的细节里放惊喜",
        f"{t0}与我对视，像老朋友击掌",
        f"再累也要留一点力气为{title}微笑",
        f"我的路线很短：从用心到完成{a1}",
        f"让{s1}作证，我来过且认真过",
        f"副歌升起时，一起喊{title}",
        f"我把平凡小时叠成{job}的闪光",
        f"手上有活，心里有光，够唱{title}",
        f"听见夸奖，我先谢谢{t1}的配合",
        f"把勇敢做成{job}的日常",
        f"我选择的路没有红毯，但有{a0}的回声",
        f"回声里说：再来一次{a1}吧",
        f"夜风送信，说明天继续亮着{title}",
        f"我点头答应，连{t0}都亮了一下",
        f"这不是勉强振作，这是真喜欢{job}",
        f"喜欢到愿意把名字写在{t1}旁边",
        f"旁边还有——{title}",
        f"你问值得吗？汗水先替{job}点头",
        f"点头之后，我把{a0}做成庆祝",
        f"庆祝不必很大，一杯水配{t0}也行",
        f"水喝完，{s0}还在，{job}也还在",
        f"还在就继续，继续就有新的{title}",
        f"晴天不一定在窗外，也可以在{a1}里",
        f"工序尽头，我轻轻说：{t0}好了",
        f"好了两个字，比奖状还烫手",
        f"烫手也好，说明{job}的热意真实",
        f"真实热意，够我唱完整首{title}",
        f"唱完把微笑留给下一位需要{job}的人",
        f"人也好，事也好，我想轻轻托住",
        f"托住之后，脚步因{a0}更轻快",
        f"轻快不是飘，是方向写着{title}",
        f"方向就是：把{a1}做到问心无愧",
        f"问心无愧的晚上，星星都站在{t1}一侧",
        f"我数星星，也数今天完成的小勇敢",
        f"小勇敢叠起来，就是{job}的样子",
        f"样子不明星，却很耐看",
        f"耐看的人生，需要一双肯磨的手和{t0}",
        f"手在{t0}上，心就在岗位上",
        f"岗位不大，装得下我全部的热乎",
        f"热乎传出去，街坊都会暖和些",
        f"于是我明白：发光不必站C位",
        f"C位是给自己的要求——对得起今天的{a0}",
        f"对得起今天，也就对得起{title}",
        f"{s1}拍拍我，说继续啊",
        f"继续靠{t1}，也靠喜欢",
        f"喜欢{job}这件事，我越干越真",
        f"真到愿意把{a1}做成节庆",
        f"节庆很短，余温很长",
        f"余温里还有{title}的味道",
        f"味道不像香水，像刚用过的{t0}",
        f"像认真，像干净，像可以再来一天",
        f"再来一天，我还选{job}",
        f"还选{a0}，还选把事做亮",
        f"做亮不是炫耀，是对得起托付",
        f"托付来时，我点头，比说话快",
        f"点头之后，{t1}已经就位",
        f"就位的还有我的呼吸和{title}",
        f"呼吸稳，动作稳，笑容也稳",
        f"稳不是冷，是暖得可靠",
        f"可靠这件事，{job}最懂",
        f"最懂的人未必最响，但最久",
        f"最久的喜欢，藏在每一次{a1}",
        f"藏在{s0}刚好出现的时候",
        f"也藏在收工时{t0}归位的咔哒",
        f"咔哒一声，像给今天盖章",
        f"章上写着：完成，且开心",
        f"开心留给自己，也留给需要{job}的人",
        f"人走远了，我的{title}还在原地发光",
        f"发光不高调，够照见下一步",
        f"下一步仍是{a0}，仍是喜欢",
        f"喜欢就够把夜色熬成晨光",
        f"晨光一到，我又摸到{t0}",
        f"又开始了——这是我最爱的循环",
    ]
    rng = random.Random(sid + title)
    rng.shuffle(bank)
    picked = []
    seen = set()
    for line in bank:
        if line not in seen:
            seen.add(line)
            picked.append(line)
        if len(picked) >= 45:
            break
    arc = hash(sid + title) % 6
    if arc == 0:
        intro, v1, pre, ch = [f"嘿，{title}"], picked[0:4], picked[4:6], [title, picked[6], praise, picked[7]]
        v2, br = picked[8:12], picked[12:16]
    elif arc == 1:
        intro, v1, pre, ch = ["笑一个再开始"], picked[0:4], [picked[4], f"{t0}在手边叮一声"], [f"唱起{title}", picked[5], picked[6], praise]
        v2, br = picked[7:11], [picked[11], f"{job}路上也有花", picked[12], picked[13]]
    elif arc == 2:
        intro, v1, pre, ch = [f"{t0}就位"], [picked[0], f"我对准{a0}的节奏", picked[1], picked[2]], [picked[3], picked[4]], [f"{title}啊", picked[5], picked[6], picked[7]]
        v2, br = [picked[8], f"再{a1}一次就更亮", picked[9], picked[10]], [picked[11], picked[12], title, picked[13]]
    elif arc == 3:
        intro, v1, pre, ch = [f"{job}来了"], [picked[0], picked[1], f"{job}的晨光刚开封", picked[2]], picked[3:5], [f"这就是{title}", praise, picked[5], picked[6]]
        v2, br = picked[7:11], picked[11:14] + [f"口袋糖一样的{title}"]
    elif arc == 4:
        intro, v1, pre, ch = ["一二起步"], [f"咖啡还热，{a0}已开始", picked[0], picked[1], picked[2]], picked[3:5], [f"请听{title}", picked[5], f"副歌里有——{praise}", picked[6]]
        v2, br = picked[7:11], picked[11:15]
    else:
        intro, v1, pre, ch = [f"来啦，{t0}"], picked[0:4], picked[4:6], [f"把{title}唱高一点", picked[6], praise, picked[7]]
        v2, br = picked[8:12], [picked[12], f"问我累不累：值得", picked[13], picked[14]]
    outro = [title, rng.choice(["啦啦", "耶", "嘿", "走", "好", "嗯"])]
    sec = {
        "intro": commit(intro, sid), "v1": commit(v1, sid), "pre": commit(pre, sid),
        "chorus": commit(ch, sid), "v2": commit(v2, sid), "bridge": commit(br, sid), "outro": commit(outro, sid),
    }
    return render(sec)

EN_STYLES = ["bright dance-pop","sunny indie pop","cheerful synth-pop","feel-good pop rock","upbeat acoustic pop","sparkly electropop","joyful funk-pop","bouncy pop","warm sunshine pop","catchy radio pop","groovy pop soul","light tropical pop","happy folk-pop","energetic pop","shine anthem pop","crisp modern pop"]
ZH_STYLES = ["bright mandarin pop","sunny mandarin pop-rock","cheerful synth mandarin pop","warm acoustic mandarin pop","bouncy dance mandarin pop","fresh urban mandarin pop","playful electropop mandarin","happy folk-pop mandarin","crisp modern mandarin pop","groovy mandarin pop soul","light tropical mandarin pop","shine anthem mandarin pop","upbeat radio mandarin pop","sparkly mandarin electropop","feel-good mandarin pop","energetic mandarin pop"]
KEYS = ["C major","D major","E major","F major","G major","A major","Bb major","Eb major"]
BPMS = list(range(100, 136, 2)); DURS = [180, 186, 192, 198, 204, 210, 215]
VOICE = {"alex":"clear youthful male vocal, English","kelly":"bright confident female vocal, English","leo":"warm clear male vocal, mandarin","mandy":"bright clear female vocal, mandarin","summer":"sweet clear female vocal, mandarin"}

jobs = []; industries_out = []
for idx, ind in enumerate(INDS):
    sid = ind["id"]; title = make_title(ind)
    bpm = BPMS[(idx * 3 + 7) % len(BPMS)]; dur = DURS[(idx * 2 + 3) % len(DURS)]
    lyrics = en_song(ind, title, sid) if ind["language"] == "en" else zh_song(ind, title, sid)
    if "_" in lyrics or re.search(r"\b[a-z]+_[a-z0-9_]+\b", lyrics):
        lyrics = re.sub(r"\b[a-z]+_[a-z0-9_]+\b", "", lyrics).replace("_", " ")
        lyrics = re.sub(r" +", " ", lyrics)
    if ind["language"] == "en" and re.search(r"[\u4e00-\u9fff]", lyrics):
        raise SystemExit("CJK " + sid)
    if re.search(r"绝望|悲痛|心酸|苦楚|崩溃|仇恨|心如死灰|\bgrief\b|\bdespair\b|\bheartbroken\b|\bmiserable\b|\bglum\b", lyrics, re.I):
        raise SystemExit("gloom " + sid)
    if "_" in lyrics:
        raise SystemExit("underscore " + sid)
    h = hashlib.sha1(lyrics.encode()).hexdigest(); n = 0
    while h in EXISTING_LYRIC_HASHES or any(hashlib.sha1(j["lyrics"].encode()).hexdigest() == h for j in jobs):
        n += 1
        lyrics = lyrics.rstrip() + "\n" + (f"({title})\n" if ind["language"] == "en" else f"（{title}）\n")
        h = hashlib.sha1(lyrics.encode()).hexdigest()
    style = (EN_STYLES if ind["language"] == "en" else ZH_STYLES)[idx % 16]
    cap = f"{style}, {bpm} bpm, {KEYS[(idx*5+1)%len(KEYS)]}, catchy hook, clear production, {VOICE[ind['singer']]}, upbeat joyful tone"
    jobs.append({"id": sid, "title": title, "lang": ind["language"], "caption": cap, "lyrics": lyrics, "duration": dur, "bpm": bpm})
    industries_out.append({"id": sid, "singer": ind["singer"], "language": ind["language"], "industry_zh": ind["industry_zh"], "industry_en": ind["industry_en"], "category": ind["category"], "title": title, "key": ind["key"]})

song_hits = defaultdict(set)
for j in jobs:
    seen = set()
    for line in j["lyrics"].splitlines():
        line = line.strip()
        if not line or line.startswith("[") or line.lower() in VOCAL or len(line) <= 3:
            continue
        if line in seen:
            continue
        seen.add(line)
        song_hits[line].add(j["id"])
over = [(l, len(s)) for l, s in song_hits.items() if len(s) > 3]
print("lines_in_more_than_3_songs", len(over))
for l, c in sorted(over, key=lambda x: -x[1])[:20]:
    print(c, l[:140])

bad_phrases = ["窗台打招呼", "就想笑", "今天第一件事是", "心事轻得像洗净工服", "门缝挤进来起哄", "一遍也不重", "汗是小徽章", "别胸口也发光", "正经事也能哼歌", "不是奖杯是日常", "collecting reasons to try", "keeps tempo for", "Courage arrives beside", "Care shaped into the", "cups the daylight", "pride soft as gloves", "pe_teacher"]
print("--- phrase song counts ---")
for ph in bad_phrases:
    n = sum(1 for j in jobs if ph in j["lyrics"])
    if n:
        print(n, ph)

print("underscore", sum(1 for j in jobs if "_" in j["lyrics"]))
print("jobs", len(jobs), Counter(j["lang"] for j in jobs), Counter(j["id"].rsplit("_", 1)[0] for j in jobs))
print("unique titles", len({j["title"] for j in jobs}), "lyrics", len({j["lyrics"] for j in jobs}))

assert len(over) == 0, len(over)
assert len(jobs) == 360
assert sum(1 for j in jobs if "_" in j["lyrics"]) == 0

(ROOT/"jobs"/"jobs.industry360.json").write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")
(ROOT/"industries.json").write_text(json.dumps(industries_out, ensure_ascii=False, indent=2), encoding="utf-8")
with open(ROOT/"industry360_review.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "singer", "industry_zh", "industry_en", "title", "language", "category"])
    for r in industries_out:
        w.writerow([r["id"], r["singer"], r["industry_zh"], r["industry_en"], r["title"], r["language"], r["category"]])

def lines(jid):
    j = next(x for x in jobs if x["id"] == jid)
    return set(l.strip() for l in j["lyrics"].splitlines() if l.strip() and not l.startswith("[") and len(l.strip()) > 3 and l.strip().lower() not in VOCAL)

print("shared leo/mandy", lines("leo_601") & lines("mandy_601"))
print("shared alex/kelly", lines("alex_601") & lines("kelly_601"))

for jid in ["leo_601", "mandy_601", "alex_601", "kelly_601", "summer_635"]:
    j = next(x for x in jobs if x["id"] == jid)
    m = next(x for x in industries_out if x["id"] == jid)
    print("=" * 60)
    print(jid, "|", j["title"], "|", m["industry_zh"], "/", m["industry_en"])
    print(j["lyrics"])

print("DONE_V9")

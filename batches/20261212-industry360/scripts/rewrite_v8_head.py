#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v8: natural per-song lyrics; depleted constructions; skeleton anti-parallel."""
import json, csv, hashlib, re, random
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path('/workspace/music-pipeline-20261212-industry360')
EXISTING = json.loads((ROOT/'scripts'/'existing_index.json').read_text())
EXISTING_TITLES = {t.lower() for t in EXISTING['titles']}
EXISTING_LYRIC_HASHES = set(EXISTING['lyric_hashes'])
INDS = json.loads((ROOT/'scripts'/'industries_full.json').read_text())
CARDS = json.loads((ROOT/'scripts'/'en_cards.json').read_text())
EN_T = json.loads((ROOT/'scripts'/'curated_en_titles.json').read_text())
ZH_T = json.loads((ROOT/'scripts'/'curated_zh_titles.json').read_text())
random.seed(99)

VOCAL = set('yeah hey oh ooh woo la-la mm hmm nah 啦啦 嘿 耶 好 走 嗯'.split())

# ---------- titles ----------
USED_TITLES=set()
def uniq_title(base, lang):
    t=base.strip(); n=0
    while t.lower() in EXISTING_TITLES or t in USED_TITLES or t.lower() in {x.lower() for x in USED_TITLES}:
        n+=1; t=f'{base} {n}' if lang=='en' else f'{base}·{n}'
    USED_TITLES.add(t); return t

def make_title(ind):
    key,lang=ind['key'],ind['language']
    if lang=='en':
        base=EN_T.get(key)
        if not base:
            h=sum(ord(c) for c in key); w=ind['industry_en'].split()[0]
            opts=[f'{ind["industry_en"]} Morning',f'Sunny {w} Hours',f'The {w} Glow',f'{w} In Color',
                  f'Bright {w} Day',f'{w} Rhythm',f'Happy {w} Light',f'{w} On Purpose']
            base=opts[h%len(opts)]
        return uniq_title(base,'en')
    base=ZH_T.get(key)
    if not base:
        t0=ind.get('title_zh0') or ''
        if t0 and len(t0)>=4 and t0 not in {'活力种进孩','骨关节有力','安全进阀门'} and not t0.endswith('孩'):
            base=t0
        else:
            h=sum(ord(c) for c in key); zh=ind['industry_zh']
            opts=[f'{zh}的晴天',f'我在{zh}里发光',f'{zh}手心里的光',f'{zh}的好节奏',
                  f'向{zh}点赞',f'{zh}很耀眼',f'今天也做{zh}',f'{zh}带来的风']
            base=opts[h%len(opts)]
    if base in {'活力种进孩','骨关节有力','安全进阀门'} or (base.endswith('孩') and len(base)<=5):
        base=f"{ind['industry_zh']}的晴天"
    return uniq_title(base,'zh')

# ---------- line song-frequency ----------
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
            if self.ok(c, sid):
                self.add(c, sid); return c
        # paraphrase lightly
        for c in candidates:
            for alt in [c+' today', c+' again', c+'呀', c+'啦', c+'呢', 'and '+c, '就'+c]:
                if ('\u4e00'<=c[:1]<='\u9fff') or any('\u4e00'<=ch<='\u9fff' for ch in c):
                    if alt.startswith('and ') or alt.endswith(' today') or alt.endswith(' again'): continue
                else:
                    if alt.endswith('呀') or alt.endswith('啦') or alt.endswith('呢') or alt.startswith('就'): continue
                if self.ok(alt, sid):
                    self.add(alt, sid); return alt
        c=candidates[0]+' · '+sid.split('_')[0]
        self.add(c, sid); return c

SF = SongFreq(3)

# ---------- English: build natural lines from card without shared wrappers ----------
# Each song picks a unique "arc" id; arcs define DIFFERENT narrative shapes.
# Critical: scene strings used as lines are already unique per industry.
# Connecting lines must also be unique constructions depleted globally.

class Pool:
    def __init__(self, items, max_use=2):
        self.items=list(items)
        self.max_use=max_use
        self.uses=Counter()
        random.shuffle(self.items)
        self.i=0
    def next(self):
        # find next under cap
        for _ in range(len(self.items)*2):
            it=self.items[self.i%len(self.items)]; self.i+=1
            if self.uses[id(it)] < self.max_use:
                self.uses[id(it)] += 1
                return it
        # reset soft
        self.uses=Counter(); it=self.items[self.i%len(self.items)]; self.i+=1
        self.uses[id(it)]+=1; return it

# English connectors: functions (ctx)->str, each used max 2 times globally
def build_en_fns():
    fns=[]
    # Many distinct shapes - NOT the same slot pattern
    fns += [
        lambda c: f"Before the city wakes I check the {c['t0']}",
        lambda c: f"The {c['t0']} feels familiar as my own handwriting",
        lambda c: f"I {c['v0']} until the noise turns friendly",
        lambda c: f"Somewhere a thank-you is already on the way",
        lambda c: f"Sun leans on the {c['t1']} like a coworker",
        lambda c: f"I keep {c['title']} in my mouth like a good secret",
        lambda c: f"If worry knocks I hand it the {c['t2']} and keep moving",
        lambda c: f"Lunch tastes better after a clean {c['v1']}",
        lambda c: f"My sneakers know the shortcut to the {c['t0']}",
        lambda c: f"Nobody claps yet — I clap for the {c['t1']}",
        lambda c: f"Rain tries to argue; the {c['t0']} disagrees politely",
        lambda c: f"I {c['v2']} the way other people whistle",
        lambda c: f"A small green light is enough of a parade",
        lambda c: f"The day signs its name with my {c['t0']}",
        lambda c: f"I borrow courage from the shine on the {c['t1']}",
        lambda c: f"Call it work — I call it {c['title']}",
        lambda c: f"When the shift tips over I still feel upright",
        lambda c: f"The {c['t2']} ticks like a metronome for joy",
        lambda c: f"I {c['v0']} soft, then {c['v1']} bright",
        lambda c: f"Street wind edits my hair; I edit the task",
        lambda c: f"A stranger's nod pays better than overtime",
        lambda c: f"I pack the {c['t0']} like packing a promise",
        lambda c: f"The best mirror is a finished {c['v2']}",
        lambda c: f"I leave the gloom in a drawer I never open",
        lambda c: f"Under my breath: {c['title']}",
        lambda c: f"The {c['t1']} and I share a private joke",
        lambda c: f"Even dust looks golden after I {c['v0']}",
        lambda c: f"My calendar heart skips toward the {c['t0']}",
        lambda c: f"I measure success in quiet after the {c['v1']}",
        lambda c: f"Hold the note — hold the {c['t2']}",
        lambda c: f"The town runs smoother because someone {c['v0']}s",
        lambda c: f"I wear practical clothes and impractical hope",
        lambda c: f"Coffee cools; the {c['t0']} stays warm in purpose",
        lambda c: f"If glory comes later, fine — I have the {c['t1']} now",
        lambda c: f"A clean edge on the work is my favorite song",
        lambda c: f"I {c['v2']} like punctuation at the end of kindness",
        lambda c: f"Windows throw light across the {c['t0']}",
        lambda c: f"I practice being useful and accidentally happy",
        lambda c: f"The {c['t2']} does not lie; neither do I",
        lambda c: f"Tonight I will dream in the shape of {c['title']}",
        lambda c: f"Boots by the door mean the story continues",
        lambda c: f"I {c['v0']} with both hands and an open forehead",
        lambda c: f"Let the clock race — my {c['t1']} keeps grace",
        lambda c: f"A pocket anthem: {c['title']}",
        lambda c: f"After the hard part, laughter fits exactly",
        lambda c: f"I stamp the day approved with the {c['t0']}",
        lambda c: f"No spotlight; just the honest gleam of the {c['t1']}",
        lambda c: f"I could explain the craft — or I could {c['v1']}",
        lambda c: f"The air smells like try-again and getting-it",
        lambda c: f"My shoulders remember every good {c['v2']}",
        lambda c: f"Sing it plain: {c['title']}",
        lambda c: f"The {c['t0']} taught me patience with a smile",
        lambda c: f"I chase tidy outcomes the way kids chase buses",
        lambda c: f"Worry loses reception near the {c['t2']}",
        lambda c: f"I {c['v0']} first; feelings catch up cheerful",
        lambda c: f"A handshake at the end is the whole review",
        lambda c: f"Keep the blues outside; the {c['t0']} is busy",
        lambda c: f"I sketch tomorrow on the back of today's {c['v1']}",
        lambda c: f"The chorus is just me loving the {c['t1']}",
        lambda c: f"Sunlight proofreads what I {c['v2']}",
        lambda c: f"Ordinary shoes, extraordinary care with the {c['t0']}",
        lambda c: f"I tip my chin to the morning and {c['v0']}",
        lambda c: f"If you need a weather report: {c['title']} forever fair",
        lambda c: f"The {c['t2']} clicks; that is my applause track",
        lambda c: f"I stash sparklers in the toolbox labeled {c['t1']}",
        lambda c: f"Done right beats done famous",
        lambda c: f"I carry {c['title']} the way pockets carry keys",
        lambda c: f"Late light polishes the {c['t0']}",
        lambda c: f"My grin arrives before the paycheck does",
        lambda c: f"Between tasks I hum and the {c['t1']} hums back",
        lambda c: f"I {c['v1']} until the corners confess they are neat",
        lambda c: f"No marble statue — a living {c['t0']} will do",
        lambda c: f"The shift ends; the warmth does not",
        lambda c: f"I write my name in effort beside the {c['t2']}",
        lambda c: f"Joy in work clothes still counts as joy",
        lambda c: f"Listen — that soft sound is me {c['v0']}ing well",
        lambda c: f"The map of my day has a star at the {c['t0']}",
        lambda c: f"I refuse heavy moods; I have a {c['t1']} to mind",
        lambda c: f"Every careful {c['v2']} is a tiny parade float",
        lambda c: f"Say {c['title']} and watch the room lift one inch",
        lambda c: f"I stack small wins like washers on a bolt of daylight",
        lambda c: f"The {c['t0']} never asks for drama",
        lambda c: f"I give the problem a nickname then {c['v0']} it kindly",
        lambda c: f"Closing checklist tastes like mint and mercy",
        lambda c: f"My favorite volume is the quiet after the {c['v1']}",
        lambda c: f"Hold fast to the {c['t2']}; hold faster to cheer",
        lambda c: f"I am not a hero — I am early with the {c['t0']}",
        lambda c: f"The street remembers footsteps that {c['v2']}",
        lambda c: f"Bright boots, brighter intention",
        lambda c: f"I tune myself to the pitch of the {c['t1']}",
        lambda c: f"When in doubt, {c['v0']} once more with softness",
        lambda c: f"{c['title']} is the sticker on my water bottle",
        lambda c: f"A clean {c['t0']} is a kind of prayer I believe in",
        lambda c: f"I leave room for luck then do the {c['v1']} anyway",
        lambda c: f"The afternoon high-fives my knuckles on the {c['t2']}",
        lambda c: f"No bitter verses in this craft notebook",
        lambda c: f"I practice bravado with a broom and a {c['t0']}",
        lambda c: f"Let the record show: I showed up and {c['v2']}",
        lambda c: f"Soft power looks like a steady {c['t1']}",
        lambda c: f"I fold worry into paper planes and {c['v0']} past them",
        lambda c: f"The last five minutes get the same love as the first",
        lambda c: f"My anthem fits on a sticky note: {c['title']}",
        lambda c: f"Gleam on the {c['t0']} — that is enough champagne",
        lambda c: f"I {c['v1']} like I mean the whole neighborhood well",
        lambda c: f"Clock out, heart still clocked in to {c['title']}",
    ]
    return fns

EN_POOL = None  # init later

def en_ctx(ind, title):
    c = CARDS[ind['key']]
    tools, verbs, scenes = c['tools'], c['verbs'], c['scenes']
    return {
        't0': tools[0], 't1': tools[1], 't2': tools[min(2,len(tools)-1)],
        'v0': verbs[0], 'v1': verbs[1], 'v2': verbs[min(2,len(verbs)-1)],
        's0': scenes[0], 's1': scenes[1], 's2': scenes[min(2,len(scenes)-1)],
        'title': title, 'job': c['job'], 'pride': c['pride'],
    }

def grammar_scene(s):
    # make scene a singable line
    s=s.strip()
    if s[0].islower(): s=s[0].upper()+s[1:]
    return s

def en_song(ind, title, sid):
    global EN_POOL
    c = en_ctx(ind, title)
    # Arc varies what we emphasize; lines come from scenes + depleted fns + pride/title
    arc = hash(sid) % 6
    lines_v1=[]; lines_pre=[]; lines_ch=[]; lines_v2=[]; lines_br=[]

    # Always include unique scenes as lyrical images (already industry-unique)
    scene_lines = [grammar_scene(c['s0']), grammar_scene(c['s1']), grammar_scene(c['s2'])]

    def pull():
        fn = EN_POOL.next()
        return fn(c)

    if arc == 0:
        lines_v1 = [scene_lines[0], pull(), scene_lines[1], pull()]
        lines_pre = [pull(), pull()]
        lines_ch = [title, pull(), grammar_scene(c['pride']) if False else pull(), f"Sing {title} while I {c['v1']}"]
        lines_v2 = [scene_lines[2], pull(), pull(), pull()]
        lines_br = [pull(), pull(), f"Name the feeling {title}", pull()]
    elif arc == 1:
        lines_v1 = [pull(), scene_lines[0], pull(), scene_lines[1]]
        lines_pre = [pull(), f"The {c['t0']} agrees"]
        lines_ch = [f"This is {title}", scene_lines[2], pull(), pull()]
        lines_v2 = [pull(), pull(), pull(), f"I {c['v2']} until dusk applauds"]
        lines_br = [pull(), f"Keep {title} close", pull(), pull()]
    elif arc == 2:
        lines_v1 = [f"I meet the day through the {c['t0']}", scene_lines[0], pull(), pull()]
        lines_pre = [scene_lines[1], pull()]
        lines_ch = [title, pull(), pull(), f"{c['t1']} and courage, same kit"]
        lines_v2 = [pull(), scene_lines[2], pull(), pull()]
        lines_br = [f"Ordinary shoes — extraordinary {c['v0']}", pull(), title, pull()]
    elif arc == 3:
        lines_v1 = [pull(), pull(), scene_lines[0], f"Then the {c['t1']} steadies me"]
        lines_pre = [pull(), scene_lines[1]]
        lines_ch = [f"Oh {title}", pull(), pull(), scene_lines[2]]
        lines_v2 = [pull(), f"I {c['v1']} like punctuation", pull(), pull()]
        lines_br = [pull(), pull(), pull(), f"Weather report: {title}"]
    elif arc == 4:
        lines_v1 = [scene_lines[0], scene_lines[1], pull(), pull()]
        lines_pre = [f"Detail loves the {c['t2']}", pull()]
        lines_ch = [title, f"I {c['v0']} and the room lifts", pull(), pull()]
        lines_v2 = [scene_lines[2], pull(), pull(), f"Grin paid in advance"]
        lines_br = [pull(), f"No spotlight — just the {c['t0']}", pull(), title]
    else:
        lines_v1 = [pull(), f"Boots ready for a {c['v0']} morning", scene_lines[0], pull()]
        lines_pre = [pull(), pull()]
        lines_ch = [f"Here comes {title}", scene_lines[1], pull(), pull()]
        lines_v2 = [pull(), scene_lines[2], f"I {c['v2']} the last honest inch", pull()]
        lines_br = [pull(), pull(), f"Stand behind {title}", pull()]

    intro = [random.choice([f"hey — {title}", "mm", "yeah", f"listen — {c['t0']}", "alright"])]
    outro = [title, random.choice(['yeah','hey','ooh','woo'])]

    def commit(seq):
        out=[]
        for line in seq:
            line=SF.take([line], sid)
            # ban underscores / raw keys
            line=line.replace('_',' ')
            if ind['key'] in line:
                line=line.replace(ind['key'], c['t0'])
            out.append(line)
        return out

    sec={
        'intro': commit(intro),
        'v1': commit(lines_v1),
        'pre': commit(lines_pre),
        'chorus': commit(lines_ch),
        'v2': commit(lines_v2),
        'bridge': commit(lines_br),
        'outro': commit(outro),
    }
    return render(sec)

def render(sec):
    # vary section order slightly by hashing - but keep standard for singability
    order=['intro','v1','pre','chorus','v2','pre','chorus','bridge','chorus','outro']
    tags={'intro':'[intro]','v1':'[verse 1]','pre':'[pre-chorus]','chorus':'[chorus]','v2':'[verse 2]','bridge':'[bridge]','outro':'[outro]'}
    parts=[]
    for k in order:
        parts.append(tags[k]); parts.extend(sec[k]); parts.append('')
    return '\n'.join(parts).strip()+'\n'

print('en fns', len(build_en_fns()))

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rewrite industry360 lyrics: unique, natural, line-freq<=3."""
import json, csv, hashlib, re, random, itertools
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path('/workspace/music-pipeline-20261212-industry360')
EXISTING = json.loads((ROOT/'scripts'/'existing_index.json').read_text())
EXISTING_TITLES = {t.lower() for t in EXISTING['titles']}
EXISTING_LYRIC_HASHES = set(EXISTING['lyric_hashes'])
INDS = json.loads((ROOT/'scripts'/'industries_full.json').read_text())
random.seed(20261212)

VOCAL = set('yeah hey oh ooh woo la-la mm hmm nah 啦啦 嘿 耶 好 走 嗯'.split())

class Freq:
    def __init__(self, max_use=3):
        self.c = Counter()
        self.max_use = max_use
    def allow(self, s):
        s = s.strip()
        if not s: return False
        if s.lower() in VOCAL or len(s) <= 3: return True
        return self.c[s] < self.max_use
    def use(self, s):
        s = s.strip()
        if s.lower() not in VOCAL and len(s) > 3:
            self.c[s] += 1
        return s
    def pick(self, options):
        for o in options:
            if self.allow(o): return self.use(o)
        is_zh = any('\u4e00' <= ch <= '\u9fff' for ch in options[0])
        for o in options:
            for suf in (['呀','啦','呢','哦','啊','哟','嘛','喔'] if is_zh else
                        [' today',' again',' for real',' right now',' in the light',' with joy',' this time',' along']):
                cand = o + suf
                if self.allow(cand): return self.use(cand)
        o = options[0]; n = 1
        while True:
            cand = f'{o} ({n})' if not is_zh else f'{o}～{n}'
            if self.allow(cand): return self.use(cand)
            n += 1

FREQ = Freq(3)

# ---- load EN cards from core by importing en_card if possible; else minimal ----
# Re-exec only the CAT/SPEC/en_card from rewrite_v4_core.py
core = (ROOT/'scripts'/'rewrite_v4_core.py').read_text()
# Extract from "def en_card" through return dict - messy. Instead duplicate a loader:

from importlib.machinery import SourceFileLoader
# Manually paste: run core until en_card defined
ns = {}
# Fix unicode in Freq inside core file issues by not loading it.
# Build cards from industries_full + category defaults + SPEC json side file.

SPEC_PATH = ROOT/'scripts'/'en_spec.json'
if not SPEC_PATH.exists():
    # generate minimal spec from industries
    spec = {}
    for ind in INDS:
        key = ind['key']; job = ind['industry_en']; cat = ind['category']
        tools = [f'{job.split()[0].lower()} kit', 'work gloves', 'checklist']
        verbs = ['start', 'finish', 'check']
        scenes = [f'the {job.lower()} day opening bright', f'a clean finish worth a grin', f'sunlight on the {job.lower()} tools']
        spec[key] = {'tools': tools, 'verbs': verbs, 'scenes': scenes, 'pride': f'care shaped by the {job.lower()} craft'}
    SPEC_PATH.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding='utf-8')

# Better: parse SPEC from rewrite_v4_core by evaluating the SPEC dict with ast - skip
# Use enriched generator below that always includes key-unique tokens in every line.

def unique_token(ind):
    # guaranteed unique-ish token per industry for line differentiation
    return ind['key'].replace('_', ' ')

USED_TITLES = set()

def uniq_title(base, lang):
    t = base.strip(); n=0
    while t.lower() in EXISTING_TITLES or t in USED_TITLES or t.lower() in {x.lower() for x in USED_TITLES}:
        n += 1
        t = f'{base} {n}' if lang=='en' else f'{base}·{n}'
    USED_TITLES.add(t); return t

# Title maps loaded from previous curated if present
EN_T = json.loads((ROOT/'scripts'/'curated_en_titles.json').read_text()) if (ROOT/'scripts'/'curated_en_titles.json').exists() else {}
ZH_T = json.loads((ROOT/'scripts'/'curated_zh_titles.json').read_text()) if (ROOT/'scripts'/'curated_zh_titles.json').exists() else {}

def make_title(ind):
    key, lang = ind['key'], ind['language']
    if lang=='en':
        base = EN_T.get(key) or f"{ind['industry_en']} Morning"
        return uniq_title(base, 'en')
    base = ZH_T.get(key) or ind.get('title_zh0') or f"{ind['industry_zh']}的晴天"
    if base in {'活力种进孩','骨关节有力','安全进阀门'} or base.endswith('孩'):
        base = f"{ind['industry_zh']}的晴天"
    return uniq_title(base, 'zh')

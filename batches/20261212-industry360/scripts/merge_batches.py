#!/usr/bin/env python3
# Merge hand-written batch JSON files; validate uniqueness. Does not generate lyrics.
import json, re, sys
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path('/workspace/music-pipeline-20261212-industry360')
EXISTING = json.loads((ROOT/'scripts'/'existing_index.json').read_text())
EXISTING_TITLES = {t.lower() for t in EXISTING['titles']}
VOCAL = set('yeah hey oh ooh woo la-la mm hmm nah 啦啦 嘿 耶 好 走 嗯 ready alright'.split())

batches = sorted((ROOT/'jobs'/'batches').glob('batch_*.json'))
jobs = []
for p in batches:
    jobs.extend(json.loads(p.read_text()))

# dedupe by id keeping last
by = {}
for j in jobs:
    by[j['id']] = j
jobs = list(by.values())

inds = json.loads((ROOT/'industries.json').read_text())
order = [r['id'] for r in inds]
jobs_sorted = []
missing = []
for i in order:
    if i in by:
        jobs_sorted.append(by[i])
    else:
        missing.append(i)

hits = defaultdict(set)
for j in jobs_sorted:
    seen=set()
    for line in j['lyrics'].splitlines():
        line=line.strip()
        if not line or line.startswith('[') or line.lower() in VOCAL or len(line)<=3: continue
        if '——' in line or '—' in line and any(j['title'] in p for p in line.split('——')):
            pass  # flag later
        if line in seen: continue
        seen.add(line)
        hits[line].add(j['id'])
over = [(l,len(s)) for l,s in hits.items() if len(s)>3]
dash_title = sum(1 for j in jobs_sorted if '——'+j['title'] in j['lyrics'] or j['lyrics'].count('——')>0)
under = sum(1 for j in jobs_sorted if '_' in j['lyrics'])

print('batches', len(batches))
print('jobs_merged', len(jobs_sorted), 'missing', len(missing))
if missing[:10]:
    print('missing_sample', missing[:10])
print('over3', len(over))
print('dash_title_songs', dash_title)
print('underscore', under)
print('unique_titles', len({j['title'] for j in jobs_sorted}))
print('title_collide_existing', sum(1 for j in jobs_sorted if j['title'].lower() in EXISTING_TITLES))
if over[:10]:
    for l,c in sorted(over, key=lambda x:-x[1])[:10]:
        print(c, l[:80])

if len(sys.argv)>1 and sys.argv[1]=='write' and len(missing)==0 and len(over)==0 and under==0:
    # refresh industries titles
    title_map = {j['id']: j['title'] for j in jobs_sorted}
    for r in inds:
        r['title'] = title_map[r['id']]
    (ROOT/'jobs'/'jobs.industry360.json').write_text(json.dumps(jobs_sorted, ensure_ascii=False, indent=2), encoding='utf-8')
    (ROOT/'industries.json').write_text(json.dumps(inds, ensure_ascii=False, indent=2), encoding='utf-8')
    import csv
    with open(ROOT/'industry360_review.csv','w',encoding='utf-8',newline='') as f:
        w=csv.writer(f); w.writerow(['id','singer','industry_zh','industry_en','title','language','category'])
        for r in inds:
            w.writerow([r['id'],r['singer'],r['industry_zh'],r['industry_en'],r['title'],r['language'],r['category']])
    print('WROTE_OFFICIAL')

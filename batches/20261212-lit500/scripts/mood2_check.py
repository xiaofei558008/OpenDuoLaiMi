import json,re,hashlib,collections
def norm(t): return re.sub(r'\s+','',(t or '')).lower()
def fp(ly):
    lines=[]
    for l in (ly or '').splitlines():
        s=l.strip()
        if not s or re.match(r'^\[.*\]$',s) or re.match(r'^[（(].*[)）]$',s): continue
        s=re.sub(r'\[[^\]]*\]','',s)
        lines.append(re.sub(r'[\s\W_]+','',s).lower())
    return hashlib.sha1('\n'.join(lines).encode()).hexdigest()
jobs=json.load(open('jobs.today.json'))
bak=json.load(open('jobs.today.json.bak-mood2'))
print('count',len(jobs),'ids unchanged',[j['id'] for j in jobs]==[j['id'] for j in bak])
print('fields ok', all(set(j)=={'id','title','lang','caption','lyrics','duration','bpm'} for j in jobs))
ids=[j['id'] for j in jobs]; titles=[norm(j['title']) for j in jobs]; fps=[fp(j['lyrics']) for j in jobs]
print('unique ids/titles/lyrics', len(set(ids)), len(set(titles)), len(set(fps)))
ext_ids=set(); ext_titles=set(); ext_fps=set()
for p in ['catalog_opendoremi.json','catalog_openduolaimi.json','/workspace/music-pipeline-20261210-rock/jobs.today.json','/workspace/music-pipeline-20261211-pop/jobs.today.json']:
    for s in json.load(open(p)):
        ext_ids.add(str(s.get('id')))
        for k in ('title','title_en'):
            if s.get(k): ext_titles.add(norm(s[k]))
        if s.get('lyrics'): ext_fps.add(fp(s['lyrics']))
print('id collisions', len(set(ids)&ext_ids))
print('title collisions', len(set(titles)&ext_titles), [j['title'] for j in jobs if norm(j['title']) in ext_titles])
print('lyric collisions', len(set(fps)&ext_fps))
# style family compare
meta=json.load(open('progress/meta_by_id.json'))
bk={j['id']:j for j in bak}
fam_changes=[]
for j in jobs:
    a=bk[j['id']]['caption'].split(',')[0]
    b=j['caption'].split(',')[0]
    strip=lambda s: re.sub(r'\b(bright|cheerful|uplifting|emotional)\b','',s.lower()).strip()
    if strip(a)!=strip(b): fam_changes.append((j['id'],a,b))
print('style family changes', fam_changes)
print('AI labels', [j['id'] for j in jobs if re.search(r'AI[- ]?(生成|generated)|虚拟歌手', j['title']+j['lyrics']+j['caption'], re.I)])

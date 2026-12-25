import json, re, time, urllib.request, urllib.parse
from pathlib import Path
songs=json.load(open('popular_songs_summary.json'))['songs']
out=Path('research/wiki2'); out.mkdir(exist_ok=True)
UA={'User-Agent':'PopularSongResearch/1.0 (python-urllib)'}
def api(lang, params):
    url=f'https://{lang}.wikipedia.org/w/api.php?'+urllib.parse.urlencode(params)
    for a in range(5):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40).read().decode())
        except Exception as e:
            time.sleep(4*(a+1))
    return {}
def clean_title(t):
    t=re.sub(r'\s*\[(From|from).*?\]','',t)
    t=re.sub(r'\s*\((from|From|Video Oficial|Lyric|Taylor’s Version|Taylor\'s Version).*?\)','',t)
    t=re.sub(r"\s*(ft\.|feat\.)\s.*",'',t, flags=re.I)
    t=re.sub(r'\s*M/V\s*$','',t)
    t=re.sub(r'^MiX - ','',t)
    t=t.strip(" '‘’「」『』")
    return t
def arts(a):
    a=re.sub(r'（.*?）|\(.*?\)','',a)
    parts=[p.strip() for p in re.split(r',|&|、|/| featuring| ft\.| and | x | X |❌', a) if p.strip()]
    return parts
def variants(t):
    v=[t]
    for f in [str.title, str.lower, str.upper, lambda s: s[:1].upper()+s[1:].lower()]:
        x=f(t)
        if x not in v: v.append(x)
    return v
cands={}
for x in songs:
    t=clean_title(x['title']); A=arts(x['artist'])
    zh = x['language']=='zh' or re.search(r'[\u4e00-\u9fff]', x['title'])
    cs=[]
    if zh:
        # strip english part for titles like "回家的路 The Long Way Home"
        tz=re.sub(r'\s*[A-Za-z].*$','',t).strip() or t
        for tt in dict.fromkeys([tz,t]):
            cs += [('zh',tt)]
            for a in A[:2]: cs += [('zh', f'{tt} ({a}歌曲)'), ('zh', f'{tt} ({a})')]
    for tt in variants(t):
        cs.append(('en', tt))
    for tt in variants(t)[:2]:
        cs.append(('en', f'{tt} (song)'))
        for a in A[:2]:
            cs.append(('en', f'{tt} ({a} song)'))
    cands[x['index']]=list(dict.fromkeys(cs))
json.dump(cands, open('research/wiki2_candidates.json','w'), ensure_ascii=False)
# batch fetch by lang
allt={}
for idx,cs in cands.items():
    for lang,t in cs: allt.setdefault(lang,set()).add(t)
results={}
for lang,ts in allt.items():
    ts=sorted(ts)
    for i in range(0,len(ts),20):
        chunk=ts[i:i+20]
        d=api(lang, {'action':'query','prop':'extracts','explaintext':'1','exintro':'1','format':'json','redirects':'1','titles':'|'.join(chunk)})
        q=d.get('query',{})
        norm={n['from']:n['to'] for n in q.get('normalized',[])}
        red={r['from']:r['to'] for r in q.get('redirects',[])}
        pages={p.get('title'):p.get('extract','') for p in q.get('pages',{}).values() if 'missing' not in p}
        for t in chunk:
            t2=norm.get(t,t); t3=red.get(t2,t2)
            if t3 in pages and pages[t3]:
                results[f'{lang}:{t}']={'page':t3,'extract':pages[t3]}
        time.sleep(0.3)
    print(lang, len(ts), flush=True)
json.dump(results, open('research/wiki2_results.json','w'), ensure_ascii=False)
print('results', len(results))

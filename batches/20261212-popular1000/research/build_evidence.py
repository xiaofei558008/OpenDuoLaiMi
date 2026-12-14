import json, re, unicodedata
from pathlib import Path
R=Path('/workspace/music-pipeline-20261212-popular1000')
RES=R/'research'
S=json.loads((R/'popular_songs_summary.json').read_text())['songs']
wm=json.loads((RES/'wiki_matched.json').read_text())
wd={}
for p in (RES/'wiki').glob('*.json'):
    j=json.load(open(p)); wd[j['index']]=j
wf={}
for p in (RES/'wiki_full').glob('*.txt'):
    wf[p.name]=p.read_text(errors='replace')

def simp_norm(s):
    s=unicodedata.normalize('NFKD', s.lower())
    s=''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9\u4e00-\u9fff]+','',s)

# traditional->simplified-ish: just compare on normalized without worrying? use a small map via opencc if available
try:
    import opencc
    cc=opencc.OpenCC('t2s')
    conv=lambda x: cc.convert(x)
except Exception:
    conv=lambda x: x

def page_ok(title, page):
    t=simp_norm(conv(title)); p=simp_norm(conv(page))
    if not t or not p: return False
    t2=re.sub(r'(live|feat.*)$','',t)
    return p.startswith(t[:max(3,min(len(t),8))]) or t.startswith(p[:max(3,min(len(p),8))]) or t in p or (t2 and t2 in p)

EV={}
notes={}
for s in S:
    i=s['index']; parts=[]
    m=wm.get(str(i))
    if m:
        fn=m['lang']+'_'+m['page'].replace('/','_')+'.txt'
        txt=wf.get(fn) or m.get('extract') or ''
        if page_ok(s['title'], m['page']):
            parts.append(('matched:'+m['lang']+':'+m['page'], txt))
        else:
            notes[i]='mismatch:'+m['page']
    j=wd.get(i)
    if j and j['title']==s['title']:
        for k,v in (j.get('pages') or {}).items():
            if v and len(v)>200 and page_ok(s['title'], k) and not any(k==pp.split(':',2)[-1] for pp,_ in parts):
                parts.append(('wiki_dir:'+j['wiki_lang']+':'+k, v))
    EV[i]={'index':i,'title':s['title'],'artist':s['artist'],'language':s['language'],'evidence':[{'src':a,'text':b[:14000]} for a,b in parts]}
json.dump(EV, open(RES/'theme_evidence_v3.json','w'), ensure_ascii=False)
print('with evidence', sum(1 for v in EV.values() if v['evidence']))
print('notes', len(notes), list(notes.items())[:20])
# zh with evidence
print('zh with ev', sum(1 for s in S if s['language']=='zh' and EV[s['index']]['evidence']), 'zh total', sum(1 for s in S if s['language']=='zh'))
for i in [6,49]:
    print(i, EV[i]['title'], [e['src'] for e in EV[i]['evidence']])

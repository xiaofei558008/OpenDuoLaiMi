#!/usr/bin/env python3
import json, os, re, time, urllib.request
import concurrent.futures as cf
from pathlib import Path
RES=Path('/workspace/music-pipeline-20261212-popular1000/research')
OUT=RES/'theme_recover_out'; OUT.mkdir(exist_ok=True)
EV=json.load(open(RES/'theme_evidence_v3.json'))
V={}
for f in (RES/'theme_verify_out').glob('b_*.json'):
    for x in json.load(open(f)): V[int(x['index'])]=x
MODEL='grok-4.20-0309-non-reasoning'
def chat(messages):
    key=os.environ['XAI_API_KEY']
    payload={'model':MODEL,'temperature':0.1,'messages':messages,'max_tokens':3000}
    req=urllib.request.Request('https://api.x.ai/v1/chat/completions',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
    last=None
    for a in range(5):
        try:
            with urllib.request.urlopen(req,timeout=240) as r: return json.loads(r.read().decode())['choices'][0]['message']['content']
        except Exception as e:
            last=e; time.sleep(3+3*a)
    raise last
def parse(text):
    raw=text.strip(); fence=chr(96)*3
    if raw.startswith(fence):
        raw=raw.split(chr(10),1)[1]; raw=raw.rsplit(fence,1)[0].strip()
        if raw.lower().startswith('json'): raw=raw[4:].strip()
    i=raw.find('['); j=raw.rfind(']')
    return json.loads(raw[i:j+1])
SYS=('Carefully re-check songs whose lyric theme was previously judged unsupported. Return JSON array of {index, supported, summary}. '
 'supported=true ONLY if the Wikipedia text itself states or clearly describes what THIS song\'s lyrics are about (subject, story, feelings, message), including short phrases like ode to, song about, lyrics deal with, the singer\'s description of the lyrics\' meaning. '
 'Do NOT count: music video plots, lyric video mentions, release/chart/award facts, production anecdotes, genre descriptions, lyrics quoted without explanation, or statements about other songs or albums. '
 'If supported, summary = one short sentence (8-25 words) in your own words saying what the lyrics are about and the mood. Chinese if row_language is zh, else English. No quotes, no quoted lyrics, no trivia. '
 'If not supported, summary empty.')
def run(bi, items):
    path=OUT/('b_%04d.json'%bi)
    if path.exists(): return
    payload=[]
    for v in items:
        ev='\n\n'.join(e['text'][:14000] for e in v['evidence'])
        payload.append({'index':v['index'],'title':v['title'],'artist':v['artist'],'row_language':v['language'],'wikipedia_text':ev})
    for a in range(3):
        try:
            arr=parse(chat([{'role':'system','content':SYS},{'role':'user','content':json.dumps(payload,ensure_ascii=False)}]))
            got={int(x['index']) for x in arr}
            if all(v['index'] in got for v in items):
                path.write_text(json.dumps(arr,ensure_ascii=False,indent=1)); return
        except Exception as e:
            print('fail',bi,e,flush=True); time.sleep(3)
    print('GIVEUP',bi,flush=True)
items=[v for v in EV.values() if v['evidence'] and not V.get(v['index'],{}).get('supported')]
B=6
batches=[items[i:i+B] for i in range(0,len(items),B)]
print('items',len(items),flush=True)
with cf.ThreadPoolExecutor(max_workers=6) as ex:
    list(ex.map(lambda t: run(*t), enumerate(batches)))
print('DONE', len(list(OUT.glob('b_*.json'))), flush=True)

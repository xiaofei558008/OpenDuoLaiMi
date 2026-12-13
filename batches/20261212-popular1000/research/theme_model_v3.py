#!/usr/bin/env python3
import json, os, re, time, sys, urllib.request, threading
import concurrent.futures as cf
from pathlib import Path
RES=Path('/workspace/music-pipeline-20261212-popular1000/research')
OUT=RES/'theme_model_out'; OUT.mkdir(exist_ok=True)
EV=json.load(open(RES/'theme_evidence_v3.json'))
MODEL='grok-4.20-0309-non-reasoning'
API='https://api.x.ai/v1/chat/completions'
BATCH=6
def chat(messages):
    key=os.environ['XAI_API_KEY']
    payload={'model':MODEL,'temperature':0.2,'messages':messages,'max_tokens':3000}
    req=urllib.request.Request(API,data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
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
SYS=('You summarize what a song\'s LYRICS are about and its mood, using ONLY the provided Wikipedia text as evidence. '
 'Return a JSON array of objects {index, summary, verified}. '
 'Rules: (1) The summary must describe the subject/story/feelings expressed in the lyrics and the mood, in your own short words (about 8-25 words). '
 '(2) If the text does not state or clearly describe what the lyrics are about, set verified=false and summary to "theme unverified" (or "主题未核实" if the row language is zh). Do NOT guess from the title, genre, artist biography, or general knowledge. '
 '(3) Never use release history, chart positions, sales/streaming statistics, awards, music-video descriptions, promotion, production anecdotes unrelated to meaning, or wiki headings. '
 '(4) Do not quote lyrics; paraphrase. No quotation marks. '
 '(5) Write in Chinese for zh rows, English otherwise. Keep it a single sentence without leading labels. '
 '(6) If evidence is about a different song/person with the same name, mark unverified.')
def run(bi, items):
    path=OUT/('b_%04d.json'%bi)
    if path.exists(): return
    payload=[]
    for v in items:
        ev='\n\n'.join('SOURCE '+e['src']+'\n'+e['text'][:12000] for e in v['evidence'])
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
items=[v for v in EV.values() if v['evidence']]
batches=[items[i:i+BATCH] for i in range(0,len(items),BATCH)]
print('items',len(items),'batches',len(batches),flush=True)
with cf.ThreadPoolExecutor(max_workers=6) as ex:
    list(ex.map(lambda t: run(*t), enumerate(batches)))
print('DONE', len(list(OUT.glob('b_*.json'))), flush=True)

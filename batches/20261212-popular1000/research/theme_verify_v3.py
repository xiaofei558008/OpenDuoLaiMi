#!/usr/bin/env python3
import json, os, re, time, urllib.request
import concurrent.futures as cf
from pathlib import Path
RES=Path('/workspace/music-pipeline-20261212-popular1000/research')
OUT=RES/'theme_verify_out'; OUT.mkdir(exist_ok=True)
EV=json.load(open(RES/'theme_evidence_v3.json'))
P1={}
for f in (RES/'theme_model_out').glob('b_*.json'):
    for x in json.load(open(f)): P1[int(x['index'])]=x
MODEL='grok-4.20-0309-non-reasoning'
API='https://api.x.ai/v1/chat/completions'
BATCH=6
def chat(messages):
    key=os.environ['XAI_API_KEY']
    payload={'model':MODEL,'temperature':0.1,'messages':messages,'max_tokens':3000}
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
SYS=('You audit candidate summaries of song lyric themes against Wikipedia text. Return JSON array of {index, supported, summary}. '
 'supported=true ONLY if the Wikipedia text itself states or clearly describes what the song lyrics are about (subject, story, feelings, message). '
 'If the candidate or your knowledge goes beyond the text, or the text only gives release history, charts, sales, awards, music video plot, production trivia, or genre, supported=false. '
 'Descriptions of the music video plot do NOT count as lyric theme unless the text says the video follows the lyrics. '
 'Statements about what the song expresses, its lyrical themes, what the singer says the song is about, or what the narrator sings about DO count. '
 'If supported, write summary: one short sentence (8-25 words) in your own words saying what the lyrics are about and the mood, using only what the text supports. '
 'Write in Chinese if row_language is zh, otherwise English. No quotation marks, no quoted lyrics, no chart/release/video trivia, no wiki headings. '
 'If not supported, summary is empty string.')
def run(bi, items):
    path=OUT/('b_%04d.json'%bi)
    if path.exists(): return
    payload=[]
    for v in items:
        ev='\n\n'.join(e['text'][:12000] for e in v['evidence'])
        payload.append({'index':v['index'],'title':v['title'],'artist':v['artist'],'row_language':v['language'],'candidate_summary':P1.get(v['index'],{}).get('summary',''),'wikipedia_text':ev})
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
with cf.ThreadPoolExecutor(max_workers=6) as ex:
    list(ex.map(lambda t: run(*t), enumerate(batches)))
print('DONE', len(list(OUT.glob('b_*.json'))), flush=True)

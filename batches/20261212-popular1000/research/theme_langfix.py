#!/usr/bin/env python3
import json, os, re, time, urllib.request, glob
import concurrent.futures as cf
from pathlib import Path
RES=Path('/workspace/music-pipeline-20261212-popular1000/research')
S={s['index']:s for s in json.load(open(RES.parent/'popular_songs_summary.json'))['songs']}
V={}; R={}
for f in (RES/'theme_verify_out').glob('b_*.json'):
    for x in json.load(open(f)): V[int(x['index'])]=x
for f in (RES/'theme_recover_out').glob('b_*.json'):
    for x in json.load(open(f)): R[int(x['index'])]=x
final={}
for i,s in S.items():
    summ=None
    if V.get(i,{}).get('supported') and V[i].get('summary'): summ=V[i]['summary']
    elif R.get(i,{}).get('supported') and R[i].get('summary'): summ=R[i]['summary']
    final[i]=summ
json.dump({str(k):v for k,v in final.items()}, open(RES/'theme_final_raw.json','w'), ensure_ascii=False, indent=1)
need=[]
for i,summ in final.items():
    if not summ: continue
    zh=S[i]['language']=='zh'
    has_cjk=bool(re.search(r'[\u4e00-\u9fff]', summ))
    spanish=bool(re.search(r'\b(la canci[oó]n|sobre|una|el|los|del|que)\b', summ, re.I)) and not has_cjk
    if zh and not has_cjk: need.append(i)
    if (not zh) and (has_cjk or spanish): need.append(i)
print('supported', sum(1 for v in final.values() if v), 'need lang fix', len(need))
MODEL='grok-4.20-0309-non-reasoning'
def chat(messages):
    key=os.environ['XAI_API_KEY']
    payload={'model':MODEL,'temperature':0.1,'messages':messages,'max_tokens':3000}
    req=urllib.request.Request('https://api.x.ai/v1/chat/completions',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
    for a in range(5):
        try:
            with urllib.request.urlopen(req,timeout=240) as r: return json.loads(r.read().decode())['choices'][0]['message']['content']
        except Exception as e:
            time.sleep(3+3*a)
    raise RuntimeError('api')
def parse(text):
    raw=text.strip(); fence=chr(96)*3
    if raw.startswith(fence):
        raw=raw.split(chr(10),1)[1]; raw=raw.rsplit(fence,1)[0].strip()
    i=raw.find('['); j=raw.rfind(']')
    return json.loads(raw[i:j+1])
def work(chunk):
    payload=[{'index':i,'target_language':'Chinese' if S[i]['language']=='zh' else 'English','summary':final[i]} for i in chunk]
    sys=('Translate each summary into the target_language, keeping meaning, brevity and mood. Do not add information. Return JSON array of {index, summary}.')
    return parse(chat([{'role':'system','content':sys},{'role':'user','content':json.dumps(payload,ensure_ascii=False)}]))
fixed={}
chunks=[need[i:i+15] for i in range(0,len(need),15)]
with cf.ThreadPoolExecutor(max_workers=5) as ex:
    for arr in ex.map(work, chunks):
        for x in arr: fixed[int(x['index'])]=x['summary']
json.dump({str(k):v for k,v in fixed.items()}, open(RES/'theme_lang_fixed.json','w'), ensure_ascii=False, indent=1)
print('fixed', len(fixed))
for i in list(fixed)[:8]: print(i, final[i], '=>', fixed[i])

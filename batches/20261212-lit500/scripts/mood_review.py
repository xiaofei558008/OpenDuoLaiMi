#!/usr/bin/env python3
import json, os, sys, time, urllib.request, concurrent.futures as cf
from pathlib import Path
ROOT=Path('/workspace/music-pipeline-20261212-lit500')
MODEL=os.environ.get('XAI_LYRIC_MODEL','grok-4.20-0309-non-reasoning')
def chat(messages, temperature=0.1):
    key=os.environ['XAI_API_KEY']
    req=urllib.request.Request('https://api.x.ai/v1/chat/completions',
        data=json.dumps({'model':MODEL,'temperature':temperature,'messages':messages}).encode(),
        headers={'Authorization':f'Bearer {key}','Content-Type':'application/json'},method='POST')
    for a in range(4):
        try:
            with urllib.request.urlopen(req, timeout=240) as r:
                return json.loads(r.read())['choices'][0]['message']['content']
        except Exception as e:
            err=e; time.sleep(3+a*3)
    raise err
def parse(text):
    raw=text.strip()
    if raw.startswith('```'):
        raw=raw.split('\n',1)[1].rsplit('```',1)[0].strip()
        if raw.lower().startswith('json'): raw=raw[4:].strip()
    i=raw.find('['); j=raw.rfind(']')
    return json.loads(raw[i:j+1])
SYS=("You are a strict music editor for a listener who says: songs are for happiness; do not make heavy, gloomy, literary-melancholy songs. "
     "Judge each song by its OVERALL mood, not isolated words (e.g. 痛快, 战斗 in a fun heroic song, or 'paints' are fine). "
     "Mark GLOOMY if the overall feeling is gloomy, oppressive, mournful, sad, wistful, bittersweet, nostalgic-sad, regretful, lonely, "
     "exhausted, quiet/slow/heavy lullaby-like reflective sadness, or is about loss, farewell, exile, emptiness, scars, memories of what is gone, "
     "fading glory, ruins, fading lights, 'only I remain', tears, longing for someone absent. "
     "A song that is bittersweet but ends hopeful can still be GLOOMY if most lines are sad or reflective. "
     "Mark CHEERFUL only if it is clearly bright, happy, playful, energetic, joyful and fun to listen to. "
     "If uncertain, mark BORDERLINE. Return a JSON array only: [{\"id\":..., \"mood\":\"CHEERFUL|BORDERLINE|GLOOMY\", \"reason\":\"short\"}]")
def review(jobs, tag):
    batches=[jobs[i:i+10] for i in range(0,len(jobs),10)]
    res={}
    def run(b):
        payload=[{'id':x['id'],'title':x['title'],'lang':x['lang'],'lyrics':x['lyrics']} for x in b]
        for a in range(4):
            try:
                out=parse(chat([{'role':'system','content':SYS},{'role':'user','content':json.dumps(payload,ensure_ascii=False)}]))
                got={o['id'] for o in out}
                if all(x['id'] in got for x in b): return out
            except Exception as e:
                pass
        if len(b)>1:
            m=len(b)//2
            return run(b[:m])+run(b[m:])
        return [{'id':b[0]['id'],'mood':'BORDERLINE','reason':'review parse failed'}]
    with cf.ThreadPoolExecutor(6) as ex:
        for out in ex.map(run,batches):
            for o in out: res[o['id']]=o
    (ROOT/'mood2'/f'review_{tag}.json').write_text(json.dumps(res,ensure_ascii=False,indent=1))
    return res
if __name__=='__main__':
    src=sys.argv[1]; tag=sys.argv[2]
    jobs=json.load(open(src))
    res=review(jobs,tag)
    from collections import Counter
    print('judged',len(res),Counter(v['mood'] for v in res.values()))
    known=['leo_201','leo_207','leo_209','leo_210','leo_217','leo_228','leo_238','leo_242','leo_255','summer_209','summer_216','summer_225','summer_241','mandy_223','mandy_224','mandy_237','mandy_253','kelly_204','kelly_217','kelly_265','kelly_267','alex_208','alex_210']
    print('known flagged', sum(1 for k in known if res.get(k,{}).get('mood')!='CHEERFUL'),'/',len(known))
    for k in known: print(k, res.get(k,{}).get('mood'), res.get(k,{}).get('reason'))

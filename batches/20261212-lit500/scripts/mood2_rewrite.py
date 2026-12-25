#!/usr/bin/env python3
import json, os, re, sys, time, hashlib, urllib.request, concurrent.futures as cf
from pathlib import Path
ROOT=Path('/workspace/music-pipeline-20261212-lit500')
MODEL=os.environ.get('XAI_LYRIC_MODEL','grok-4.20-0309-non-reasoning')
TO_REWRITE = """leo_201 leo_205 leo_207 leo_209 leo_210 leo_217 leo_218 leo_228 leo_229 leo_232 leo_238 leo_242 leo_249 leo_252 leo_255 leo_256 leo_257 leo_258 leo_265
mandy_204 mandy_205 mandy_208 mandy_210 mandy_211 mandy_212 mandy_214 mandy_223 mandy_224 mandy_227 mandy_235 mandy_237 mandy_238 mandy_241 mandy_253 mandy_256
summer_203 summer_205 summer_209 summer_216 summer_217 summer_220 summer_225 summer_228 summer_231 summer_232 summer_241 summer_253 summer_258
kelly_204 kelly_206 kelly_208 kelly_217 kelly_218 kelly_223 kelly_226 kelly_228 kelly_232 kelly_234 kelly_235 kelly_237 kelly_242 kelly_245 kelly_247 kelly_250 kelly_252 kelly_257 kelly_259 kelly_260 kelly_261 kelly_262 kelly_264 kelly_265 kelly_267 kelly_268 kelly_275
alex_202 alex_203 alex_206 alex_207 alex_208 alex_210 alex_212 alex_225 alex_229 alex_232 alex_233 alex_234 alex_242 alex_244 alex_246 alex_247 alex_250 alex_257 alex_258""".split()

def chat(messages, temperature=0.9):
    key=os.environ['XAI_API_KEY']
    req=urllib.request.Request('https://api.x.ai/v1/chat/completions',
        data=json.dumps({'model':MODEL,'temperature':temperature,'messages':messages}).encode(),
        headers={'Authorization':f'Bearer {key}','Content-Type':'application/json'},method='POST')
    last=None
    for a in range(5):
        try:
            with urllib.request.urlopen(req, timeout=240) as r:
                return json.loads(r.read())['choices'][0]['message']['content']
        except Exception as e:
            last=e; time.sleep(3+a*3)
    raise last

def parse_obj(text):
    raw=text.strip()
    if raw.startswith('```'):
        raw=raw.split('\n',1)[1].rsplit('```',1)[0].strip()
        if raw.lower().startswith('json'): raw=raw[4:].strip()
    i=raw.find('{'); j=raw.rfind('}')
    return json.loads(raw[i:j+1])

SYS=("You rewrite song lyrics so they are CHEERFUL, BRIGHT, HAPPY and FUN to listen to. "
 "The listener said: people listen to music to be happy, not to feel heavy. "
 "Keep the literary source as light inspiration only (characters, settings, playful situations), but remove all gloom: no sadness, longing for absent people, loneliness, regret, loss, farewell, exile, emptiness, scars, exhaustion, fading glory, ruins, death, tears, homesickness, guilt, darkness, oppression. "
 "Make it upbeat: celebration, dancing, friends, sunshine, humor, adventure, joy. "
 "If lang=zh write Modern Chinese only (Chinese characters; no English words). If lang=en write English only. "
 "Use section tags like [intro] [verse] [pre-chorus] [chorus] [bridge] [outro]. Keep similar length. "
 "Give a NEW cheerful title (different from the old title). No AI labels. "
 "Also give an updated caption: keep the same musical style family and instruments, but make the mood words bright/upbeat and use a major key; keep bpm unless below 96 then raise to 100-124. "
 "Return one JSON object only: {\"title\":..., \"lyrics\":..., \"caption\":..., \"bpm\":...}")

def rewrite(job, source, avoid_titles):
    user={
      'id':job['id'],'lang':job['lang'],'old_title':job['title'],'caption':job['caption'],
      'literary_source':source,'old_lyrics':job['lyrics'],
      'titles_to_avoid':avoid_titles,
    }
    return parse_obj(chat([{'role':'system','content':SYS},{'role':'user','content':json.dumps(user,ensure_ascii=False)}]))

if __name__=='__main__':
    jobs=json.load(open(ROOT/'jobs.today.json'))
    meta=json.load(open(ROOT/'progress/meta_by_id.json'))
    by={j['id']:j for j in jobs}
    print('to rewrite',len(TO_REWRITE), 'unique', len(set(TO_REWRITE)), 'missing',[i for i in TO_REWRITE if i not in by])
    outp=ROOT/'mood2'/'rewrites.json'
    done=json.load(open(outp)) if outp.exists() else {}
    todo=[i for i in TO_REWRITE if i not in done]
    def work(i):
        j=by[i]
        for a in range(3):
            try:
                r=rewrite(j, meta.get(i,{}).get('source_work',''), [])
                if r.get('title') and r.get('lyrics'):
                    return i,r,None
            except Exception as e:
                err=str(e)
        return i,None,'failed'
    with cf.ThreadPoolExecutor(6) as ex:
        for i,r,err in ex.map(work,todo):
            if r: done[i]=r; print('ok',i,by[i]['title'],'->',r['title'],flush=True)
            else: print('FAIL',i,err,flush=True)
            outp.write_text(json.dumps(done,ensure_ascii=False,indent=1))
    print('done',len(done))

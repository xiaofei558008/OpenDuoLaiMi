#!/usr/bin/env python3
import json, sys, concurrent.futures as cf
from pathlib import Path
src=open('scripts/mood2_rewrite.py').read().split("if __name__")[0]
ns={}; exec(src, ns)
SYS=ns['SYS'].replace("no sadness,","no storms, tempests, hard long voyages, falling, drowning, broken vows, pride and regret, heavy courage-through-hardship, no sadness,")
SYS+=" Stricter rule: even if the song ends with courage or hope, it must not be about storms, loneliness, a long hard voyage, falling, drowning, broken vows, regret, or hardship. Overall feeling must be happy, light and fun."
ns['SYS']=SYS
TODO="kelly_273 kelly_238 alex_237 kelly_201 kelly_205 kelly_210 kelly_222 kelly_240 kelly_243 kelly_246 kelly_256 kelly_266 alex_201 alex_204 alex_224 alex_228 alex_235 alex_236 alex_239 alex_248 leo_214 mandy_218 summer_229 summer_235".split()
jobs={j['id']:j for j in json.load(open('jobs.today.json'))}
meta=json.load(open('progress/meta_by_id.json'))
outp=Path('mood3/rewrites.json')
done=json.load(open(outp)) if outp.exists() else {}
def work(i):
    for a in range(3):
        try:
            r=ns['rewrite'](jobs[i], meta.get(i,{}).get('source_work',''), [])
            if r.get('title') and r.get('lyrics'): return i,r
        except Exception as e: pass
    return i,None
with cf.ThreadPoolExecutor(8) as ex:
    for i,r in ex.map(work,[i for i in TODO if i not in done]):
        if r: done[i]=r; print('ok',i,jobs[i]['title'],'->',r['title'])
        else: print('FAIL',i)
outp.write_text(json.dumps(done,ensure_ascii=False,indent=1))
print('total',len(done))

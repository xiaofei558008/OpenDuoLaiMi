import json, sys
sys.path.insert(0,'scripts')
import importlib.util
spec=importlib.util.spec_from_file_location('m','scripts/mood2_rewrite.py')
# avoid running main: copy functions by exec of definitions only
src=open('scripts/mood2_rewrite.py').read().split("if __name__")[0]
ns={}; exec(src, ns)
from pathlib import Path
import concurrent.futures as cf
ROOT=Path('.')
extra="leo_240 leo_268 mandy_213 mandy_239 kelly_225 kelly_241 kelly_263 alex_205".split()
jobs={j['id']:j for j in json.load(open('jobs.today.json'))}
meta=json.load(open('progress/meta_by_id.json'))
outp=ROOT/'mood2'/'rewrites.json'
done=json.load(open(outp))
def work(i):
    for a in range(3):
        try:
            r=ns['rewrite'](jobs[i], meta.get(i,{}).get('source_work',''), [])
            if r.get('title') and r.get('lyrics'): return i,r
        except Exception as e: pass
    return i,None
with cf.ThreadPoolExecutor(8) as ex:
    for i,r in ex.map(work, extra):
        if r: done[i]=r; print('ok',i,jobs[i]['title'],'->',r['title'])
        else: print('FAIL',i)
outp.write_text(json.dumps(done,ensure_ascii=False,indent=1))
print('total',len(done))

import json, time, urllib.request, urllib.parse
from pathlib import Path
m=json.load(open('research/wiki_matched.json'))
out=Path('research/wiki_full'); out.mkdir(exist_ok=True)
UA={'User-Agent':'PopularSongResearch/1.0 (python-urllib)'}
pages=sorted({(v['lang'], v['page']) for v in m.values()})
for lang,page in pages:
    fn=out/(lang+'_'+page.replace('/','_')+'.txt')
    if fn.exists(): continue
    url=f'https://{lang}.wikipedia.org/w/api.php?'+urllib.parse.urlencode({'action':'query','prop':'extracts','explaintext':'1','format':'json','redirects':'1','titles':page})
    for a in range(4):
        try:
            d=json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40).read().decode())
            txt=list(d['query']['pages'].values())[0].get('extract','')
            fn.write_text(txt); break
        except Exception as e:
            time.sleep(3*(a+1))
    time.sleep(0.15)
print('done', len(list(out.glob('*.txt'))))

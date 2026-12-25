import json, re, time, urllib.request, urllib.parse
from pathlib import Path
s=json.load(open('popular_songs_summary.json'))['songs']
out=Path('research/wiki'); out.mkdir(exist_ok=True)
UA={'User-Agent':'PopularSongResearch/1.0 (research summary; python-urllib)'}
def get(url):
    for attempt in range(4):
        try:
            req=urllib.request.Request(url, headers=UA)
            return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
        except Exception as e:
            time.sleep(3*(attempt+1)); err=e
    return {'error':str(err)}
def clean_title(t):
    t=re.sub(r'\s*\[(From|from).*?\]','',t)
    t=re.sub(r'\s*\((from|From).*?\)','',t)
    t=re.sub(r"\s*\((Taylor’s Version|Taylor's Version|Video Oficial|Lyric)\)",'',t)
    t=re.sub(r"\s*(ft\.|feat\.)\s.*",'',t, flags=re.I)
    t=t.replace('’',"'")
    return t.strip(" '‘’")
def first_artist(a):
    a=re.sub(r'（.*?）','',a)
    return re.split(r',|&|、|/| featuring| ft\.| and | x | X ', a)[0].strip()
for x in s:
    p=out/('%04d.json'%x['index'])
    if p.exists(): continue
    title=clean_title(x['title']); art=first_artist(x['artist'])
    rec={'index':x['index'],'title':x['title'],'artist':x['artist']}
    if x['language']=='zh' or re.search(r'[\u4e00-\u9fff]', x['title']):
        q=' '.join([title, art, '歌曲'])
        sr=get('https://zh.wikipedia.org/w/api.php?'+urllib.parse.urlencode({'action':'query','list':'search','srsearch':q,'format':'json','srlimit':5}))
        hits=[h['title'] for h in sr.get('query',{}).get('search',[])]
        rec['search_hits']=hits
        lang='zh'
        if not hits:
            sr=get('https://en.wikipedia.org/w/api.php?'+urllib.parse.urlencode({'action':'query','list':'search','srsearch':title+' '+art+' song','format':'json','srlimit':5}))
            hits=[h['title'] for h in sr.get('query',{}).get('search',[])]; rec['search_hits_en']=hits; lang='en'
    else:
        q=' '.join([title, art, 'song'])
        sr=get('https://en.wikipedia.org/w/api.php?'+urllib.parse.urlencode({'action':'query','list':'search','srsearch':q,'format':'json','srlimit':5}))
        hits=[h['title'] for h in sr.get('query',{}).get('search',[])]
        rec['search_hits']=hits; lang='en'
    rec['wiki_lang']=lang
    if hits:
        pages=hits[:3]
        ex=get(f'https://{lang}.wikipedia.org/w/api.php?'+urllib.parse.urlencode({'action':'query','prop':'extracts','explaintext':'1','format':'json','redirects':'1','titles':'|'.join(pages)}))
        rec['pages']={v.get('title'):v.get('extract','') for v in ex.get('query',{}).get('pages',{}).values()}
    p.write_text(json.dumps(rec,ensure_ascii=False))
    time.sleep(0.25)
print('done', len(list(out.glob('*.json'))))

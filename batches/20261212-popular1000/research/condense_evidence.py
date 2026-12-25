import json, re
from pathlib import Path
RES=Path('/workspace/music-pipeline-20261212-popular1000/research')
EV=json.load(open(RES/'theme_evidence_v3.json'))
wf={}
for p in (RES/'wiki_full').glob('*.txt'): wf[p.name]=p.read_text(errors='replace')
wm=json.load(open(RES/'wiki_matched.json'))
for i in [126,614,802,807,844,985]:
    m=wm[str(i)]
    fn=m['lang']+'_'+m['page'].replace('/','_')+'.txt'
    EV[str(i)]['evidence']=[{'src':'matched:'+m['lang']+':'+m['page'],'text':(wf.get(fn) or m['extract'])[:14000]}]

DROP=re.compile(r'(chart|commercial|music video|video|track listing|release|promotion|accolade|award|certification|personnel|credits|references|external|see also|weekly|year-end|live performance|remix|legacy|impact|controversy|formats|排行|榜|銷量|销量|音樂錄影帶|音乐录影带|MV|獎|奖|參考|参考|外部|發行|发行|宣傳|宣传|翻唱|版本|曲目)', re.I)
KEEP=re.compile(r'(composition|lyric|writing|background|meaning|theme|inspiration|recording|music and|production|analysis|interpretation|创作|創作|歌词|歌詞|內容|内容|主题|主題|简介|簡介|制作|製作|音乐|音樂)', re.I)

def condense(text):
    secs=re.split(r'\n(?==== )', text)
    out=[]
    for k,sec in enumerate(secs):
        head=sec.split('\n',1)[0] if sec.startswith('==') else ''
        if k==0 or (KEEP.search(head) and not DROP.search(head)):
            out.append(sec)
    t='\n'.join(out)
    t=re.sub(r'\n{2,}','\n',t)
    return t[:6000]

for v in EV.values():
    for e in v['evidence']:
        e['condensed']=condense(e['text'])
json.dump(EV, open(RES/'theme_evidence_v3.json','w'), ensure_ascii=False)
for i in ['101','726','100','173','857','396']:
    v=EV[i]; print('=====',i,v['title']); 
    for e in v['evidence']: print(e['src']); print(e['condensed'][:2500])
import statistics
print('avg condensed', statistics.mean(len(e['condensed']) for v in EV.values() for e in v['evidence']))
print('with ev', sum(1 for v in EV.values() if v['evidence']))

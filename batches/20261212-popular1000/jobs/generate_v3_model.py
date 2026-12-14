#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations
import concurrent.futures as cf
import threading
import hashlib, json, os, random, re, time, urllib.request, glob
from collections import Counter
from pathlib import Path

ROOT = Path('/workspace/music-pipeline-20261212-popular1000')
JOBS = ROOT / 'jobs'
PROG = ROOT / 'progress_lyrics'
PROG.mkdir(parents=True, exist_ok=True)
OUT = JOBS / 'jobs.popular1000.v3-model.json'
LOG = PROG / 'generate.log'
MODEL = os.environ.get('XAI_LYRIC_MODEL', 'grok-4.20-0309-non-reasoning')
API = 'https://api.x.ai/v1/chat/completions'
BATCH = 2
WORKERS = 5

ann = json.loads((JOBS / 'jobs.popular1000.annotated.json').read_text())
style_of = {a['id']: a.get('style_guess', 'bright feel-good pop') for a in ann}
old_ids = [j['id'] for j in json.loads((JOBS / 'jobs.popular1000.v1-template.json').read_text())]

STYLE_POOL = ['bright dance-pop','bright contemporary mandopop','bright k-pop dance','bright contemporary R&B','bright pop-rock','bright country-pop','bright synth-pop','bright latin-pop dance energy','bright hip-hop pop crossover','bright holiday cheer pop','bright indie pop','bright electronic pop']
VOCAL = {'leo':'warm clear male vocal, mandarin','mandy':'bright clear female vocal, mandarin','summer':'sweet clear female vocal, mandarin','kelly':'bright confident female vocal, English','alex':'clear youthful male vocal, English'}
KEYS = ['C major','G major','D major','A major','F major','Bb major','E major','Eb major']
CHEER_THEMES = ['weekend trip with friends', 'sunrise commute with coffee', 'beach afternoon', 'night market snacks', 'birthday surprise', 'dance class Friday', 'camping under stars', 'farmers market morning', 'roller skating rink', 'road trip playlist', 'lantern festival walk', 'bakery morning rush', 'rooftop picnic sunset', 'karaoke with coworkers', 'soccer after work', 'garden BBQ laugh', 'first day of vacation', 'city bike ride loop', 'snow day play outside', 'summer carnival tickets', 'bookstore rainy laughs', 'cooking together Sunday', 'neighborhood parade', 'sunrise hike summit', 'fireworks night bridge', 'ice cream run downtown', 'open mic night debut', 'sunny balcony breakfast', 'skateboard park tricks', 'picnic by the lake', 'ferry deck breeze', 'arcade high score', 'thrift shop treasure find', 'rooftop movie blankets', 'lemonade stand reunion', 'flower market colors', 'sunrise surf lesson', 'night bus home singing', 'paint night with friends', 'hotpot cheers winter', 'cherry blossom stroll', 'board game tournament', 'sunday brunch playlist', 'new sneakers first walk', 'golden hour photos', 'train window daydream', 'park fountain splash', 'street food alley', 'campfire marshmallows', 'pool float afternoon', 'balloon release festival', 'hiking trail playlist', 'fresh juice stall', 'carousel evening lights', 'museum free day', 'weekend pottery class', 'dog park chase', 'sunset sailboat', 'campus spring fair', 'bike to the bakery', 'midnight snack fridge raid', 'yoga on the lawn', 'kite flying hill', 'bubble tea date', 'glow stick concert crowd', 'roadside strawberry pick', 'rooftop plant watering', 'rain puddle jump', 'drive-in movie snacks', 'harbor morning jog', 'farm stay weekend', 'paper lantern making', 'bounce house kids day', 'food truck plaza', 'sunrise yoga beach', 'secondhand vinyl find', 'city overlook picnic', 'weekend pottery glaze', 'river kayak splash', 'snowman building contest', 'spring cleaning dance', 'new cafe first visit', 'friend surprise visit', 'stadium wave cheer', 'moonlit courtyard chat', 'weekend coding jam happy', 'market spice aisle', 'lime soda porch', 'maple leaf park', 'scooter downtown loop', 'photo booth stickers', 'parade float wave', 'sunrise train to coast', 'garden tomato harvest', 'bubble wand park', 'friday taco night', 'bridge lights walk', 'bookstore poetry aisle', 'lake paddleboard', 'camp lantern stories', 'new apartment housewarming', 'sunny laundry line', 'weekend mural painting', 'sunrise bakery queue', 'friendsgiving potluck', 'weekend trip with friends variation 2', 'sunrise commute with coffee variation 2', 'beach afternoon variation 2', 'night market snacks variation 2', 'birthday surprise variation 2', 'dance class Friday variation 2', 'camping under stars variation 2', 'farmers market morning variation 2', 'roller skating rink variation 2', 'road trip playlist variation 2', 'lantern festival walk variation 2', 'bakery morning rush variation 2', 'rooftop picnic sunset variation 2', 'karaoke with coworkers variation 2', 'soccer after work variation 2', 'garden BBQ laugh variation 2', 'first day of vacation variation 2', 'city bike ride loop variation 2', 'snow day play outside variation 2', 'summer carnival tickets variation 2', 'bookstore rainy laughs variation 2', 'cooking together Sunday variation 2', 'neighborhood parade variation 2', 'sunrise hike summit variation 2', 'fireworks night bridge variation 2', 'ice cream run downtown variation 2', 'open mic night debut variation 2', 'sunny balcony breakfast variation 2', 'skateboard park tricks variation 2', 'picnic by the lake variation 2', 'ferry deck breeze variation 2', 'arcade high score variation 2', 'thrift shop treasure find variation 2', 'rooftop movie blankets variation 2', 'lemonade stand reunion variation 2', 'flower market colors variation 2', 'sunrise surf lesson variation 2', 'night bus home singing variation 2', 'paint night with friends variation 2', 'hotpot cheers winter variation 2', 'cherry blossom stroll variation 2', 'board game tournament variation 2', 'sunday brunch playlist variation 2', 'new sneakers first walk variation 2', 'golden hour photos variation 2', 'train window daydream variation 2', 'park fountain splash variation 2', 'street food alley variation 2', 'campfire marshmallows variation 2', 'pool float afternoon variation 2', 'balloon release festival variation 2', 'hiking trail playlist variation 2', 'fresh juice stall variation 2', 'carousel evening lights variation 2', 'museum free day variation 2', 'weekend pottery class variation 2', 'dog park chase variation 2', 'sunset sailboat variation 2', 'campus spring fair variation 2', 'bike to the bakery variation 2', 'midnight snack fridge raid variation 2', 'yoga on the lawn variation 2', 'kite flying hill variation 2', 'bubble tea date variation 2', 'glow stick concert crowd variation 2', 'roadside strawberry pick variation 2', 'rooftop plant watering variation 2', 'rain puddle jump variation 2', 'drive-in movie snacks variation 2', 'harbor morning jog variation 2', 'farm stay weekend variation 2', 'paper lantern making variation 2', 'bounce house kids day variation 2', 'food truck plaza variation 2', 'sunrise yoga beach variation 2', 'secondhand vinyl find variation 2', 'city overlook picnic variation 2', 'weekend pottery glaze variation 2', 'river kayak splash variation 2', 'snowman building contest variation 2', 'spring cleaning dance variation 2', 'new cafe first visit variation 2', 'friend surprise visit variation 2', 'stadium wave cheer variation 2', 'moonlit courtyard chat variation 2', 'weekend coding jam happy variation 2', 'market spice aisle variation 2', 'lime soda porch variation 2', 'maple leaf park variation 2', 'scooter downtown loop variation 2', 'photo booth stickers variation 2', 'parade float wave variation 2', 'sunrise train to coast variation 2', 'garden tomato harvest variation 2', 'bubble wand park variation 2']

def log(msg):
    line = time.strftime('%Y-%m-%d %H:%M:%S ') + msg
    print(line, flush=True)
    with LOG.open('a', encoding='utf-8') as f: f.write(line + '\n')

def lyric_fp(ly):
    lines=[]
    for ln in (ly or '').splitlines():
        s=ln.strip()
        if not s or s.startswith('['): continue
        lines.append(re.sub(r'\s+', '', s.lower()))
    return hashlib.sha1('\n'.join(lines).encode()).hexdigest()

def banned(text):
    return bool(re.search(r'AI\s*生成|AI-generated|AI生成|人工智能|虚拟歌手', text or '', re.I))

def gloomy(text):
    keys = ['泪','哭','痛','分手','孤单','寂寞','绝望','心碎','葬礼','死亡','黑暗','后悔','tears','crying','heartbreak','lonely','loneliness','despair','funeral',' death','ruined',' cry ','cry,','cry.']
    s = (text or '').lower()
    return any(k.lower() in s for k in keys)


def chat(messages, temperature=0.95, timeout=240):
    key=os.environ.get('XAI_API_KEY')
    if not key: raise RuntimeError('XAI_API_KEY missing')
    payload={'model':MODEL,'temperature':temperature,'messages':messages,'max_tokens':4096}
    req=urllib.request.Request(API, data=json.dumps(payload).encode(), headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'}, method='POST')
    last=None
    for a in range(5):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data=json.loads(r.read().decode())
            return data['choices'][0]['message']['content']
        except Exception as e:
            last=e; time.sleep(3+a*3)
    raise last

def parse_json_array(text):
    raw=(text or '').strip()
    if raw.startswith(chr(96)*3):
        raw=raw.split('\n',1)[1]
        fence=chr(96)*3
        if fence in raw: raw=raw.rsplit(fence,1)[0]
        raw=raw.strip()
        if raw.lower().startswith('json'): raw=raw[4:].strip()
    i=raw.find('['); j=raw.rfind(']')
    if i>=0 and j>i: raw=raw[i:j+1]
    return json.loads(raw)

ex_titles=set(); ex_fps=set(); TITLE_LOCK=threading.Lock()
for f in glob.glob('/workspace/**/lyrics.txt', recursive=True):
    if 'popular1000' in f: continue
    try: ex_fps.add(lyric_fp(open(f, encoding='utf-8', errors='replace').read()))
    except Exception: pass
for f in glob.glob('/workspace/**/jobs*.json', recursive=True):
    if 'popular1000' in f and ('v3' in f or 'progress_lyrics' in f): continue
    try: d=json.load(open(f))
    except Exception: continue
    items=d if isinstance(d,list) else (d.get('jobs') if isinstance(d,dict) else None) or []
    if not isinstance(items,list): continue
    for j in items:
        if isinstance(j,dict):
            if j.get('title'): ex_titles.add(j['title'].strip().lower())
            if j.get('lyrics'): ex_fps.add(lyric_fp(j['lyrics']))
for t in json.loads((ROOT/'research'/'existing_ids_titles.json').read_text())['titles']:
    ex_titles.add(t.strip().lower())

done={}
for p in list(PROG.glob('batch_*.json'))+list(PROG.glob('single_*.json')):
    try:
        for j in json.loads(p.read_text()):
            done[j['id']]=j
            ex_titles.add(j['title'].strip().lower()); ex_fps.add(lyric_fp(j['lyrics']))
    except Exception: pass
log('resume done=%d'%len(done))

rng=random.Random(20261212)
bpm_map={'bright dance-pop':120,'bright contemporary mandopop':100,'bright k-pop dance':124,'bright contemporary R&B':98,'bright pop-rock':118,'bright country-pop':108,'bright synth-pop':116,'bright latin-pop dance energy':108,'bright hip-hop pop crossover':96,'bright holiday cheer pop':110,'bright indie pop':108,'bright electronic pop':122}
plan=[]
for i,sid in enumerate(old_ids):
    singer=sid.split('_')[0]
    lang='en' if singer in ('kelly','alex') else 'zh'
    style_label=style_of.get(sid, rng.choice(STYLE_POOL))
    if style_label=='other': style_label=rng.choice(STYLE_POOL)
    bpm=bpm_map.get(style_label,112)+rng.choice([-4,-2,0,2,4])
    plan.append({'id':sid,'singer':singer,'lang':lang,'style':style_label,'theme':CHEER_THEMES[i%len(CHEER_THEMES)],'bpm':bpm,'music_key':rng.choice(KEYS),'duration':rng.choice([192,198,204,210,216,222]),'slot':i})

def caption_for(p):
    return '%s, %d bpm, %s, catchy hook, clear production, %s, upbeat joyful tone'%(p['style'],p['bpm'],p['music_key'],VOCAL[p['singer']])

def request_batch(batch, avoid_titles=None):
    specs=[]
    for p in batch:
        specs.append({'id':p['id'],'lang':p['lang'],'style':p['style'],'cheerful_scene':p['theme'],'suggested_bpm':p['bpm'],'suggested_key':p['music_key'],'suggested_duration':p['duration'],'caption_hint':caption_for(p)})
    system=('You are a professional hit songwriter writing ORIGINAL cheerful pop songs. '
        'Write lyrics a real person would sing: natural phrases, concrete images, emotional through-line, memorable chorus. '
        'Do NOT assemble from repeated stock phrases or nonsense image mashups. '
        'Mood MUST be cheerful, bright, pleasant, fun. No gloom, heartbreak, loneliness, death, tears. '
        'Never copy existing famous songs. No AI labels. Output JSON array only.')
    avoid=list(avoid_titles or [])[:80]
    user={'instruction':('Write exactly %d original song objects as a JSON array. '
        'Each object keys: id, title, lang, caption, lyrics, duration, bpm. '
        'Rules: (1) If lang=zh: Modern Chinese only, no English words in title or lyrics. If lang=en: English only. '
        '(2) Use section tags [intro] [verse] [pre-chorus] [chorus] [bridge] [outro]. At least 2 verses, chorus repeats, natural bridge. '
        '(3) Title short and catchy. Avoid filler titles like Hey-comma-place-name. Avoid redundant Chinese stacking. '
        '(4) Caption: polish caption_hint lightly; keep bpm/key/vocal language. '
        '(5) Inspired only by cheerful_scene + style; invent a fresh story. '
        '(6) duration and bpm close to suggestions. (7) Every song in this batch must feel distinct. ''(8) Titles must NOT match any in avoid_titles. Invent fresh titles.')%len(specs), 'songs':specs, 'avoid_titles':avoid}
    content=chat([{'role':'system','content':system},{'role':'user','content':json.dumps(user, ensure_ascii=False)}])
    return parse_json_array(content)


def normalize_job(obj, p):
    if not isinstance(obj, dict):
        return obj
    # accept alternate key casings
    lower = {str(k).lower(): v for k, v in obj.items()}
    out = {
        'id': lower.get('id', p['id']),
        'title': lower.get('title', ''),
        'lang': lower.get('lang', p['lang']),
        'caption': lower.get('caption') or caption_for(p),
        'lyrics': lower.get('lyrics', ''),
        'duration': lower.get('duration', p['duration']),
        'bpm': lower.get('bpm', p['bpm']),
    }
    return out

def validate(obj,p):
    need=['id','title','lang','caption','lyrics','duration','bpm']
    if not isinstance(obj,dict) or any(k not in obj for k in need): return 'missing keys'
    if obj['id']!=p['id']: return 'id mismatch'
    if obj['lang']!=p['lang']: return 'lang mismatch'
    title=str(obj['title']).strip(); ly=str(obj['lyrics']).strip()
    if not title or not ly: return 'empty'
    if banned(title+ly+str(obj['caption'])): return 'banned'
    if gloomy(title+ly): return 'gloomy'
    if '第' in ly and '个好心情' in ly: return 'filler'
    if p['lang']=='zh':
        body=re.sub(r'\[[^\]]*\]','', title+'\n'+ly)
        body=re.sub(r'(?i)\b(yeah|oh|ooh|ah|la|na|hey|yo|baby)\b','', body)
        if re.search(r'[A-Za-z]{5,}', body): return 'zh has english'
    if p['lang']=='en' and re.search(r'[\u4e00-\u9fff]', title+ly): return 'en has chinese'
    with TITLE_LOCK:
        if title.lower() in ex_titles:
            suffixes = ['时光','小站','快车','派对','晨光','晚风','旅程','路口','晴天','闪闪'] if p['lang']=='zh' else [' Tonight',' Now',' Days',' Run',' Glow',' Parade',' Express',' Club',' Avenue',' Circuit']
            for suffix in suffixes:
                cand=(title+suffix).strip()
                if cand.lower() not in ex_titles:
                    obj['title']=cand
                    title=cand
                    break
            else:
                return 'title collision'

    if lyric_fp(ly) in ex_fps: return 'lyric collision'
    low = ly.lower()
    if not re.search(r'\[chorus', low) or not re.search(r'\[verse', low): return 'structure'
    if len([ln for ln in ly.splitlines() if ln.strip() and not ln.strip().startswith('[')]) < 8: return 'too short'
    try: int(obj['duration']); int(obj['bpm'])
    except Exception: return 'bad numbers'
    return None

pending=[p for p in plan if p['id'] not in done]
log('pending=%d total=%d'%(len(pending),len(plan)))
batches=[pending[i:i+BATCH] for i in range(0,len(pending),BATCH)]

def run_one(bi_batch):
    bi,batch=bi_batch
    last_err=None
    for attempt in range(4):
        try:
            with TITLE_LOCK:
                avoid=list(ex_titles)
            arr=request_batch(batch, avoid_titles=avoid)
            by_id={x.get('id'):x for x in arr if isinstance(x,dict)}
            ok=[]
            for p in batch:
                obj=by_id.get(p['id'])
                if not obj: raise ValueError('missing '+p['id'])
                obj=normalize_job(obj,p)
                err=validate(obj,p)
                if err: raise ValueError('validate %s: %s'%(p['id'],err))
                job={'id':p['id'],'title':str(obj['title']).strip(),'lang':p['lang'],'caption':str(obj['caption']).strip(),'lyrics':str(obj['lyrics']).strip(),'duration':int(obj['duration']),'bpm':int(obj['bpm'])}
                ok.append(job)
            with TITLE_LOCK:
                    for j in ok:
                        ex_titles.add(j['title'].lower()); ex_fps.add(lyric_fp(j['lyrics']))
            tmp=PROG/('batch_%04d.json.tmp'%bi); tmp.write_text(json.dumps(ok, ensure_ascii=False, indent=2)); tmp.replace(PROG/('batch_%04d.json'%bi))
            return bi, ok
        except Exception as e:
            last_err=e; time.sleep(2+attempt*2)
    log('BATCH_FAIL %d: %s'%(bi,last_err))
    return bi, []

fail_batches=[]
with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
    futs=[ex.submit(run_one,(i,b)) for i,b in enumerate(batches)]
    for fut in cf.as_completed(futs):
        bi,ok=fut.result()
        for j in ok: done[j['id']]=j
        if not ok: fail_batches.append(bi)
        if len(done)%25==0 or len(done)==len(plan):
            log('progress %d/%d fails=%d'%(len(done),len(plan),len(fail_batches)))

left=[p for p in plan if p['id'] not in done]
log('retry left=%d'%len(left))
for p in left:
    for attempt in range(5):
        try:
            with TITLE_LOCK:
                avoid=list(ex_titles)
            arr=request_batch([p], avoid_titles=avoid); obj=normalize_job(arr[0],p); obj['id']=p['id']
            err=validate(obj,p)
            if err: raise ValueError(err)
            job={'id':p['id'],'title':str(obj['title']).strip(),'lang':p['lang'],'caption':str(obj['caption']).strip(),'lyrics':str(obj['lyrics']).strip(),'duration':int(obj['duration']),'bpm':int(obj['bpm'])}
            ex_titles.add(job['title'].lower()); ex_fps.add(lyric_fp(job['lyrics'])); done[p['id']]=job
            (PROG/('single_%s.json'%p['id'])).write_text(json.dumps([job], ensure_ascii=False, indent=2))
            break
        except Exception as e:
            log('single fail %s %s'%(p['id'],e)); time.sleep(2)

final=[done[sid] for sid in old_ids if sid in done]
OUT.write_text(json.dumps(final, ensure_ascii=False, indent=2))
meta={'generated':len(final),'target':1000,'missing':[sid for sid in old_ids if sid not in done],'lang_by_singer':dict(Counter((j['id'].split('_')[0], j['lang']) for j in final)),'unique_titles':len({j['title'] for j in final}),'unique_lyrics':len({j['lyrics'] for j in final})}
(PROG/'status.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2))
log('DONE %s'%meta)
print(json.dumps(meta, ensure_ascii=False, indent=2))

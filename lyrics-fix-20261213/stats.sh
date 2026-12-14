D=$1/songs
cd $D
python3 - <<'PY'
import json,os,re,collections
c=json.load(open('catalog.json'))
st=collections.Counter(); ex=collections.defaultdict(list)
for s in c:
  i=s['id']; d=i
  lt=open(d+'/lyrics.txt',encoding='utf-8').read() if os.path.exists(d+'/lyrics.txt') else None
  has_json=os.path.exists(d+'/lyrics.json')
  if lt is None: st['no lyrics.txt']+=1; ex['no lyrics.txt'].append(i)
  elif not lt.strip(): st['empty lyrics.txt']+=1; ex['empty lyrics.txt'].append(i)
  elif lt.strip()!=(s.get('lyrics') or '').strip():
    st['catalog lyrics != lyrics.txt']+=1; ex['catalog lyrics != lyrics.txt'].append(i)
  if has_json: st['has lyrics.json']+=1
  if s.get('timed'):
    st['timed set']+=1
    p=s['timed'].lstrip('/')
    p=p[len('songs/'):] if p.startswith('songs/') else p
    if not os.path.exists(p): st['timed missing file']+=1; ex['timed missing file'].append(i)
    else:
      try:
        t=json.load(open(p))
        txt='\n'.join(l.get('text','') for l in t)
        # compare with lyrics lines excluding tags
        L=[l.strip() for l in (s.get('lyrics') or '').split('\n') if l.strip() and not re.match(r'^\[.*\]$',l.strip())]
        T=[l.strip() for l in txt.split('\n') if l.strip()]
        norm=lambda x: re.sub(r'[\W_]','',x).lower()
        if norm(''.join(L))!=norm(''.join(T)): st['timed text differs from lyrics']+=1; ex['timed text differs from lyrics'].append(i)
      except Exception as e:
        st['timed bad json']+=1
  elif has_json:
    st['lyrics.json exists but timed null']+=1; ex['lyrics.json exists but timed null'].append(i)
  # structure-only lyrics
  body=[l for l in (s.get('lyrics') or '').split('\n') if l.strip() and not re.match(r'^\[.*\]$',l.strip())]
  if not body: st['lyrics only tags']+=1; ex['lyrics only tags'].append(i)
for k,v in st.items(): print(k,v, ex[k][:12])
# file types present
fc=collections.Counter()
for s in c:
  for f in os.listdir(s['id']): fc[f]+=1
print(fc)
PY

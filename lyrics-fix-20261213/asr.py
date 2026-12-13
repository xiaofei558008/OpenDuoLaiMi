import sys,json,re,subprocess,numpy as np,difflib
from faster_whisper import WhisperModel
m=WhisperModel('medium',device='cpu',compute_type='int8',cpu_threads=8)
c={x['id']:x for x in json.load(open('new/catalog.json'))}
norm=lambda x: re.sub(r'[\W_]','',x or '').lower()
for sid in sys.argv[1:]:
  x=np.frombuffer(subprocess.run(['ffmpeg','-v','error','-i',f'audio/{sid}.opus','-ac','1','-ar','16000','-f','f32le','-'],capture_output=True).stdout,np.float32)
  segs,info=m.transcribe(x,beam_size=1,vad_filter=False)
  txt=' '.join(s.text for s in segs)
  L=norm(''.join(l for l in c[sid]['lyrics'].split('\n') if not re.match(r'^\s*\[.*\]\s*$',l)))
  A=norm(txt)
  # compare in roman? use char ratio for zh, and also check if language differs
  r=difflib.SequenceMatcher(None,L,A,autojunk=False).ratio()
  print(sid, c[sid]['title'], 'lang', info.language, 'ratio %.2f'%r)
  print('  ASR:', txt[:220].replace('\n',' '))
  print('  LYR:', ' '.join(l for l in c[sid]['lyrics'].split('\n') if not l.startswith('['))[:220])

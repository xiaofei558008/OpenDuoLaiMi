#!/usr/bin/env python3
import os, json, urllib.request
key = os.environ['XAI_API_KEY']
model = os.environ.get('XAI_LYRIC_MODEL', 'grok-4.20-0309-non-reasoning')
user = {
 'instruction': 'Write exactly 2 original song objects as a JSON array. Keys: id, title, lang, caption, lyrics, duration, bpm. lang=en. Use section tags intro verse pre-chorus chorus bridge outro in square brackets. Cheerful only. Natural singable. Distinct.',
 'songs': [
  {'id':'alex_401','lang':'en','style':'bright dance-pop','cheerful_scene':'weekend trip with friends','suggested_bpm':120,'suggested_key':'C major','suggested_duration':210,'caption_hint':'bright dance-pop, 120 bpm'},
  {'id':'alex_402','lang':'en','style':'bright synth-pop','cheerful_scene':'sunrise commute with coffee','suggested_bpm':116,'suggested_key':'G major','suggested_duration':198,'caption_hint':'bright synth-pop, 116 bpm'}
 ]
}
payload = {'model': model, 'temperature': 0.95, 'messages': [
 {'role':'system','content':'You are a professional hit songwriter writing ORIGINAL cheerful pop songs. Output JSON array only.'},
 {'role':'user','content': json.dumps(user)}
]}
req = urllib.request.Request('https://api.x.ai/v1/chat/completions', data=json.dumps(payload).encode(), headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'}, method='POST')
with urllib.request.urlopen(req, timeout=180) as r:
    d = json.loads(r.read().decode())
content = d['choices'][0]['message']['content']
print(content[:2500])
print('---usage', d.get('usage'))
raw = content.strip()
fence = chr(96)*3
if raw.startswith(fence):
    raw = raw.split('\n', 1)[1]
    if fence in raw: raw = raw.rsplit(fence, 1)[0]
    raw = raw.strip()
    if raw.lower().startswith('json'): raw = raw[4:].strip()
i = raw.find('['); j = raw.rfind(']')
arr = json.loads(raw[i:j+1])
print('n', len(arr), 'keys0', list(arr[0].keys()))
print('title0', arr[0].get('title'))
ly = arr[0].get('lyrics', '')
print('has_verse', '[verse]' in ly.lower(), 'has_chorus', '[chorus]' in ly.lower())
print('sections', [ln for ln in ly.splitlines() if ln.strip().startswith('[')][:10])

import re, sys, subprocess, tempfile, os
from html.parser import HTMLParser
class P(HTMLParser):
    def __init__(s):
        super().__init__(); s.scripts=[]; s.cur=None
    def handle_starttag(s, tag, attrs):
        if tag=='script':
            d=dict(attrs); s.cur={'src':d.get('src'),'type':d.get('type'),'body':''}
    def handle_data(s, data):
        if s.cur is not None: s.cur['body']+=data
    def handle_endtag(s, tag):
        if tag=='script' and s.cur is not None:
            s.scripts.append(s.cur); s.cur=None
ok_all=True
for f in sys.argv[1:]:
    p=P(); p.feed(open(f,encoding='utf-8').read())
    inline=[x for x in p.scripts if not x['src']]
    res=[]
    for i,x in enumerate(inline):
        if x['type'] and x['type'] not in ('text/javascript','module','application/javascript'):
            res.append(f'#{i} skip type={x["type"]}'); continue
        with tempfile.NamedTemporaryFile('w',suffix='.mjs' if x['type']=='module' else '.js',delete=False,encoding='utf-8') as t:
            t.write(x['body']); name=t.name
        r=subprocess.run(['node','--check',name],capture_output=True,text=True)
        os.unlink(name)
        ok = r.returncode==0; ok_all &= ok
        err = '' if ok else ' '.join(l for l in r.stderr.splitlines() if 'Error' in l)[:160]
        res.append(f'#{i} len={len(x["body"])} {"OK" if ok else "FAIL "+err}')
    print(f, 'scripts total', len(p.scripts), 'inline', len(inline)); [print('  ',x) for x in res]
print('ALL_OK' if ok_all else 'SOME_FAILED')

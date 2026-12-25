#!/usr/bin/env bash
cd /workspace/music-pipeline-20261212-lit500/incremental
date '+%F %T'
ps -eo pid,etime,cmd | grep -E "loop.sh|supervisor.py|prune_stages|publish_via" | grep -v grep | cut -c1-120
echo "loop:"; tail -3 loop.log
echo "sup:"; tail -2 supervisor.log
echo "pub:"; grep -E "^2026.*(FETCH|PUBLISHED|NO_READY|CHECK_FAIL)|Traceback|Timeout" publish.log | tail -3 | cut -c1-120
python3 -c "import json;d=json.load(open('published.json'));print('published',len(d['published']),'failed',d.get('failed'))"
python3 - <<'PY'
import json, urllib.request
jobs={j['id'] for j in json.load(open('/workspace/music-pipeline-20261212-lit500/jobs.today.json'))}
for site in ('opendoremi','openduolaimi'):
    try:
        req=urllib.request.Request(f'https://{site}.com/api/v1/catalog.json', headers={'Cache-Control':'no-cache','User-Agent':'curl/8'})
        d=json.load(urllib.request.urlopen(req, timeout=40))
        ids=[s['id'] for s in d['songs']]
        print(site, 'count', d.get('count'), 'songs', len(ids), 'uniq', len(set(ids)), 'lit', len(jobs & set(ids)))
    except Exception as e:
        print(site, 'ERR', e)
PY
tail -3 prune.log 2>/dev/null
ls pipeline_complete.flag 2>/dev/null && cat pipeline_complete.flag
grep -E "FINISH|SHUTDOWN|DINGTALK" supervisor.log | tail -5

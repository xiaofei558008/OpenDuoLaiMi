#!/usr/bin/env bash
cd /workspace/music-pipeline-20261212-lit500/incremental
date '+%F %T'
echo "procs:"; ps -eo pid,etime,cmd | grep -E "watch.sh|loop.sh|supervisor.py|publish_via|scp " | grep -v grep | cut -c1-150
echo "loop:"; tail -3 loop.log
echo "sup:"; tail -3 supervisor.log
echo "pub:"; grep -E "^2026.*(PUBLISHED|FETCH|FAIL|NO_READY)|Traceback|Timeout" publish.log | tail -5 | cut -c1-140
echo "published.json:"; python3 -c "import json;d=json.load(open('published.json'));print(len(d['published']), d.get('failed'))"
echo "watch:"; grep -E "^=====|^META=|^SITE|ERR|COMPLETE|NO_GEN" ../monitor/watch.log | tail -6 | cut -c1-160
ls pipeline_complete.flag 2>/dev/null && cat pipeline_complete.flag

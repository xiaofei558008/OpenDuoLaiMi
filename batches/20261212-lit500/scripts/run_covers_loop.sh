#!/bin/bash
# Resume loop: rerun until all 500 covers verify, max 6 passes.
cd /workspace/music-pipeline-20261212-lit500
for pass in 1 2 3 4 5 6; do
  echo "$(date '+%F %T') pass $pass" >> logs/covers.log
  python3 -u scripts/lit500_covers.py >> logs/covers.log 2>&1
  n=$(python3 -c "
import json
from pathlib import Path
import sys; sys.argv=['x']
import importlib.util
s=importlib.util.spec_from_file_location('c','scripts/lit500_covers.py'); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
print(sum(1 for j in json.load(open('jobs.today.json')) if m.verify(Path('covers_new')/j['id'])))
")
  echo "$(date '+%F %T') verified after pass $pass: $n" >> logs/covers.log
  [ "$n" -ge 500 ] && break
  sleep 10
done
echo "$(date '+%F %T') loop exit" >> logs/covers.log

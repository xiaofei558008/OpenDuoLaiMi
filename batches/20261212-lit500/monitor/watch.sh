#!/usr/bin/env bash
cd /workspace/music-pipeline-20261212-lit500/monitor
while true; do
  { echo "===== $(date '+%F %T')"; timeout 170 python3 status.py 2>&1 | cut -c1-400; } >> watch.log
  if [ -f ../incremental/pipeline_complete.flag ]; then echo "COMPLETE_FLAG_SEEN $(date '+%F %T')" >> watch.log; fi
  sleep 240
done

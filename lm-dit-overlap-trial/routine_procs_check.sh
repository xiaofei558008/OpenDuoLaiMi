#!/bin/bash
echo LOOPPROC
ps -eo pid,etime,cmd | grep '[l]oop.sh' || true
echo LOOPCWD
for p in $(ps -eo pid,cmd | awk '/[l]oop.sh/ {print $1}'); do pwdx "$p" 2>/dev/null || true; done
echo LOOPTAIL
tail -3 /workspace/music-pipeline-20261212-popular1000/incremental/loop.log
echo WAITER
ps -eo pid,cmd | grep '[w]ait_and_run_trial' || true
echo END

#!/bin/bash
cd /root/autodl-tmp/opendoremi-autodl-pipeline || exit 1
mkdir -p logs out_lit500
if pgrep -f '[s]cripts/03_generate_pop.py' >/dev/null; then
  echo ALREADY_RUNNING
  pgrep -af '[s]cripts/03_generate_pop.py'
  exit 0
fi
nohup /root/autodl-tmp/ACE-Step-1.5/.venv/bin/python -u scripts/03_generate_pop.py   --config config.lit500.yaml   --jobs data/jobs.lit500.json   --live   > logs/generate_lit500.log 2>&1 &
echo GEN_PID=$!
disown || true
sleep 3
pgrep -af '[s]cripts/03_generate_pop.py' || echo NO_GEN
wc -l logs/generate_lit500.log || true
tail -20 logs/generate_lit500.log || true

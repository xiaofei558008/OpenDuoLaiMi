#!/bin/bash
cd /root/autodl-tmp/opendoremi-autodl-pipeline || exit 1
mkdir -p logs state/industry360 /root/out_space/out_industry360
ln -sfn /root/out_space/out_industry360 out_industry360
if pgrep -f '[s]cripts/03_generate_pop.py' >/dev/null; then
  echo ALREADY_RUNNING
  pgrep -af '[s]cripts/03_generate_pop.py'
  exit 0
fi
nohup /root/autodl-tmp/ACE-Step-1.5/.venv/bin/python -u scripts/03_generate_pop.py   --config config.industry360.yaml   --jobs data/jobs.industry360.json   --live   > logs/generate_industry360.log 2>&1 &
echo GEN_PID=$!
disown || true
sleep 8
pgrep -af '[s]cripts/03_generate_pop.py' || echo NO_GEN
nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader || true
tail -15 logs/generate_industry360.log || true

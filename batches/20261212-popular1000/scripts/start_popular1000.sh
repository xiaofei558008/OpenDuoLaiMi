#!/bin/bash
cd /root/autodl-tmp/opendoremi-autodl-pipeline || exit 1
mkdir -p logs /root/out_space/out_popular1000
ln -sfn /root/out_space/out_popular1000 out_popular1000
if pgrep -f '[s]cripts/03_generate_pop.py' >/dev/null; then
  echo ALREADY_RUNNING
  pgrep -af '[s]cripts/03_generate_pop.py'
  exit 0
fi
nohup /root/autodl-tmp/ACE-Step-1.5/.venv/bin/python -u scripts/03_generate_pop.py \
  --config config.popular1000.yaml \
  --jobs data/jobs.popular1000.json \
  --live \
  > logs/generate_popular1000.log 2>&1 &
echo GEN_PID=$!
disown || true
sleep 5
pgrep -af '[s]cripts/03_generate_pop.py' || echo NO_GEN
nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader || true
wc -l logs/generate_popular1000.log || true
tail -30 logs/generate_popular1000.log || true

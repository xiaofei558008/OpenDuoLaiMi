#!/usr/bin/env bash
# Remove leftover publish staging directories older than 30 minutes, keep newest 5.
set -u
prune_one() {
  local key="$1" host="$2"
  ssh -i "$key" -o StrictHostKeyChecking=no -o ConnectTimeout=20 -o BatchMode=yes "ubuntu@$host" 'bash -s' << 'REMOTE'
set -e
mapfile -t dirs < <(ls -dt /home/ubuntu/opendoremi-stage-* 2>/dev/null || true)
keep=5
i=0
removed=0
for d in "${dirs[@]}"; do
  i=$((i+1))
  if [ "$i" -le "$keep" ]; then
    continue
  fi
  if [ -n "$(find "$d" -maxdepth 0 -mmin -30 2>/dev/null)" ]; then
    continue
  fi
  rm -rf -- "$d"
  removed=$((removed+1))
done
echo "$(hostname) removed=$removed left=$(ls -d /home/ubuntu/opendoremi-stage-* 2>/dev/null | wc -l) $(df -h / | awk 'NR==2{print $4" free "$5}')"
REMOTE
}
while true; do
  echo "$(date '+%F %T') prune"
  prune_one /home/box/.ssh/oracle_a1_ed25519 129.80.198.216 || echo a1 prune failed
  prune_one /home/box/.ssh/oracle_old_ed25519 129.158.235.58 || echo old prune failed
  pub=$(python3 -c "import json;print(len(json.load(open('/workspace/music-pipeline-20261212-lit500/incremental/published.json')).get('published') or []))" 2>/dev/null || echo 0)
  if [ "$pub" -ge 500 ]; then
    echo "$(date '+%F %T') published=$pub stop"
    break
  fi
  sleep 900
done

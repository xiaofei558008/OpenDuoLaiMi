#!/bin/bash
set -e
OUT=/root/autodl-tmp/opendoremi-autodl-pipeline/out_popular1000
STAGE=/root/autodl-tmp/popular1000_batch_stage
TAR=/root/autodl-tmp/popular1000_batch.tar
STATUS=/root/autodl-tmp/popular1000_batch.status
rm -rf "$STAGE" "$TAR" "$STATUS"
mkdir -p "$STAGE"
for i in summer_598 summer_599 summer_600; do
  mkdir -p "$STAGE/$i"
  cp -f "$OUT/${i}_a.mp3" "$STAGE/$i/song.mp3"
  cp -f "$OUT/${i}_a.opus" "$STAGE/$i/song.opus"
  cp -f "$OUT/${i}.meta.json" "$STAGE/$i/source.meta.json" 2>/dev/null || true
done
tar cf "$TAR" -C "$STAGE" .
scp -i /root/.ssh/oracle_old_ed25519 -o StrictHostKeyChecking=no -o ConnectTimeout=20 "$TAR" ubuntu@129.158.235.58:/home/ubuntu/popular1000_batch.tar
ssh -i /root/.ssh/oracle_old_ed25519 -o StrictHostKeyChecking=no -o ConnectTimeout=20 ubuntu@129.158.235.58 "touch /home/ubuntu/popular1000_batch.ok"
rm -rf "$STAGE" "$TAR"
echo BATCH_OK > "$STATUS"

#!/bin/bash
set -e
OUT=/root/autodl-tmp/opendoremi-autodl-pipeline/out_industry360
STAGE=/root/autodl-tmp/industry360_batch_stage
TAR=/root/autodl-tmp/industry360_batch.tar
STATUS=/root/autodl-tmp/industry360_batch.status
rm -rf "$STAGE" "$TAR" "$STATUS"
mkdir -p "$STAGE"
for i in summer_666 summer_667 summer_668 summer_669 summer_670 summer_671 summer_672; do
  mkdir -p "$STAGE/$i"
  cp -f "$OUT/${i}_a.mp3" "$STAGE/$i/song.mp3"
  cp -f "$OUT/${i}_a.opus" "$STAGE/$i/song.opus"
  cp -f "$OUT/${i}.meta.json" "$STAGE/$i/source.meta.json" 2>/dev/null || true
done
tar cf "$TAR" -C "$STAGE" .
scp -i /root/.ssh/oracle_old_ed25519 -o StrictHostKeyChecking=no -o ConnectTimeout=20 "$TAR" ubuntu@129.158.235.58:/home/ubuntu/industry360_batch.tar
ssh -i /root/.ssh/oracle_old_ed25519 -o StrictHostKeyChecking=no -o ConnectTimeout=20 ubuntu@129.158.235.58 "touch /home/ubuntu/industry360_batch.ok"
rm -rf "$STAGE" "$TAR"
echo BATCH_OK > "$STATUS"

#!/bin/bash
set -e
OUT=/root/autodl-tmp/opendoremi-autodl-pipeline/out_rock
STAGE=/root/autodl-tmp/leftover51
TAR=/root/autodl-tmp/leftover51.tar
rm -rf "$STAGE" "$TAR"
mkdir -p "$STAGE"
IDS=(leo_123 leo_124 leo_131 leo_132 leo_137 leo_138 leo_141 leo_142 leo_144 leo_151 leo_155 leo_167 leo_172 leo_175 leo_180 leo_183 leo_188 leo_191 leo_194 leo_199 mandy_07 mandy_28 mandy_32 mandy_73 mandy_75 mandy_84 mandy_89 mandy_96 mandy_99 mandy_105 mandy_110 mandy_132 mandy_136 mandy_138 mandy_170 leo_140 leo_32 mandy_161 summer_144 leo_193 kelly_50 kelly_51 kelly_53 kelly_60 kelly_70 kelly_77 kelly_78 kelly_87 kelly_90 kelly_99 leo_103)
n=0
for i in "${IDS[@]}"; do
  cp -f "$OUT/${i}_a.mp3" "$OUT/${i}_a.opus" "$OUT/${i}.meta.json" "$STAGE/" || echo MISS_$i
  n=$((n+1))
done
ls "$STAGE" | wc -l
du -sh "$STAGE"
tar cf "$TAR" -C /root/autodl-tmp leftover51
ls -lh "$TAR"

#!/bin/bash
# Read-only: count live site catalogs without writing temp files (root disk may be full).
hostname; df -h / | tail -1; df -i / | tail -1
for c in /var/www/music-data/songs/catalog.json /var/www/openduolaimi-music-data/songs/catalog.json; do
  sudo test -f "$c" || continue
  echo "CAT $c $(sudo stat -c '%y %s' "$c")"
  sudo cat "$c" | python3 -c '
import json,sys
d=json.load(sys.stdin)
songs=d if isinstance(d,list) else d.get("songs",[])
ids=[str(s.get("id","")) for s in songs if isinstance(s,dict)]
S={"alex","kelly","leo","mandy","summer"}
pop=sum(1 for i in ids if len(i.split("_"))==2 and i.split("_")[0] in S and i.split("_")[1].isdigit() and 401<=int(i.split("_")[1])<=600)
print("  total",len(songs),"popular",pop)
'
done
echo STAGES $(ls -d /home/ubuntu/*-stage-* 2>/dev/null | wc -l) BAK $(ls -d /home/ubuntu/bak-music-* 2>/dev/null | wc -l)

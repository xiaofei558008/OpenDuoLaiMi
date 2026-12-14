hostname; date '+%F %T'; df -h / | tail -1
sudo find / -xdev -path '*/songs/catalog.json' 2>/dev/null | while read c; do
  echo "CAT $c $(stat -c '%y %s' "$c")"
  python3 -c '
import json,sys
d=json.load(open(sys.argv[1]))
songs=d if isinstance(d,list) else d.get("songs",[])
ids=[str(s.get("id","")) for s in songs if isinstance(s,dict)]
S={"alex","kelly","leo","mandy","summer"}
pop=sum(1 for i in ids if len(i.split("_"))==2 and i.split("_")[0] in S and i.split("_")[1].isdigit() and 401<=int(i.split("_")[1])<=600)
print("  total",len(songs),"popular",pop)
' "$c"
done
echo DIRS; ls -d /home/ubuntu/*/ 2>/dev/null
du -sh /home/ubuntu/popular1000* /home/ubuntu/bak* 2>/dev/null | tail -15

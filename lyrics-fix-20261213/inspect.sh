D=$1
ls $D | wc -l
for d in kelly_01 summer_672 mandy_629 20261025-225128-4bf5 summer_144 leo_300 alex_500; do echo "## $d"; ls -la $D/$d; done
python3 - $D/catalog.json <<'PY'
import json,sys
c=json.load(open(sys.argv[1]))
print(type(c), list(c.keys()) if isinstance(c,dict) else len(c))
items = c if isinstance(c,list) else (c.get('songs') or c.get('items'))
print(len(items))
for s in items[:2]+items[-2:]:
  print({k:(v if not isinstance(v,str) or len(v)<200 else v[:200]+'...') for k,v in s.items()})
PY

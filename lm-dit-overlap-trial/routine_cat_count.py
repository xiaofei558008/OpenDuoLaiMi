import json,sys
for p in sys.argv[1:]:
    d=json.load(open(p))
    songs=d if isinstance(d,list) else d.get("songs",[])
    ids=[str(s.get("id","")) for s in songs if isinstance(s,dict)]
    S={"alex","kelly","leo","mandy","summer"}
    pop=sum(1 for i in ids if len(i.split("_"))==2 and i.split("_")[0] in S and i.split("_")[1].isdigit() and 401<=int(i.split("_")[1])<=600)
    print(p,"total",len(songs),"popular",pop)

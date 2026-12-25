import json, time, urllib.request

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=40) as resp:
        return resp.status, resp.read()

for host in ["https://opendoremi.com", "https://openduolaimi.com"]:
    home = "?"
    try:
        home = str(fetch(host + "/")[0])
    except Exception as e:
        home = "ERR_" + type(e).__name__
    last = ""
    ok = False
    for attempt in range(4):
        try:
            cst, raw = fetch(host + "/songs/catalog.json")
            data = json.loads(raw)
            songs = data if isinstance(data, list) else data.get("songs", [])
            ids = [str(s.get("id", "")) for s in songs if isinstance(s, dict)]
            pop = 0
            for i in ids:
                parts = i.split("_")
                if len(parts) == 2 and parts[0] in {"alex","kelly","leo","mandy","summer"} and parts[1].isdigit() and 401 <= int(parts[1]) <= 600:
                    pop += 1
            print("SITE", host, "home", home, "catalog_status", cst, "catalog", len(songs), "popular_ids", pop)
            ok = True
            break
        except Exception as e:
            last = type(e).__name__
            time.sleep(3)
    if not ok:
        print("SITE", host, "home", home, "catalog_ERR", last)

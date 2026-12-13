#!/usr/bin/env python3
"""After AutoDL generation: package, optional lyric align, publish both sites, report."""
from __future__ import annotations
import datetime as dt, hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path
from PIL import Image

ROOT = Path("/workspace/music-pipeline-20261210")
STAGING = ROOT / "staging"
COVERS = ROOT / "covers"
AD = ["python3", "/workspace/autodl-deploy/ad.py"]
SINGER = {"leo":"陈乐川","mandy":"何曼伊","summer":"夏音禾","kelly":"凯莉","alex":"亚历克斯"}
AVK = {"夏音禾":"xiayinhe","陈乐川":"chenlechuan","何曼伊":"hemanyi","Callen Ashgrove":"callen_ashgrove","Sienna Varlow":"sienna_varlow","OpenDoremi":"opendoremi"}
PYNAME = {"夏音禾":"Xia Yinhe","陈乐川":"Chen Lechuan","何曼伊":"He Manyi","凯莉":"Kelly","亚历克斯":"Alex"}

def ad_run(cmd, timeout=120):
    r = subprocess.run(AD+["run", cmd, str(timeout)], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr

def ad_get(remote, local):
    subprocess.check_call(AD+["get", remote, local])

def ad_put(local, remote):
    subprocess.check_call(AD+["put", local, remote])

def singer_of(jid):
    return SINGER.get(jid.split("_",1)[0], jid.split("_",1)[0])

def make_thumb(cover, thumb):
    im = Image.open(cover).convert("RGB"); im.thumbnail((360,360), Image.LANCZOS)
    im.save(thumb, "WEBP", quality=72, method=6)

def pick_cover(jid):
    d = COVERS / jid.split("_",1)[0]
    files = sorted([p for p in d.glob("*.jpg") if not p.name.startswith("contact_sheet")])
    if not files: return None
    h = int(hashlib.md5(jid.encode()).hexdigest(), 16)
    return files[h % len(files)]

def ffprobe_dur(p):
    try:
        out = subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nk=1:nw=1",str(p)], text=True).strip()
        return int(float(out))
    except Exception:
        return None

def gen_status():
    code, out, err = ad_run("ls /root/autodl-tmp/opendoremi-autodl-pipeline/out/*.meta.json 2>/dev/null | wc -l; pgrep -f 'scripts/03_generate_pop.py' | grep -v grep | head -1 || true; tail -3 /root/autodl-tmp/logs/orchestrate.out 2>/dev/null || true", 60)
    lines = [l for l in out.strip().splitlines() if l.strip()]
    done = int(lines[0]) if lines else 0
    running = any("03_generate_pop.py" in l for l in lines)
    return done, running, out

def pull_jobs():
    local = ROOT/"jobs.today.json"
    if not local.exists():
        ad_get("/root/autodl-tmp/opendoremi-autodl-pipeline/data/jobs.today.json", str(local))
    return json.loads(local.read_text(encoding="utf-8"))

def package_from_autodl(jobs):
    """Pull each completed song audio+meta via a tar of publish_staging built on AutoDL."""
    # build staging on AutoDL then pull tarball chunks
    ad_put(str(ROOT/"package_songs_autodl.py"), "/root/autodl-tmp/package_songs_autodl.py")
    code, out, err = ad_run("/root/autodl-tmp/ACE-Step-1.5/.venv/bin/python /root/autodl-tmp/package_songs_autodl.py", 600)
    print(out)
    if code != 0:
        raise RuntimeError(f"package failed: {err}")
    # tar staging
    code, out, err = ad_run("cd /root/autodl-tmp && tar cf publish_staging.tar publish_staging && ls -lh publish_staging.tar", 600)
    print(out)
    tar_local = ROOT/"publish_staging.tar"
    ad_get("/root/autodl-tmp/publish_staging.tar", str(tar_local))
    if STAGING.exists():
        shutil.rmtree(STAGING)
    subprocess.check_call(["tar","xf",str(tar_local),"-C",str(ROOT)])
    # package_songs writes to /root/autodl-tmp/publish_staging -> extracted as ROOT/publish_staging
    src = ROOT/"publish_staging"
    if src.exists() and src != STAGING:
        if STAGING.exists(): shutil.rmtree(STAGING)
        src.rename(STAGING)
    cat = json.loads((STAGING/"new_catalog.json").read_text(encoding="utf-8"))
    return cat

def try_align(limit=0):
    """Align timed lyrics with faster-whisper where possible."""
    sys.path.insert(0, "/workspace/aimusic")
    try:
        import lyrics_align
    except Exception as e:
        print("lyrics_align import failed", e)
        return []
    songs = sorted((STAGING/"songs").iterdir()) if (STAGING/"songs").exists() else []
    songs = [d for d in songs if d.is_dir()]
    if limit: songs = songs[:limit]
    failed = []
    for i, d in enumerate(songs):
        lj = d/"lyrics.json"
        if lj.exists():
            continue
        mp3 = d/"song.mp3"; txt = d/"lyrics.txt"
        if not (mp3.exists() and txt.exists()):
            failed.append(d.name); continue
        try:
            L = lyrics_align.align(str(mp3), txt.read_text(encoding="utf-8"))
            L = lyrics_align.finalize(L, max_end=ffprobe_dur(mp3))
            if not L:
                failed.append(d.name); continue
            lj.write_text(json.dumps(L, ensure_ascii=False), encoding="utf-8")
            lyrics_align.write_lrc(L, str(d/"lyrics.lrc"))
            print("aligned", d.name, len(L))
        except Exception as e:
            print("align fail", d.name, e)
            failed.append(d.name)
    return failed

def merge_by_id(existing, new_items):
    by = {x["id"]: x for x in existing if isinstance(x, dict) and x.get("id")}
    for x in new_items:
        by[x["id"]] = x
    out, seen = [], set()
    for x in existing:
        i = x.get("id")
        if i in by and i not in seen:
            out.append(by[i]); seen.add(i)
    for x in new_items:
        i = x["id"]
        if i not in seen:
            out.append(by[i]); seen.add(i)
    return out

def mv_fields(d, S):
    return {"has_mv": False, "mv_url": None, "mv_mp4_url": None, "mv_poster": None, "mv_duration_sec": None, "mv_qualities": None, "mv": None}

def build_api(music_cat, site, lang, songs_root):
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).replace(microsecond=0).isoformat()
    ver = hashlib.sha1(json.dumps(music_cat, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
    B = f"https://{site}"
    songs = []
    for c in music_cat:
        i=c["id"]; d=songs_root/i; s=c["singer"]; en=lang=="en"
        if (d/"lyrics.json").exists():
            L=json.loads((d/"lyrics.json").read_text(encoding="utf-8"))
            (d/"lyrics_v1.json").write_text(json.dumps({"lines":[{"t":round(x["start"],2),"text":x["text"]} for x in L if x.get("text")]}, ensure_ascii=False), encoding="utf-8")
        entry={
            "id":i,
            "title":(c.get("title_en") or c["title"]) if en else c["title"],
            "title_original":c["title"],
            "singer":PYNAME.get(s,s) if en else s,
            "singer_id":AVK.get(s),
            "album":None,
            "singer_avatar":f"{B}/songs/singers/{AVK[s]}.webp" if s in AVK else None,
            "singer_avatar_small":f"{B}/songs/singers/{AVK[s]}-96.webp" if s in AVK else None,
            "cover":f"{B}/songs/{i}/cover.jpg",
            "opus_url":f"{B}/songs/{i}/song.opus" if (d/"song.opus").exists() else None,
            "mp3_url":f"{B}/songs/{i}/song.mp3",
            "duration_sec":c.get("duration"),
            "lyrics_url":f"{B}/songs/{i}/lyrics_v1.json" if (d/"lyrics.json").exists() else None,
            "lyrics_lrc_url":f"{B}/songs/{i}/lyrics.lrc" if (d/"lyrics.lrc").exists() else None,
            "mv_hls_url":None,
            **mv_fields(d, f"{B}/songs/{i}"),
            "genre":(c.get("genre_en") or c.get("genre")) if en else c.get("genre"),
            "published_at":(c.get("created") or "")[:19]+"+08:00" if c.get("created") else None,
        }
        songs.append(entry)
    return {"version":dt.date.today().isoformat()+"."+ver,"updated_at":now,"site":site,"lang":lang,"count":len(songs),"songs":songs}

def publish(packed):
    sites=[
        {"id":"opendoremi","host":"129.158.235.58","key":"/home/box/.ssh/oracle_old_ed25519","music":"/var/www/music-data","web":"/var/www/opendoremi.com","site":"opendoremi.com","lang":"en"},
        {"id":"openduolaimi","host":"129.80.198.216","key":"/home/box/.ssh/oracle_a1_ed25519","music":"/var/www/openduolaimi-music-data","web":"/var/www/openduolaimi.com","site":"openduolaimi.com","lang":"zh"},
    ]
    songs_dir = STAGING/"songs"
    ts = time.strftime("%Y%m%d%H%M%S")
    results=[]
    for site in sites:
        bak=f"~/bak-music-{ts}"
        subprocess.check_call(["ssh","-i",site["key"],"-o","StrictHostKeyChecking=no","-o","ConnectTimeout=30","-o","ServerAliveInterval=15",f"ubuntu@{site['host']}",
            f"mkdir -p {bak} && cp {site['music']}/songs/catalog.json {bak}/music-catalog.json && cp {site['web']}/api/v1/catalog.json {bak}/api-catalog.json && echo BAK_OK"])
        remote_cat = subprocess.check_output(["ssh","-i",site["key"],"-o","StrictHostKeyChecking=no","-o","ConnectTimeout=30","-o","ServerAliveInterval=15",f"ubuntu@{site['host']}",
            f"cat {site['music']}/songs/catalog.json"], text=True)
        existing=json.loads(remote_cat)
        if not isinstance(existing, list):
            raise RuntimeError(f"{site['id']} music catalog is {type(existing).__name__}, expected list")
        remote_api = subprocess.check_output(["ssh","-i",site["key"],"-o","StrictHostKeyChecking=no","-o","ConnectTimeout=30","-o","ServerAliveInterval=15",f"ubuntu@{site['host']}",
            f"cat {site['web']}/api/v1/catalog.json"], text=True)
        existing_api=json.loads(remote_api)
        if not (isinstance(existing_api, dict) and isinstance(existing_api.get("songs"), list)):
            raise RuntimeError(f"{site['id']} api catalog is not an object with songs")
        merged=merge_by_id(existing, packed)
        (songs_dir/"catalog.json").write_text(json.dumps(merged, ensure_ascii=False, indent=1), encoding="utf-8")
        # Build API entries only for newly packed songs. Old songs keep their
        # existing API objects so opus/lyrics URLs are not dropped when those
        # files are not in the local staging directory.
        fresh_api=build_api(packed, site["site"], site["lang"], songs_dir)
        merged_api_songs=merge_by_id(existing_api["songs"], fresh_api["songs"])
        api_cat=dict(existing_api)
        api_cat.update({k: fresh_api[k] for k in ("version","updated_at","site","lang")})
        api_cat["songs"]=merged_api_songs
        api_cat["count"]=len(merged_api_songs)
        api_path=STAGING/f"api_{site['id']}_catalog.json"
        api_path.write_text(json.dumps(api_cat, ensure_ascii=False, indent=1), encoding="utf-8")
        remote_stage=f"/home/ubuntu/opendoremi-stage-{ts}"
        subprocess.check_call(["ssh","-i",site["key"],"-o","StrictHostKeyChecking=no","-o","ConnectTimeout=30","-o","ServerAliveInterval=15",f"ubuntu@{site['host']}",
            f"rm -rf {remote_stage} && mkdir -p {remote_stage}/songs {remote_stage}/api"])
        # rsync-like via tar over ssh for speed
        ids=[e["id"] for e in packed]
        # create local tar of new songs + catalogs
        tar_path=STAGING/f"upload_{site['id']}.tar"
        # write id list
        subprocess.check_call(["tar","cf",str(tar_path),"-C",str(songs_dir)] + ids + ["catalog.json"])
        subprocess.check_call(["timeout","600","scp","-i",site["key"],"-o","StrictHostKeyChecking=no","-o","ConnectTimeout=30","-o","ServerAliveInterval=15","-o","ServerAliveCountMax=4",str(tar_path),str(api_path),f"ubuntu@{site['host']}:{remote_stage}/"])
        cmd=(
            f"tar xf {remote_stage}/upload_{site['id']}.tar -C {remote_stage}/songs && "
            f"cp {remote_stage}/api_{site['id']}_catalog.json {remote_stage}/api/catalog.json && "
            f"sudo mkdir -p {site['music']}/songs {site['web']}/api/v1 && "
            f"sudo cp -r {remote_stage}/songs/. {site['music']}/songs/ && "
            f"sudo cp {remote_stage}/songs/catalog.json {site['music']}/songs/catalog.json && "
            f"sudo cp {remote_stage}/api/catalog.json {site['web']}/api/v1/catalog.json && "
            f"sudo chown -R www-data:www-data {site['web']} {site['music']} && echo SYNC_OK"
        )
        out=subprocess.check_output(["ssh","-i",site["key"],"-o","StrictHostKeyChecking=no","-o","ConnectTimeout=30","-o","ServerAliveInterval=15",f"ubuntu@{site['host']}",cmd], text=True, timeout=1800)
        print(site["id"], out.strip(), "count", len(merged), "api", api_cat["count"])
        # Staging copies are only needed until the live files are in place.
        subprocess.call(["ssh","-i",site["key"],"-o","StrictHostKeyChecking=no","-o","ConnectTimeout=30",f"ubuntu@{site['host']}",
            f"rm -rf {remote_stage}"])
        results.append({"site":site["id"],"bak":bak,"music_count":len(merged),"api_count":api_cat["count"],"added":len(packed),"api_type":"object","out":out.strip()})
    return results

def try_shutdown_autodl():
    # Prefer container halt; do not touch Oracles.
    code, out, err = ad_run("sync; nohup bash -lc 'sleep 2; /sbin/shutdown -h now' >/tmp/shutdown.log 2>&1 & echo shutdown_scheduled; sleep 1; cat /tmp/shutdown.log 2>/dev/null || true", 30)
    return {"code":code,"out":out,"err":err}

if __name__ == "__main__":
    print("use as library or call functions from monitor")

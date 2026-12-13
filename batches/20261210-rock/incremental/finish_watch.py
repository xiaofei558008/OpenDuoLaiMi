#!/usr/bin/env python3
"""After today's 200 rock songs are published, replace yesterday's covers,
stop generation, shut down only the AutoDL GPU, and send one DingTalk.

Does not release the instance and does not touch the Oracle sites except to
overwrite yesterday's cover.jpg / cover_thumb.webp files.
"""
from __future__ import annotations

import json
import subprocess
import time
from datetime import datetime
from pathlib import Path

import paramiko

ROOT = Path("/workspace/music-pipeline-20261210-rock")
JOBS = ROOT / "jobs.today.json"
STATE = ROOT / "incremental" / "published.json"
COVERS_PREV = ROOT / "covers_prev"
LOG = ROOT / "incremental" / "finish_watch.log"
DONE_MARK = ROOT / "incremental" / "finish_done.flag"
PW_FILE = Path("/home/box/.secrets/autodl_ssh_password_westd")
JUMP_KEY = "/home/box/.ssh/oracle_old_ed25519"
REMOTE_OUT = "/root/autodl-tmp/opendoremi-autodl-pipeline/out_rock"
DD = "/workspace/music-pipeline-20261210/send_dingtalk.sh"

SITES = [
    {
        "name": "opendoremi",
        "host": "oracle-old",
        "music": "/var/www/music-data/songs",
        "api": "/var/www/opendoremi.com/api/v1/catalog.json",
    },
    {
        "name": "openduolaimi",
        "host": "oracle-a1",
        "music": "/var/www/openduolaimi-music-data/songs",
        "api": "/var/www/openduolaimi.com/api/v1/catalog.json",
    },
]


def log(msg: str) -> None:
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def published_ids() -> list[str]:
    if not STATE.exists():
        return []
    return list(json.loads(STATE.read_text(encoding="utf-8")).get("published") or [])


def job_ids() -> list[str]:
    return [j["id"] for j in json.loads(JOBS.read_text(encoding="utf-8"))]


def connect_ad():
    pw = PW_FILE.read_text().strip()
    key = paramiko.Ed25519Key.from_private_key_file(JUMP_KEY)
    jump = paramiko.SSHClient()
    jump.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    jump.connect("129.158.235.58", 22, "ubuntu", pkey=key, look_for_keys=False, allow_agent=False, timeout=30)
    chan = jump.get_transport().open_channel(
        "direct-tcpip", ("connect.westd.seetacloud.com", 31832), ("127.0.0.1", 0)
    )
    ad = paramiko.SSHClient()
    ad.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ad.connect(
        "connect.westd.seetacloud.com",
        31832,
        "root",
        password=pw,
        sock=chan,
        look_for_keys=False,
        allow_agent=False,
        timeout=30,
    )
    return jump, ad


def remote_status() -> tuple[int | None, bool | None, str]:
    try:
        jump, ad = connect_ad()
    except Exception as e:
        return None, None, f"connect_fail {type(e).__name__}"
    try:
        cmd = (
            f"echo META=$(ls {REMOTE_OUT}/*.meta.json 2>/dev/null | wc -l); "
            "pgrep -f '[s]cripts/03_generate_pop.py' >/dev/null && echo RUN=1 || echo RUN=0"
        )
        _, o, _ = ad.exec_command(cmd, timeout=40)
        text = o.read().decode()
    finally:
        ad.close()
        jump.close()
    meta = None
    run = None
    for ln in text.splitlines():
        if ln.startswith("META="):
            try:
                meta = int(ln.split("=", 1)[1])
            except ValueError:
                pass
        if ln.startswith("RUN="):
            run = ln.split("=", 1)[1].strip() == "1"
    return meta, run, "ok"


def site_has_ids(ids: list[str]) -> dict:
    out = {}
    for site in SITES:
        cmd = f"python3 - <<'PY'\nimport json\nfrom pathlib import Path\nd=json.loads(Path('{site['api']}').read_text())\nsongs=d['songs'] if isinstance(d, dict) else d\nhave={{s.get('id') for s in songs}}\nprint(type(d).__name__, d.get('count') if isinstance(d, dict) else len(songs), len(songs))\nPY"
        try:
            raw = subprocess.check_output(
                ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", site["host"], cmd],
                text=True,
                timeout=60,
            ).strip()
        except Exception as e:
            out[site["name"]] = {"ok": False, "error": type(e).__name__}
            continue
        # second pass: missing ids via python locally after scp? use remote python with ids file
        out[site["name"]] = {"raw": raw}
    return out


def missing_on_sites(ids: list[str]) -> dict[str, list[str]]:
    payload = json.dumps(ids)
    result = {}
    for site in SITES:
        remote_py = f"""
import json
from pathlib import Path
ids=json.loads({payload!r})
d=json.loads(Path({site['api']!r}).read_text())
songs=d['songs'] if isinstance(d, dict) else d
have={{s.get('id') for s in songs}}
missing=[i for i in ids if i not in have]
print(json.dumps({{"type": type(d).__name__, "count": d.get("count") if isinstance(d, dict) else len(songs), "n": len(songs), "missing": missing}}))
"""
        try:
            raw = subprocess.check_output(
                ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=25", site["host"], "python3", "-"],
                input=remote_py,
                text=True,
                timeout=80,
            )
            result[site["name"]] = json.loads(raw.strip().splitlines()[-1])
        except Exception as e:
            result[site["name"]] = {"error": f"{type(e).__name__}: {e}"}
    return result


def stop_generation() -> str:
    try:
        jump, ad = connect_ad()
    except Exception as e:
        return f"stop_connect_fail {type(e).__name__}"
    try:
        _, o, _ = ad.exec_command(
            "pkill -f '[s]cripts/03_generate_pop.py' || true; sleep 1; "
            "pgrep -f '[s]cripts/03_generate_pop.py' >/dev/null && echo STILL_RUNNING || echo GEN_STOPPED",
            timeout=30,
        )
        return o.read().decode().strip()
    finally:
        ad.close()
        jump.close()


def shutdown_autodl() -> str:
    try:
        jump, ad = connect_ad()
    except Exception as e:
        return f"shutdown_connect_fail {type(e).__name__}"
    try:
        _, o, _ = ad.exec_command(
            "sync; nohup /sbin/shutdown -h now >/tmp/shutdown.log 2>&1 & echo shutdown_sent",
            timeout=30,
        )
        sent = o.read().decode().strip()
    except Exception as e:
        sent = f"shutdown_send_fail {type(e).__name__}"
    finally:
        try:
            ad.close()
        except Exception:
            pass
        try:
            jump.close()
        except Exception:
            pass
    time.sleep(25)
    meta, run, st = remote_status()
    if st != "ok":
        return f"{sent}; 随后探测不可达（视为已关机或断连）。未 release。"
    return f"{sent}; 随后仍可连上 meta={meta} run={run}。未 release。可能仍在计费。"


def replace_yesterday_covers() -> str:
    prev_ids = sorted(p.name for p in COVERS_PREV.iterdir() if p.is_dir() and (p / "cover.jpg").exists())
    today = set(job_ids())
    overlap = [i for i in prev_ids if i in today]
    if overlap:
        return f"ABORT overlap {len(overlap)}"
    notes = []
    for site in SITES:
        stage = f"/tmp/covers_prev_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        tar_path = ROOT / "incremental" / f"covers_prev_{site['name']}.tar"
        # pack id/cover.jpg and thumb
        members = []
        for i in prev_ids:
            if (COVERS_PREV / i / "cover.jpg").exists():
                members.append(f"{i}/cover.jpg")
            if (COVERS_PREV / i / "cover_thumb.webp").exists():
                members.append(f"{i}/cover_thumb.webp")
        subprocess.check_call(["tar", "cf", str(tar_path), "-C", str(COVERS_PREV)] + members)
        subprocess.check_call(
            ["ssh", "-o", "BatchMode=yes", site["host"], f"rm -rf {stage} && mkdir -p {stage}"],
            timeout=40,
        )
        subprocess.check_call(
            ["scp", "-o", "BatchMode=yes", str(tar_path), f"{site['host']}:{stage}/covers.tar"],
            timeout=300,
        )
        remote = (
            f"tar xf {stage}/covers.tar -C {stage} && "
            f"sudo cp -r {stage}/. {site['music']}/ && "
            f"sudo rm -f {site['music']}/covers.tar && "
            f"sudo chown -R www-data:www-data {site['music']} && "
            f"echo COPIED"
        )
        out = subprocess.check_output(["ssh", "-o", "BatchMode=yes", site["host"], remote], text=True, timeout=300)
        notes.append(f"{site['name']} {out.strip()} ids={len(prev_ids)}")
    return "; ".join(notes)


def send_ding(body: str) -> str:
    md = ROOT / "incremental" / "finish_dd.md"
    md.write_text(body, encoding="utf-8")
    try:
        out = subprocess.check_output([DD, str(md), "OpenDoremi 摇滚200首"], text=True, timeout=60)
        return out.strip()
    except Exception as e:
        return f"ding_fail {type(e).__name__}: {e}"


def sync_publish() -> str:
    """Publish any generated-and-covered songs before the GPU is shut down."""
    try:
        out = subprocess.check_output(
            ["python3", str(ROOT / "incremental" / "publish_ready.py")],
            text=True,
            stderr=subprocess.STDOUT,
            timeout=1800,
        )
        return out.strip()[-1500:]
    except Exception as e:
        return f"sync_publish_fail {type(e).__name__}: {e}"


def finish(reason: str) -> None:
    if DONE_MARK.exists():
        log("already finished, skip")
        return
    synced = sync_publish()
    log("sync_publish " + synced.replace("\n", " | "))
    pub = published_ids()
    jobs = job_ids()
    sites = missing_on_sites(jobs)
    log(f"finish reason={reason} published={len(pub)} sites={json.dumps(sites, ensure_ascii=False)}")
    cover_note = "昨天封面未替换"
    try:
        cover_note = replace_yesterday_covers()
    except Exception as e:
        cover_note = f"昨天封面替换失败 {type(e).__name__}: {e}"
    log("covers_prev " + cover_note)
    gen = stop_generation()
    log("stop_generation " + gen)
    shut = shutdown_autodl()
    log("shutdown " + shut)
    body = "\n".join(
        [
            "### OpenDoremi 摇滚 200 首",
            "",
            f"- 时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}（北京时间）",
            f"- 结束原因：{reason}",
            f"- 今天已记录上线：{len(pub)} / 200",
            f"- 两站核对：{json.dumps(sites, ensure_ascii=False)}",
            f"- 昨天封面：{cover_note}",
            f"- 生成进程：{gen}",
            f"- AutoDL：{shut}",
            "- 两台 Oracle 未关机",
        ]
    )
    ding = send_ding(body)
    log("dingtalk " + ding)
    DONE_MARK.write_text(datetime.now().isoformat(), encoding="utf-8")


def main() -> None:
    log("finish_watch start")
    last_meta = None
    stall_since = time.time()
    while True:
        if DONE_MARK.exists():
            log("done mark exists, exit")
            return
        pub = published_ids()
        jobs = set(job_ids())
        pub_today = [i for i in pub if i in jobs]
        meta, run, st = remote_status()
        now = time.time()
        if meta is not None and (last_meta is None or meta > last_meta):
            last_meta = meta
            stall_since = now
        log(
            f"published={len(pub_today)} remote_meta={meta} gen_running={run} remote={st} stall_s={int(now-stall_since)}"
        )
        if len(pub_today) >= 200:
            sites = missing_on_sites(list(jobs))
            missing_any = False
            for name, info in sites.items():
                if info.get("error") or info.get("missing"):
                    missing_any = True
            if not missing_any and all(v.get("type") == "dict" for v in sites.values()):
                finish("今天 200 首已上线")
                return
            log("published state says 200 but sites not confirmed: " + json.dumps(sites, ensure_ascii=False))
        else:
            dead = run is False and st == "ok"
            if dead and (now - stall_since) > 180 and (meta or 0) < 200:
                finish(f"生成进程已退出，已生成 {meta}，已上线 {len(pub_today)}")
                return
            if run is True and (now - stall_since) > 2700:
                finish(f"生成超过 45 分钟没有新歌，已生成 {meta}，已上线 {len(pub_today)}")
                return
        time.sleep(120)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Watch lit500 generation+publish; on full completion shut down AutoDL and DingTalk once."""
from __future__ import annotations
import json, subprocess, time, traceback
from datetime import datetime
from pathlib import Path
import paramiko

ROOT = Path("/workspace/music-pipeline-20261212-lit500")
WORK = ROOT / "incremental"
STATE = WORK / "published.json"
LOG = WORK / "supervisor.log"
DONE_FLAG = WORK / "pipeline_complete.flag"
HOLD_FLAG = WORK / "hold_shutdown.flag"  # not used for lit500 finish; pop hold is separate
POP_HOLD = Path("/workspace/music-pipeline-20261211-pop/incremental/hold_shutdown.flag")
PW = Path("/home/box/.secrets/autodl_ssh_password_westc")
JUMP_KEY = "/home/box/.ssh/oracle_old_ed25519"
SEND_DT = Path("/workspace/music-pipeline-20261210/send_dingtalk.sh")
REMOTE_OUT = "/root/autodl-tmp/opendoremi-autodl-pipeline/out_lit500"
TARGET = 500
EXPECTED_TOTAL = 1306

def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

def published_count() -> int:
    if not STATE.exists():
        return 0
    return len(json.loads(STATE.read_text()).get("published") or [])

def ensure_loop() -> None:
    found = False
    out = subprocess.check_output(["bash", "-lc", "pgrep -af 'loop.sh' || true"], text=True)
    for ln in out.splitlines():
        if "loop.sh" not in ln:
            continue
        pid = ln.strip().split()[0]
        try:
            cwd = str(Path(f"/proc/{pid}/cwd").resolve())
        except Exception:
            cwd = ""
        if "music-pipeline-20261212-lit500" in cwd or "music-pipeline-20261212-lit500" in ln:
            found = True
            break
    if not found:
        log("restarting loop.sh")
        subprocess.Popen(["bash", str(WORK / "loop.sh")], cwd=str(WORK), stdout=open(WORK / "loop.nohup", "a"), stderr=subprocess.STDOUT, start_new_session=True)

def connect_ad():
    pw = PW.read_text().strip()
    key = paramiko.Ed25519Key.from_private_key_file(JUMP_KEY)
    jump = paramiko.SSHClient(); jump.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    jump.connect("129.158.235.58", 22, "ubuntu", pkey=key, look_for_keys=False, allow_agent=False, timeout=30)
    chan = jump.get_transport().open_channel("direct-tcpip", ("connect.westc.seetacloud.com", 46837), ("127.0.0.1", 0))
    ad = paramiko.SSHClient(); ad.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ad.connect("connect.westc.seetacloud.com", 46837, "root", password=pw, sock=chan, look_for_keys=False, allow_agent=False, timeout=30)
    return jump, ad

def autodl_status():
    jump = ad = None
    try:
        jump, ad = connect_ad()
        _, o, _ = ad.exec_command(
            f"echo META=$(ls {REMOTE_OUT}/*.meta.json 2>/dev/null | wc -l); "
            f"pgrep -af '[s]cripts/03_generate_pop.py' || echo NO_GEN; "
            f"nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader 2>/dev/null || true; "
            f"df -h /root/out_space /root/autodl-tmp | tail -n +1",
            timeout=60,
        )
        text = o.read().decode("utf-8", "replace")
        meta = 0
        for ln in text.splitlines():
            if ln.startswith("META="):
                meta = int(ln.split("=", 1)[1])
        gen = "NO_GEN" not in text and "03_generate_pop.py" in text
        return meta, gen, text.strip()
    finally:
        try:
            if ad: ad.close()
        except Exception:
            pass
        try:
            if jump: jump.close()
        except Exception:
            pass

def site_counts():
    out = {}
    for name, host, key, api, music in [
        ("opendoremi", "129.158.235.58", JUMP_KEY, "/var/www/opendoremi.com/api/v1/catalog.json", "/var/www/music-data/songs/catalog.json"),
        ("openduolaimi", "129.80.198.216", "/home/box/.ssh/oracle_a1_ed25519", "/var/www/openduolaimi.com/api/v1/catalog.json", "/var/www/openduolaimi-music-data/songs/catalog.json"),
    ]:
        cmd = (
            "python3 -c 'import json; a=json.load(open(\"%s\")); m=json.load(open(\"%s\")); "
            "print(type(a).__name__, a.get(\"count\") if isinstance(a,dict) else len(a), len(m) if isinstance(m,list) else m.get(\"count\"))'"
        ) % (api, music)
        text = subprocess.check_output(
            ["ssh", "-i", key, "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=20", f"ubuntu@{host}", cmd],
            text=True, timeout=60,
        ).strip()
        out[name] = text
    return out

def live_lit_count() -> dict:
    jobs = {j["id"] for j in json.loads((ROOT / "jobs.today.json").read_text())}
    result = {}
    for name, host, key, api in [
        ("opendoremi", "129.158.235.58", JUMP_KEY, "/var/www/opendoremi.com/api/v1/catalog.json"),
        ("openduolaimi", "129.80.198.216", "/home/box/.ssh/oracle_a1_ed25519", "/var/www/openduolaimi.com/api/v1/catalog.json"),
    ]:
        text = subprocess.check_output(
            ["ssh", "-i", key, "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=20", f"ubuntu@{host}",
             f"python3 -c 'import json;print(\"\\n\".join(s[\"id\"] for s in json.load(open(\"{api}\"))[\"songs\"]))'"],
            text=True, timeout=60,
        )
        ids = set(text.strip().splitlines())
        result[name] = len(jobs & ids)
        result[name + "_total"] = len(ids)
        result[name + "_dup"] = len(ids) - len(set(ids))  # set already unique; check catalog dups separately below
    # duplicate check via full catalog
    for name, host, key, api in [
        ("opendoremi", "129.158.235.58", JUMP_KEY, "/var/www/opendoremi.com/api/v1/catalog.json"),
        ("openduolaimi", "129.80.198.216", "/home/box/.ssh/oracle_a1_ed25519", "/var/www/openduolaimi.com/api/v1/catalog.json"),
    ]:
        text = subprocess.check_output(
            ["ssh", "-i", key, "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=20", f"ubuntu@{host}",
             f"python3 -c 'import json; ids=[s[\"id\"] for s in json.load(open(\"{api}\"))[\"songs\"]]; print(len(ids), len(set(ids)))'"],
            text=True, timeout=60,
        ).strip().split()
        result[name + "_raw"], result[name + "_uniq"] = int(text[0]), int(text[1])
    return result

def shutdown_autodl() -> str:
    jump = ad = None
    try:
        jump, ad = connect_ad()
        ad.exec_command("pkill -f '[s]cripts/03_generate_pop.py' || true", timeout=20)
        time.sleep(2)
        _, o, e = ad.exec_command(
            "sync; nohup bash -lc 'sleep 2; /sbin/shutdown -h now' >/tmp/shutdown.log 2>&1 & echo shutdown_scheduled; sleep 1; cat /tmp/shutdown.log 2>/dev/null || true",
            timeout=30,
        )
        return o.read().decode() + e.read().decode()
    finally:
        try:
            if ad: ad.close()
        except Exception:
            pass
        try:
            if jump: jump.close()
        except Exception:
            pass

def send_dingtalk(md_text: str, title: str) -> str:
    md = WORK / "dingtalk_final.md"
    md.write_text(md_text, encoding="utf-8")
    r = subprocess.run([str(SEND_DT), str(md), title], capture_output=True, text=True, timeout=120)
    return f"code={r.returncode} out={r.stdout[-500:]} err={r.stderr[-300:]}"

def finish(reason: str, stuck: bool = False) -> None:
    if DONE_FLAG.exists():
        log("already finished earlier; skip")
        return
    if HOLD_FLAG.exists():
        log(f"HOLD shutdown skipped reason={reason}")
        return
    live = live_lit_count()
    sites = site_counts()
    pub = published_count()
    try:
        meta, gen, raw = autodl_status()
    except Exception as e:
        meta, gen, raw = -1, False, f"status_fail {e}"
    log(f"FINISH reason={reason} stuck={stuck} pub={pub} meta={meta} gen={gen} live={live} sites={sites}")
    shut = ""
    try:
        shut = shutdown_autodl()
        log(f"SHUTDOWN {shut}")
    except Exception as e:
        shut = f"FAIL {e}"
        log(f"SHUTDOWN_FAIL {e}")
    # remove pop hold after we shut down (pipeline fully done)
    try:
        if POP_HOLD.exists():
            POP_HOLD.unlink()
            log("removed pop hold_shutdown.flag")
    except Exception as e:
        log(f"pop_hold_rm_fail {e}")
    if stuck:
        body = (
            f"### OpenDoremi 文学500 卡住停机\n\n"
            f"- 时间：{datetime.now():%Y-%m-%d %H:%M:%S}（北京时间）\n"
            f"- 原因：{reason}\n"
            f"- 本地已发布标记：{pub}/{TARGET}\n"
            f"- AutoDL META：{meta} 生成中：{gen}\n"
            f"- 站点文学曲在线：opendoremi={live.get('opendoremi')} /{live.get('opendoremi_total')} "
            f"openduolaimi={live.get('openduolaimi')} /{live.get('openduolaimi_total')}\n"
            f"- 站点catalog：{sites}\n"
            f"- AutoDL关机：{shut.strip()[:200]}\n"
        )
        title = "OpenDoremi 文学500 卡住停机"
    else:
        body = (
            f"### OpenDoremi 流行200 + 文学500 已完成并上线\n\n"
            f"- 时间：{datetime.now():%Y-%m-%d %H:%M:%S}（北京时间）\n"
            f"- 今日流行200：两站此前已上线\n"
            f"- 文学500：本地发布 {pub}/{TARGET}；直播 catalog 命中 "
            f"opendoremi={live.get('opendoremi')} openduolaimi={live.get('openduolaimi')}\n"
            f"- 站点总数：opendoremi={live.get('opendoremi_total')} openduolaimi={live.get('openduolaimi_total')}（期望约{EXPECTED_TOTAL}）\n"
            f"- 站点catalog类型/计数：{sites}\n"
            f"- AutoDL 已关机（仅GPU，未释放实例）：{shut.strip()[:200]}\n"
        )
        title = "OpenDoremi 流行200+文学500 完成上线"
    try:
        dt = send_dingtalk(body, title)
        log(f"DINGTALK {dt}")
    except Exception as e:
        log(f"DINGTALK_FAIL {e}")
    DONE_FLAG.write_text(json.dumps({"reason": reason, "stuck": stuck, "pub": pub, "live": live, "sites": sites, "at": datetime.now().isoformat()}, ensure_ascii=False, indent=2), encoding="utf-8")

def main():
    if DONE_FLAG.exists():
        log("pipeline_complete.flag exists; exiting")
        return
    last_meta = -1
    last_pub = -1
    last_change = time.time()
    STUCK_SEC = 90 * 60
    while True:
        try:
            ensure_loop()
            pub = published_count()
            meta, gen, raw = autodl_status()
            log(f"tick pub={pub}/{TARGET} meta={meta}/{TARGET} gen={gen}")
            if pub != last_pub or meta != last_meta:
                last_change = time.time()
                last_pub, last_meta = pub, meta
            if pub >= TARGET and (not gen or meta >= TARGET):
                time.sleep(10)
                live = live_lit_count()
                ok_ids = live.get("opendoremi", 0) >= TARGET and live.get("openduolaimi", 0) >= TARGET
                ok_total = live.get("opendoremi_total", 0) >= EXPECTED_TOTAL - 5 and live.get("openduolaimi_total", 0) >= EXPECTED_TOTAL - 5
                ok_uniq = live.get("opendoremi_raw") == live.get("opendoremi_uniq") and live.get("openduolaimi_raw") == live.get("openduolaimi_uniq")
                if ok_ids and ok_uniq:
                    finish("all 500 literary online on both sites", stuck=False)
                    return
                else:
                    log(f"published {TARGET} but live incomplete {live}; keep waiting")
            if time.time() - last_change > STUCK_SEC:
                if pub >= TARGET:
                    live = live_lit_count()
                    if live.get("opendoremi", 0) >= TARGET and live.get("openduolaimi", 0) >= TARGET:
                        finish("all online after idle", stuck=False)
                        return
                    finish(f"published={pub} but live catalogs incomplete after idle: {live}", stuck=True)
                    return
                if not gen and meta < TARGET:
                    finish(f"generation stopped early meta={meta} pub={pub}", stuck=True)
                    return
                if gen and meta == last_meta:
                    finish(f"generation stalled meta={meta} pub={pub} for {STUCK_SEC//60}m", stuck=True)
                    return
                if meta > pub:
                    finish(f"publish stalled pub={pub} meta={meta} for {STUCK_SEC//60}m", stuck=True)
                    return
        except Exception:
            log("tick_error " + traceback.format_exc())
        time.sleep(120)

if __name__ == "__main__":
    main()

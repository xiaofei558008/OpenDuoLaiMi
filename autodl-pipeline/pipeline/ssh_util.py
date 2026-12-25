"""Paramiko SSH/SCP 辅助；密码不入日志。"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from .logging_util import setup_logger

log = setup_logger("ssh")


def connect(host: str, port: int, username: str, password: str | None = None, key_filename: str | None = None):
    import paramiko

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    log.info("SSH connect %s@%s:%s key=%s", username, host, port, bool(key_filename))
    client.connect(
        hostname=host,
        port=int(port),
        username=username,
        password=password,
        key_filename=key_filename,
        look_for_keys=False,
        allow_agent=False,
        timeout=30,
    )
    return client


def run(client, command: str, timeout: int = 120) -> tuple[int, str, str]:
    stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
    out = stdout.read().decode("utf-8", errors="replace")
    err = stderr.read().decode("utf-8", errors="replace")
    code = stdout.channel.recv_exit_status()
    return code, out, err


def upload_tree(client, local_dir: str | Path, remote_dir: str, ignore: Callable[[Path], bool] | None = None) -> list[str]:
    import os

    sftp = client.open_sftp()
    uploaded: list[str] = []
    local_dir = Path(local_dir)

    def ensure_remote(path: str) -> None:
        parts = path.strip("/").split("/")
        cur = ""
        for part in parts:
            cur += "/" + part
            try:
                sftp.stat(cur)
            except IOError:
                sftp.mkdir(cur)

    ensure_remote(remote_dir)
    for root, dirs, files in os.walk(local_dir):
        rel = Path(root).relative_to(local_dir)
        # skip heavy / secret dirs
        dirs[:] = [
            d
            for d in dirs
            if d
            not in {
                ".git",
                ".venv",
                "venv",
                "__pycache__",
                "state",
                "staging",
                "out",
                "pub",
                ".pytest_cache",
            }
        ]
        rdir = remote_dir if str(rel) == "." else f"{remote_dir}/{rel.as_posix()}"
        ensure_remote(rdir)
        for fn in files:
            lp = Path(root) / fn
            if ignore and ignore(lp):
                continue
            if lp.suffix in {".pyc", ".wav", ".mp3", ".opus", ".pem"} or lp.name.endswith(".lock"):
                continue
            # secrets：只带 example / README，不上传真实 webhook、env、ssh json
            if "secrets" in lp.parts:
                if lp.name not in {"README.md", "dingtalk.json.example", "env.example"} and not lp.name.endswith(
                    ".example"
                ):
                    continue
            rp = f"{rdir}/{fn}"
            sftp.put(str(lp), rp)
            uploaded.append(rp)
    sftp.close()
    return uploaded

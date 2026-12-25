"""钉钉自定义机器人（加签）发送。凭证不落日志。"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import urllib.parse
from pathlib import Path
from typing import Any

import requests

from .logging_util import redact, setup_logger

log = setup_logger("dingtalk")


def load_dingtalk_secrets(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"钉钉凭证文件不存在: {p}")
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    if "webhook" not in data:
        raise ValueError("dingtalk secrets 缺少 webhook")
    return data


def sign_webhook(webhook: str, secret: str, ts_ms: str | None = None) -> tuple[str, str]:
    ts = ts_ms or str(round(time.time() * 1000))
    string_to_sign = f"{ts}\n{secret}"
    dig = hmac.new(secret.encode("utf-8"), string_to_sign.encode("utf-8"), hashlib.sha256).digest()
    sig = urllib.parse.quote_plus(base64.b64encode(dig))
    sep = "&" if "?" in webhook else "?"
    return f"{webhook}{sep}timestamp={ts}&sign={sig}", ts


def ensure_keyword(text: str, keyword: str | None) -> str:
    if not keyword:
        return text
    if keyword in text:
        return text
    return f"{keyword}\n{text}"


def send_markdown(
    secrets: dict[str, Any],
    title: str,
    content: str,
    *,
    session: requests.Session | None = None,
    dry_run: bool = True,
    draft_path: str | Path | None = None,
) -> dict[str, Any]:
    body_text = ensure_keyword(content, secrets.get("keyword"))
    if draft_path:
        Path(draft_path).parent.mkdir(parents=True, exist_ok=True)
        Path(draft_path).write_text(body_text, encoding="utf-8")
    if dry_run:
        log.info("dry-run: 不发送钉钉，已写草稿 %s", draft_path)
        return {"ok": True, "dry_run": True, "draft_path": str(draft_path) if draft_path else None}

    url = secrets["webhook"]
    if secrets.get("secret"):
        url, _ = sign_webhook(url, secrets["secret"])
    payload = {"msgtype": "markdown", "markdown": {"title": title, "text": body_text}}
    sess = session or requests.Session()
    log.info("发送钉钉 markdown title=%s url=%s", title, redact(url))
    resp = sess.post(url, json=payload, timeout=20)
    try:
        data = resp.json()
    except Exception:
        data = {"raw": resp.text[:300]}
    ok = resp.status_code == 200 and (data.get("errcode") in (0, None) or data.get("errcode") == 0)
    if not ok:
        log.error("钉钉发送失败: %s", redact(str(data)))
    return {"ok": ok, "dry_run": False, "response": data}

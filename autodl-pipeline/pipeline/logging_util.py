"""日志工具：自动打码 token / webhook / 密码。"""
from __future__ import annotations

import logging
import re
from typing import Iterable

_SENSITIVE_PATTERNS = [
    re.compile(r'(Authorization["\']?\s*[:=]\s*["\']?)([^\s"\']+)', re.I),
    re.compile(r"(access_token=)([^&\s]+)", re.I),
    re.compile(r'(root_password["\']?\s*[:=]\s*["\']?)([^"\'\s]+)', re.I),
    re.compile(r'(password["\']?\s*[:=]\s*["\']?)([^"\'\s]+)', re.I),
    re.compile(r'(webhook["\']?\s*[:=]\s*["\']?)(https?://[^\s"\']+)', re.I),
    re.compile(r'(secret["\']?\s*[:=]\s*["\']?)(SEC[^\s"\']+)', re.I),
    re.compile(r'(AUTODL_TOKEN["\']?\s*[:=]\s*["\']?)([^\s"\']+)', re.I),
]


def redact(text: str) -> str:
    out = str(text)
    for pat in _SENSITIVE_PATTERNS:
        out = pat.sub(lambda m: f"{m.group(1)}***", out)
    return out


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        original = super().format(record)
        return redact(original)


def setup_logger(name: str = "opendoremi", level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(level)
    handler = logging.StreamHandler()
    handler.setFormatter(
        RedactingFormatter("%(asctime)s %(levelname)s [%(name)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    )
    logger.addHandler(handler)
    logger.propagate = False
    return logger


def safe_repr(obj: object, hide_keys: Iterable[str] | None = None) -> str:
    hide = set(
        k.lower()
        for k in (
            hide_keys
            or ("password", "root_password", "token", "secret", "webhook", "authorization")
        )
    )
    if isinstance(obj, dict):
        cleaned = {}
        for k, v in obj.items():
            if str(k).lower() in hide or any(h in str(k).lower() for h in hide):
                cleaned[k] = "***"
            else:
                cleaned[k] = v
        return redact(repr(cleaned))
    return redact(repr(obj))

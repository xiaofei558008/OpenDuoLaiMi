"""AutoDL 容器实例 Pro API 客户端。

注意：
- Authorization 头直接放 token，不加 Bearer。
- GET 接口参数用 query string（官方文档示例的 JSON body 实测会失败）。
- 库存接口与 Pro 可创建性不对齐，抢卡以 create/power_on 重试为准。
"""
from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

import requests

from .logging_util import safe_repr, setup_logger

log = setup_logger("autodl")

NO_STOCK_HINTS = ("库存", "stock", "无空闲", "暂无", "sold out", "capacity", "Insufficient")


class AutoDLError(RuntimeError):
    def __init__(self, code: str, msg: str, raw: Any = None):
        super().__init__(f"{code}: {msg}")
        self.code = code
        self.msg = msg
        self.raw = raw

    @property
    def is_no_stock(self) -> bool:
        blob = f"{self.code} {self.msg}".lower()
        return any(h.lower() in blob for h in NO_STOCK_HINTS)


class AutoDLClient:
    def __init__(self, token: str, base_url: str = "https://api.autodl.com", session: requests.Session | None = None):
        if not token:
            raise ValueError("AUTODL_TOKEN 为空")
        self.token = token
        self.base_url = base_url.rstrip("/")
        self.session = session or requests.Session()

    def _headers(self) -> dict[str, str]:
        return {"Authorization": self.token, "Content-Type": "application/json"}

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def request(self, method: str, path: str, *, json_body: dict | None = None, params: dict | None = None, timeout: int = 60) -> Any:
        url = self._url(path)
        if method.upper() == "GET" and params:
            url = f"{url}?{urlencode(params)}"
            params = None
        log.info("AutoDL %s %s body=%s", method.upper(), path, safe_repr(json_body or {}))
        resp = self.session.request(
            method.upper(),
            url,
            headers=self._headers(),
            json=json_body if method.upper() != "GET" else None,
            params=params,
            timeout=timeout,
        )
        # AutoDL 常 HTTP 200 + code 字段
        try:
            payload = resp.json()
        except Exception as e:
            raise AutoDLError("BadJSON", f"HTTP {resp.status_code}: {resp.text[:300]}", None) from e
        code = payload.get("code", "")
        if code != "Success":
            raise AutoDLError(str(code), str(payload.get("msg") or payload), payload)
        return payload.get("data")

    def create_instance(self, body: dict[str, Any]) -> str:
        data = self.request("POST", "/api/v1/dev/instance/pro/create", json_body=body)
        # data 是实例 uuid 字符串
        return str(data)

    def power_on(self, instance_uuid: str, payload: str = "gpu", start_command: str | None = None) -> Any:
        body: dict[str, Any] = {"instance_uuid": instance_uuid, "payload": payload}
        if start_command:
            body["start_command"] = start_command
        return self.request("POST", "/api/v1/dev/instance/pro/power_on", json_body=body)

    def power_off(self, instance_uuid: str) -> Any:
        """关机实例（释放 GPU / 停止按量计费的有卡运行）。

        官方文档：https://www.autodl.com/docs/instance_pro_api/
        POST /api/v1/dev/instance/pro/power_off
        Body: {"instance_uuid": "pro-..."}
        成功仅表示请求被接受；应用 GET status 确认已停止后再 release（本流水线默认只 power_off，不 release）。
        """
        body = {"instance_uuid": instance_uuid}
        return self.request("POST", "/api/v1/dev/instance/pro/power_off", json_body=body)

    def status(self, instance_uuid: str) -> str:
        data = self.request("GET", "/api/v1/dev/instance/pro/status", params={"instance_uuid": instance_uuid})
        return str(data)

    def snapshot(self, instance_uuid: str) -> dict[str, Any]:
        data = self.request("GET", "/api/v1/dev/instance/pro/snapshot", params={"instance_uuid": instance_uuid})
        return data or {}

    def list_instances(self, page_index: int = 1, page_size: int = 20) -> dict[str, Any]:
        return self.request(
            "POST",
            "/api/v1/dev/instance/pro/list",
            json_body={"page_index": page_index, "page_size": page_size},
        ) or {}

    def gpu_stock(self, body: dict[str, Any] | None = None) -> Any:
        """弹性部署库存，不可作为 Pro 可创建依据；仅供参考日志。"""
        return self.request("POST", "/api/v1/dev/machine/region/gpu_stock", json_body=body or {})


def build_create_body(cfg_autodl: dict[str, Any]) -> dict[str, Any]:
    body: dict[str, Any] = {
        "req_gpu_amount": int(cfg_autodl.get("req_gpu_amount", 1)),
        "expand_system_disk_by_gb": int(cfg_autodl.get("expand_system_disk_by_gb", 0)),
        "gpu_spec_uuid": cfg_autodl["gpu_spec_uuid"],
        "image_uuid": cfg_autodl["image_uuid"],
        "cuda_v_from": int(cfg_autodl.get("cuda_v_from", 128)),
    }
    if cfg_autodl.get("instance_name"):
        body["instance_name"] = cfg_autodl["instance_name"]
    dcl = cfg_autodl.get("data_center_list") or []
    if dcl:
        body["data_center_list"] = list(dcl)
    if cfg_autodl.get("start_command"):
        body["start_command"] = cfg_autodl["start_command"]
    return body


def gpu_candidates(cfg_autodl: dict[str, Any]) -> list[dict[str, str]]:
    """抢卡候选：优先 3090-48G，其次 4090-48G。配置 autodl.gpu_candidates 可覆盖。"""
    raw = cfg_autodl.get("gpu_candidates")
    out: list[dict[str, str]] = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            spec = str(item.get("gpu_spec_uuid") or "").strip()
            if not spec:
                continue
            out.append(
                {
                    "name": str(item.get("name") or spec),
                    "gpu_spec_uuid": spec,
                    "expected_gpu_substring": str(item.get("expected_gpu_substring") or "").strip(),
                }
            )
    if out:
        return out
    spec = str(cfg_autodl.get("gpu_spec_uuid") or "").strip()
    expected = str(cfg_autodl.get("expected_gpu_substring") or "3090").strip()
    if spec:
        return [{"name": spec, "gpu_spec_uuid": spec, "expected_gpu_substring": expected}]
    return []


def gpu_matches(alias: str | None, expected_substring: str | list[str] = "3090") -> bool:
    if not alias:
        return False
    alias_l = alias.lower()
    if isinstance(expected_substring, (list, tuple)):
        needles = [str(x).strip().lower() for x in expected_substring if str(x).strip()]
    else:
        needles = [str(expected_substring).strip().lower()] if str(expected_substring).strip() else []
    if not needles:
        return False
    return any(n in alias_l for n in needles)

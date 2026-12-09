from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from pipeline.autodl_client import AutoDLClient, AutoDLError, build_create_body


def test_create_body_3090():
    body = build_create_body(
        {
            "req_gpu_amount": 1,
            "expand_system_disk_by_gb": 100,
            "gpu_spec_uuid": "v-48g-350w",
            "image_uuid": "image-x",
            "cuda_v_from": 128,
            "instance_name": "t",
        }
    )
    assert body["gpu_spec_uuid"] == "v-48g-350w"
    assert body["image_uuid"] == "image-x"


def test_client_uses_authorization_without_bearer_and_get_query():
    sess = MagicMock()
    resp = MagicMock()
    resp.json.return_value = {"code": "Success", "data": "running", "msg": ""}
    resp.status_code = 200
    sess.request.return_value = resp
    c = AutoDLClient("tok123", session=sess)
    assert c.status("pro-1") == "running"
    args, kwargs = sess.request.call_args
    assert args[0] == "GET"
    assert "instance_uuid=pro-1" in args[1]
    assert kwargs["headers"]["Authorization"] == "tok123"
    assert not kwargs["headers"]["Authorization"].lower().startswith("bearer")


def test_no_stock_error():
    e = AutoDLError("BadRequest", "暂无库存")
    assert e.is_no_stock

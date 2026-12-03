# -*- coding: utf-8 -*-
"""f03-m2 · 失败测乙：皂洗齐套灯误把轧染中涂成可测绿（pad_svc 落布灯）。

红因（修复前）：
  - pad_svc 无皂洗可测灯口径，前端只能把「轧染中」当普通 warn 而开测口无灯约束；
  - 已落布才是皂洗可测的唯一绿灯条件。
本夹具只核 pad_svc（落布态/可测灯），不代 wash_svc、cloth_svc 救场。
开测列表与落布详情分开核：灯走 pad_svc 读口，落布态以 pad_run 详情为准。
"""
from conftest import fresh_db
from services import pad_svc

RUNNING_LOT = "LOT-靛青19"   # 轧染中
FALLEN_LOT = "LOT-靛蓝07"    # 已落布


def test_wash_ready_light_not_green_while_pad_running(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    light = pad_svc.wash_ready_light(RUNNING_LOT)
    # 假绿修复：轧染中绝不可出可测绿
    assert light["ok"] is False
    assert light["tone"] != "ok"
    assert light["pad_status"] == "轧染中"
    assert "轧染" in light["reason"]


def test_wash_ready_light_green_only_after_cloth_fallen(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    detail = pad_svc.lot_snapshot(FALLEN_LOT)["pad"]
    assert detail is not None and detail["status"] == "已落布"  # 落布详情分核
    light = pad_svc.wash_ready_light(FALLEN_LOT)
    assert light["ok"] is True
    assert light["tone"] == "ok"
    assert light["pad_status"] == "已落布"


def test_pad_bundle_exposes_lights_for_start_list(tmp_path, monkeypatch):
    """轧染开车页在机列表须带每批可测灯，供皂洗席开测前核对（不依赖前端猜色）。"""
    fresh_db(tmp_path, monkeypatch)
    bundle = pad_svc.page_bundle()
    lights = {x["lot_no"]: x for x in bundle["wash_ready_lights"]}
    assert RUNNING_LOT in lights and lights[RUNNING_LOT]["ok"] is False
    assert FALLEN_LOT in lights and lights[FALLEN_LOT]["ok"] is True


def test_http_pad_gate_endpoint(tmp_path, monkeypatch):
    import falcon.testing
    from app_factory import create_app
    fresh_db(tmp_path, monkeypatch)
    client = falcon.testing.TestClient(create_app())
    login = client.simulate_post("/api/login", json={"username": "observer", "password": "dyefast"})
    cookie = login.headers["Set-Cookie"].split(";", 1)[0]
    resp = client.simulate_get(
        f"/api/pads/wash-gate/{RUNNING_LOT}", headers={"Cookie": cookie}
    )
    assert resp.status_code == 200
    body = resp.json
    assert body["ok"] is False and body["tone"] != "ok"
    assert body["pad_status"] == "轧染中"

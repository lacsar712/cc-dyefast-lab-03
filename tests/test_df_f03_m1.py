# -*- coding: utf-8 -*-
"""f03-m1 · 失败测甲：轧染中偷测皂洗，wash_svc 写口仍写出皂洗测次（正式列上涨）。

红因（修复前）：
  - wash_svc.create_item 不查轧染落布态，轧染中也能 INSERT，wash_fast 计数上涨；
  - wash_svc 无按批可读的开测闸口/拒因，皂洗席在列表上看不到拒因。
本夹具只核 wash_svc（写口与皂洗列表/详情拒因），不代 pad_svc、cloth_svc 救场。
"""
import pytest

from conftest import fresh_db
from db import connect
from services import wash_svc, pad_svc

LOT = "LOT-靛青19"  # 种子态：pad_run=轧染中，wash_fast 无记录


def _wash_count(lot_no: str) -> int:
    with connect() as conn:
        return int(conn.execute(
            "SELECT COUNT(*) AS c FROM wash_fast WHERE lot_no=?", (lot_no,)
        ).fetchone()["c"])


def _payload(test_no: str, lot_no: str = LOT) -> dict:
    return {"test_no": test_no, "lot_no": lot_no, "grade": 3.0, "status": "未测"}


def test_pad_in_progress_refused_at_write_port(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    before = _wash_count(LOT)
    assert before == 0
    with pytest.raises(ValueError) as ei:
        wash_svc.create_item(_payload("WS-F03-M1-01"), "dispatcher")
    # 拒因须停在皂洗详情条可展示的文案里，点明轧染中与皂洗
    msg = str(ei.value)
    assert "轧染" in msg and "皂洗" in msg
    # 过关核一：皂洗计数不涨
    assert _wash_count(LOT) == before == 0


def test_pad_keeps_running_after_refused_attempt(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        wash_svc.create_item(_payload("WS-F03-M1-02"), "dispatcher")
    # 过关核三：轧染保持轧染中（落布态由 pad_svc 管，写口不得顺手改）
    pad = pad_svc.lot_snapshot(LOT)["pad"]
    assert pad is not None and pad["status"] == "轧染中"


def test_wash_list_carries_refusal_reason_for_pad_in_progress(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    # 过关核二：皂洗列表（开测列表）须能按批给出拒因，而非只靠前端猜灯
    gate = wash_svc.open_gate_for_lot(LOT)
    assert gate["ok"] is False
    assert "轧染" in gate["reason"]
    # 已落布批则应放行，拒因与放行共用同一读口，不叠两套判断
    fallen = wash_svc.lot_snapshot("LOT-靛蓝07")["pad"]
    assert fallen and fallen["status"] == "已落布"
    ok_gate = wash_svc.open_gate_for_lot("LOT-靛蓝07")
    assert ok_gate["ok"] is True


def test_http_create_returns_400_with_reason(tmp_path, monkeypatch):
    import falcon.testing
    from app_factory import create_app
    fresh_db(tmp_path, monkeypatch)
    client = falcon.testing.TestClient(create_app())
    # 先登录拿会话
    login = client.simulate_post("/api/login", json={"username": "dispatcher", "password": "dyefast"})
    assert login.status_code == 200
    cookie = login.headers["Set-Cookie"].split(";", 1)[0]
    resp = client.simulate_post(
        "/api/washes", json=_payload("WS-F03-M1-HTTP"), headers={"Cookie": cookie}
    )
    assert resp.status_code == 400
    detail = resp.json.get("detail", "")
    assert "轧染" in detail and "皂洗" in detail
    assert _wash_count(LOT) == 0

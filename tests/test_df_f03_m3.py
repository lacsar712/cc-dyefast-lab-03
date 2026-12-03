# -*- coding: utf-8 -*-
"""f03-m3 · 争用失败测：同一坯布批两台皂洗机并发开测双成（cloth_svc 坯布锁）。

红因（修复前）：
  - cloth_svc 无按批坯布锁，wash_svc 写口无并发互斥；
  - 两线程/两进程同时开测会叠出双条皂洗中（wash_fast 同批两条）。
本夹具只核 cloth_svc（坯布锁）与同批唯一约束的并发后果，不代 wash_svc、pad_svc 救场。
过关核四：同批皂洗不得双落——无论线程内还是跨进程，只允许一条。
"""
import os
import subprocess
import sys
import threading

import pytest

from conftest import fresh_db
from db import connect
from services import cloth_svc, pad_svc, recipe_svc, wash_svc

FALLEN_LOT = "LOT-F03-M3"


def _build_fallen_lot():
    cloth_svc.create_item(
        {"lot_no": FALLEN_LOT, "fabric": "纯棉帆布", "gsm": 220.0, "status": "已点收"},
        "tester",
    )
    recipe_svc.create_item(
        {"recipe_no": "RC-F03-M3", "lot_no": FALLEN_LOT, "dye_code": "NAVY-M3", "status": "定方"},
        "tester",
    )
    pad_svc.create_item(
        {"run_no": "PAD-F03-M3", "lot_no": FALLEN_LOT, "recipe_no": "RC-F03-M3",
         "speed_mpm": 22.0, "status": "已落布"},
        "tester",
    )


def _wash_rows(lot_no: str) -> int:
    with connect() as conn:
        return int(conn.execute(
            "SELECT COUNT(*) AS c FROM wash_fast WHERE lot_no=?", (lot_no,)
        ).fetchone()["c"])


def test_cloth_lock_is_per_lot_and_reentrant(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    lock_a = cloth_svc.lot_lock(FALLEN_LOT)
    lock_b = cloth_svc.lot_lock(FALLEN_LOT)
    other = cloth_svc.lot_lock("LOT-OTHER")
    assert lock_a is lock_b          # 同批同锁
    assert other is not lock_a       # 异批不互斥
    with lock_a:
        with lock_b:  # 同线程重入不死锁
            pass


def test_cloth_lock_blocks_other_thread(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    entered = threading.Event()
    release = threading.Event()

    def hold():
        with cloth_svc.lot_lock(FALLEN_LOT):
            entered.set()
            release.wait(timeout=5)

    t = threading.Thread(target=hold)
    t.start()
    assert entered.wait(timeout=5)
    got = threading.Event()

    def grab():
        with cloth_svc.lot_lock(FALLEN_LOT):
            got.set()

    g = threading.Thread(target=grab)
    g.start()
    assert not got.wait(timeout=1)   # 持锁期间抢不到
    release.set()
    assert got.wait(timeout=5)       # 放锁后可得
    t.join(); g.join()


def test_concurrent_open_only_one_winner(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    _build_fallen_lot()
    barrier = threading.Barrier(2)
    errors: list[Exception] = []
    winners: list[dict] = []

    def machine(test_no: str) -> None:
        barrier.wait()
        try:
            item = wash_svc.create_item(
                {"test_no": test_no, "lot_no": FALLEN_LOT, "grade": 3.0, "status": "未测"},
                "dispatcher",
            )
            winners.append(item)
        except ValueError as exc:  # 败者须被显式拒回，而不是静默双写
            errors.append(exc)

    t1 = threading.Thread(target=machine, args=("WS-M3-T1",))
    t2 = threading.Thread(target=machine, args=("WS-M3-T2",))
    t1.start(); t2.start(); t1.join(); t2.join()
    assert len(winners) == 1
    assert len(errors) == 1
    assert _wash_rows(FALLEN_LOT) == 1   # 同批不得双落


def test_cross_process_concurrent_open_single_row(tmp_path, monkeypatch):
    """跨进程无线程锁可共享，真正兜底的是同批唯一约束；双进程抢测仍只成一条。"""
    db_path = fresh_db(tmp_path, monkeypatch)
    _build_fallen_lot()
    backend = os.path.dirname(os.path.dirname(os.path.abspath(cloth_svc.__file__)))
    worker = (
        "import sys; sys.path.insert(0, %r);"
        "from services import wash_svc;"
        "wash_svc.create_item("
        "{'test_no': sys.argv[1], 'lot_no': %r, 'grade': 3.0, 'status': '未测'}, 'dispatcher')"
        % (backend, FALLEN_LOT)
    )
    env = dict(os.environ, DYEFAST_DATA=str(tmp_path))
    procs = [
        subprocess.Popen([sys.executable, "-I", "-c", worker, f"WS-M3-P{i}"], env=env)
        for i in (1, 2)
    ]
    codes = [p.wait(timeout=30) for p in procs]
    assert sorted(codes) == [0, 1]     # 一成一拒
    assert _wash_rows(FALLEN_LOT) == 1

# -*- coding: utf-8 -*-
"""race_df_wash_03 · 两路并发抢测脚本（双会话）。

场景 A：两台皂洗机同时对同一【已落布】坯布批开测 → 只许一成一拒，同批不双落。
场景 B：对【轧染中】批（LOT-靛青19）开测 → 两路都须被拒，wash_fast 不涨。

用法：
  # 先起服务（容器映射 13402，或本地 waitress 13400）
  python race_df_wash_03.py --base-url http://127.0.0.1:13402
可选 --user/--password（默认 dispatcher/dyefast）。
退出码 0 表示全部断言通过，非 0 表示抢测出现双成或轧染中漏拒。
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

DEFAULT_BASE = "http://127.0.0.1:13402"
RUNNING_LOT = "LOT-靛青19"  # 种子：轧染中


def _request(method: str, url: str, cookie: str | None, body: dict | None) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if cookie:
        req.add_header("Cookie", cookie)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8") or "{}")


def _login_with_cookie(base: str, user: str, password: str) -> str:
    data = json.dumps({"username": user, "password": password}).encode("utf-8")
    req = urllib.request.Request(f"{base}/api/login", data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp.read()
        return resp.headers["Set-Cookie"].split(";", 1)[0]


def _wash_count(base: str, cookie: str, lot_no: str) -> int:
    status, body = _request("GET", f"{base}/api/washes", cookie, None)
    assert status == 200, body
    return sum(1 for it in body.get("items", []) if it.get("lot_no") == lot_no)


def _race_open(base: str, cookie_a: str, cookie_b: str, lot_no: str, tag: str) -> list[tuple[int, dict]]:
    barrier = threading.Barrier(2)

    def fire(cookie: str, test_no: str) -> tuple[int, dict]:
        barrier.wait()
        return _request("POST", f"{base}/api/washes", cookie,
                        {"test_no": test_no, "lot_no": lot_no, "grade": 3.0, "status": "未测"})

    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = [
            pool.submit(fire, cookie_a, f"WS-RACE-{tag}-A"),
            pool.submit(fire, cookie_b, f"WS-RACE-{tag}-B"),
        ]
        return [f.result() for f in futs]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default=DEFAULT_BASE)
    ap.add_argument("--user", default="dispatcher")
    ap.add_argument("--password", default="dyefast")
    args = ap.parse_args()
    base = args.base_url.rstrip("/")

    cookie_a = _login_with_cookie(base, args.user, args.password)
    cookie_b = _login_with_cookie(base, args.user, args.password)
    print(f"[race_df_wash_03] 双会话已建立 @ {base}")

    failures: list[str] = []

    # 场景 B：轧染中偷测，两路皆拒且计数不涨
    before = _wash_count(base, cookie_a, RUNNING_LOT)
    results_b = _race_open(base, cookie_a, cookie_b, RUNNING_LOT, "PAD")
    print(f"[B] 轧染中 {RUNNING_LOT} 双路开测结果：{[(s, b.get('detail')) for s, b in results_b]}")
    if not all(s == 400 for s, _ in results_b):
        failures.append("B: 轧染中存在未被拒回的开测请求")
    after_b = _wash_count(base, cookie_a, RUNNING_LOT)
    if after_b != before:
        failures.append(f"B: 轧染中皂洗计数上涨 {before} -> {after_b}")

    # 场景 A：已落布批并发抢测，一成一拒，同批不双落
    # 取一个已落布且尚无皂洗测次的批（种子 LOT-靛蓝07 已有 WS-01，用轧染页可测灯找新批）
    status, pad_bundle = _request("GET", f"{base}/api/pads", cookie_a, None)
    assert status == 200, pad_bundle
    # 经可测灯接口确认绿灯批
    green_lot = None
    for item in pad_bundle.get("items", []):
        lot = item["lot_no"]
        s, light = _request("GET", f"{base}/api/pads/wash-gate/{lot}", cookie_a, None)
        if s == 200 and light.get("ok") and _wash_count(base, cookie_a, lot) == 0:
            green_lot = lot
            break
    if not green_lot:
        print("[A] 无空闲已落布批，跳过并发抢测（可先在轧染页落布一个新批）")
    else:
        results_a = _race_open(base, cookie_a, cookie_b, green_lot, "OPEN")
        codes = sorted(s for s, _ in results_a)
        print(f"[A] 已落布 {green_lot} 双路抢测结果：{[(s, b.get('detail') or b.get('ok')) for s, b in results_a]}")
        if codes != [200, 400]:
            failures.append(f"A: 期望一成(200)一拒(400)，实得 {codes}")
        if _wash_count(base, cookie_a, green_lot) != 1:
            failures.append("A: 同批皂洗出现双落（计数 != 1）")

    if failures:
        print("RACE-FAIL:")
        for f in failures:
            print(" -", f)
        return 1
    print("RACE-PASS: 轧染中双拒且计数不涨；同批并发只一成不双落。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

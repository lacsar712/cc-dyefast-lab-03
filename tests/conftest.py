# -*- coding: utf-8 -*-
"""f03 夹具共用：db.DATA_DIR 在导入期固化，须改模块属性而非只改环境变量。"""
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import db  # noqa: E402
import seed  # noqa: E402


def fresh_db(tmp_path, monkeypatch):
    """把每个用例隔离到独立 sqlite 文件并重置种子。"""
    monkeypatch.setenv("DYEFAST_DATA", str(tmp_path))
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dyefast.sqlite3")
    db._ENSURED_PATHS.clear()
    db.ensure_db()
    seed.seed_data()
    return db.DB_PATH

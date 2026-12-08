"""tileglaze-05 共用夹具：独立临时库 + 正式种子，不碰 data/ 正式库。"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from backend.bootstrap import db as db_mod

RUN_NO = "TG-2026-1204-02"  # 正在淋釉的批次
ESTIMATE_G = 1150.0  # 昨夜便签上的估算克重
CAR_NO = "K-11"
BOOTH = "SP-01"


def fresh_conn(tmp_path) -> sqlite3.Connection:
    """按当前 SCHEMA + fixtures/seed.json 建独立临时库。"""
    path = Path(tmp_path) / "tg05.db"
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    for sql in db_mod.SCHEMA:
        conn.execute(sql)
    conn.commit()
    db_mod.seed(conn)
    return conn


def run_id(conn: sqlite3.Connection, run_no: str = RUN_NO) -> int:
    row = conn.execute("SELECT id FROM glaze_runs WHERE run_no=?", (run_no,)).fetchone()
    assert row, f"种子缺批次 {run_no}"
    return int(row["id"])

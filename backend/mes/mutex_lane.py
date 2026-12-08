"""装车/喷釉位争用痕 + 互斥车道（同批在途估算只许一笔）。"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any

from backend.mes.errors import RuleError

# 进程内车道锁：同一锁名同刻只放一辆车过（共享连接下串行化多语句事务）。
_LANES: dict[str, threading.Lock] = {}
_LANES_GUARD = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def lane_lock(lock_name: str) -> threading.Lock:
    """按锁名取车道锁，调用方用 with 包住整段临界区。"""
    with _LANES_GUARD:
        return _LANES.setdefault(lock_name, threading.Lock())


def estimate_slot_holder(conn: sqlite3.Connection, run_id: int) -> str | None:
    """影子扣留匣里同批在途（未升正）估算的持有人；无则 None。"""
    cur = conn.execute(
        """SELECT payload FROM shadow_bins
        WHERE kind='scale_empty_estimate' AND promoted=0 AND run_id=?
        ORDER BY id DESC LIMIT 1""",
        (run_id,),
    )
    row = cur.fetchone()
    if not row:
        return None
    try:
        return json.loads(row["payload"] or "{}").get("by")
    except json.JSONDecodeError:
        return "unknown"


def block_second_estimate(
    conn: sqlite3.Connection, run_id: int, run_no: str, operator: str
) -> None:
    """互斥车道：同批已有在途估算 → 留争用痕并拦下第二笔（在调用方事务内执行）。"""
    holder = estimate_slot_holder(conn, run_id)
    if holder is None:
        return
    conn.execute(
        """INSERT INTO mutex_marks(lock_name, winner, loser, created_at)
        VALUES (?,?,?,?)""",
        (f"scale-estimate:{run_no}", holder, operator, _now()),
    )
    raise RuleError(f"互斥车道拦住第二笔估算：{operator} 负于 {holder}")


def record_race(
    conn: sqlite3.Connection, lock_name: str, winner: str, loser: str
) -> dict[str, Any]:
    conn.execute(
        """INSERT INTO mutex_marks(lock_name, winner, loser, created_at)
        VALUES (?,?,?,?)""",
        (lock_name, winner, loser, _now()),
    )
    conn.commit()
    return {"lock": lock_name, "winner": winner, "loser": loser, "recorded": True}


def recent(conn: sqlite3.Connection, limit: int = 50) -> list[dict[str, Any]]:
    cur = conn.execute(
        "SELECT * FROM mutex_marks ORDER BY id DESC LIMIT ?", (limit,)
    )
    return [dict(r) for r in cur.fetchall()]


def locks_for_car(conn: sqlite3.Connection, car_no: str) -> list[dict[str, Any]]:
    like = f"%{car_no}%"
    cur = conn.execute(
        "SELECT * FROM mutex_marks WHERE lock_name LIKE ? ORDER BY id DESC LIMIT 20",
        (like,),
    )
    return [dict(r) for r in cur.fetchall()]


def locks_for_booth(conn: sqlite3.Connection, booth: str) -> list[dict[str, Any]]:
    like = f"%{booth}%"
    cur = conn.execute(
        "SELECT * FROM mutex_marks WHERE lock_name LIKE ? ORDER BY id DESC LIMIT 20",
        (like,),
    )
    return [dict(r) for r in cur.fetchall()]
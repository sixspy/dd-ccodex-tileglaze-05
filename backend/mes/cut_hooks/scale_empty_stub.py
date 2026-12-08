"""空桩 · 克重秤空读禁用估算顶替（tileglaze / scale_empty_stub）。

已接通正式写路径：
- 甲口径：`glaze_line.record_weighing`（克重与秤读有效标记同事务，空读整笔失败）
- 乙口径：`glaze_line.submit_estimate` / `glaze_line.promote_estimate`
  （空读估算只进影子扣留匣，秤稳后原子升正）
- 互斥车道：`mutex_lane.block_second_estimate`（同批在途估算只许一笔）
"""
from __future__ import annotations

from typing import Any

CUT = "克重秤空读禁用估算顶替"


def status() -> dict[str, Any]:
    return {
        "stub": True,
        "cut": CUT,
        "implemented": True,
        "module": "scale_empty_stub",
        "via": [
            "glaze_line.record_scale_reading",
            "glaze_line.record_weighing",
            "glaze_line.submit_estimate",
            "glaze_line.promote_estimate",
            "mutex_lane.block_second_estimate",
        ],
    }


def attempt(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "implemented": True,
        "cut": CUT,
        "note": "正式路径在 glaze_line/mutex_lane；本桩只作切口登记。",
        "payload": payload or {},
    }


def describe() -> str:
    return (
        "已接通：空读估算进影子扣留匣，克重栏升正前保持空；"
        "正式克重与秤读有效标记同事务落库，空读整笔失败；"
        "互斥车道拦同批第二笔估算。"
        f"切口：{CUT}。"
    )

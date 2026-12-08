"""tileglaze-05 · 争用失败测：两名司磅同时对 TG-2026-1204-02 填估算。

咬点：互斥车道服务只记痕不拦车——同批第二笔估算没有被拦住。
口径：同批在途估算只许一笔；第二笔被互斥车道拦下并留争用痕。
"""
from __future__ import annotations

import threading

from backend.mes import glaze_line, mutex_lane, shadow_hold
from backend.mes.errors import RuleError
from tests.tg_f05_helpers import ESTIMATE_G, RUN_NO, fresh_conn, run_id

LOCK_NAME = f"scale-estimate:{RUN_NO}"


def test_concurrent_estimates_second_blocked(tmp_path):
    conn = fresh_conn(tmp_path)
    rid = run_id(conn)
    barrier = threading.Barrier(2)
    winners: list[str] = []
    blocked: list[tuple[str, str]] = []

    def submit(operator: str) -> None:
        try:
            barrier.wait(timeout=10)
            glaze_line.submit_estimate(conn, rid, ESTIMATE_G, operator=operator)
            winners.append(operator)
        except RuleError as e:
            blocked.append((operator, str(e)))

    threads = [
        threading.Thread(target=submit, args=("glaze01",)),
        threading.Thread(target=submit, args=("glaze02",)),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)
    assert all(not t.is_alive() for t in threads), "争用提交卡死"

    assert len(winners) == 1, f"互斥车道没拦住：两笔都进了 {winners}"
    assert len(blocked) == 1, "第二笔须被互斥车道拦下"

    bins = [
        b for b in shadow_hold.list_bins(conn, "scale_empty_estimate")
        if b.get("run_id") == rid and not b["promoted"]
    ]
    assert len(bins) == 1, "影子匣里同批在途估算只许一笔"

    marks = [m for m in mutex_lane.recent(conn) if m["lock_name"] == LOCK_NAME]
    assert len(marks) == 1, "争用须留痕于互斥车道"
    assert marks[0]["winner"] == winners[0]
    assert marks[0]["loser"] == blocked[0][0]

    assert glaze_line.get_run(conn, rid)["wet_g"] is None, "争用期间克重格仍须空白"
    conn.close()

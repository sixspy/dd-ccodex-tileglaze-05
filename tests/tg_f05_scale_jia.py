"""tileglaze-05 · 失败测甲：克重写入与秤读有效标记捆在同一事务，空读整笔失败。

咬点：淋釉线服务把估算克重写成湿重——秤盘空转，估算 1150 被接受为正式克重。
口径（甲）：克重写入与秤读有效标记捆在同一数据库事务；空读则整笔失败，正式克重不增。
"""
from __future__ import annotations

import pytest

from backend.mes import glaze_line, kiln_cars
from backend.mes.errors import RuleError
from tests.tg_f05_helpers import CAR_NO, ESTIMATE_G, fresh_conn, run_id


@pytest.fixture()
def conn(tmp_path):
    c = fresh_conn(tmp_path)
    yield c
    c.close()


def test_empty_scale_weighing_rejected_atomically(conn):
    """秤盘空转（无稳定读数）提交克重 → 整笔失败：湿重不增、有效标记不落。"""
    rid = run_id(conn)
    with pytest.raises(RuleError):
        glaze_line.record_weighing(conn, rid, ESTIMATE_G, operator="glaze01")
    run = glaze_line.get_run(conn, rid)
    assert run["wet_g"] is None, "空读不得写入正式克重"
    assert not run["scale_valid"], "空读不得落秤读有效标记"
    assert run["wet_g_source"] is None, "空读不得标克重来源"


def test_stable_reading_commits_weight_and_flag_together(conn):
    """砝码放上、读数稳定 → 克重与秤读有效标记同一事务落定。"""
    rid = run_id(conn)
    glaze_line.record_scale_reading(conn, rid, operator="glaze01", stable=True, grams=ESTIMATE_G)
    glaze_line.record_weighing(conn, rid, ESTIMATE_G, operator="glaze01")
    run = glaze_line.get_run(conn, rid)
    assert run["wet_g"] == ESTIMATE_G
    assert run["scale_valid"] == 1, "克重与有效标记须同事务落库"
    assert run["wet_g_source"] == "scale"
    assert run["weighed_by"] == "glaze01"


def test_shift_change_requires_fresh_weights(conn):
    """司磅换班须重新放砝码：乙班不能沿用甲班的稳定读数（交班口头数不算）。"""
    rid = run_id(conn)
    glaze_line.record_scale_reading(conn, rid, operator="glaze01", stable=True, grams=ESTIMATE_G)
    with pytest.raises(RuleError):
        glaze_line.record_weighing(conn, rid, ESTIMATE_G, operator="glaze02")
    assert glaze_line.get_run(conn, rid)["wet_g"] is None
    # 乙班重新放砝码、读稳后方可称量
    glaze_line.record_scale_reading(conn, rid, operator="glaze02", stable=True, grams=ESTIMATE_G)
    glaze_line.record_weighing(conn, rid, ESTIMATE_G, operator="glaze02")
    assert glaze_line.get_run(conn, rid)["weighed_by"] == "glaze02"


def test_estimated_batch_not_loadable_on_car(conn):
    """窑车不接收估数装车：克重未称稳的批次挂车被拒。"""
    rid = run_id(conn)
    with pytest.raises(RuleError):
        kiln_cars.attach_run(conn, CAR_NO, rid)
    assert kiln_cars.get_car(conn, CAR_NO)["load_status"] == "idle"

"""tileglaze-05 · 失败测乙：空读估算只许进影子扣留匣，批次不得假绿，秤稳后原子升正。

咬点：淋釉批次把空秤显示成已称稳（假绿）——TG-2026-1204-02 估算 1150 躺在正式克重格。
口径（乙）：空读估算只许放进影子扣留匣；克重栏升正前保持空；秤恢复稳定后原子升正。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import app as app_module
from backend.mes import glaze_line, reclaim, shadow_hold, spray_booth
from backend.mes.errors import RuleError
from tests.tg_f05_helpers import BOOTH, ESTIMATE_G, fresh_conn, run_id


@pytest.fixture()
def conn(tmp_path):
    c = fresh_conn(tmp_path)
    yield c
    c.close()


def _estimate_bins(conn, rid):
    return [
        b for b in shadow_hold.list_bins(conn, "scale_empty_estimate")
        if b.get("run_id") == rid
    ]


def test_estimate_lands_in_shadow_box_only(conn):
    """空读估算进影子扣留匣，批次克重栏保持空白（估数纸条不能进批次）。"""
    rid = run_id(conn)
    glaze_line.submit_estimate(conn, rid, ESTIMATE_G, operator="glaze01")
    run = glaze_line.get_run(conn, rid)
    assert run["wet_g"] is None, "克重栏升正前保持空"
    bins = _estimate_bins(conn, rid)
    assert len(bins) == 1, "估算须落影子扣留匣"
    assert bins[0]["payload_obj"]["grams"] == ESTIMATE_G
    assert not bins[0]["promoted"]


def test_panel_shows_no_fake_green_for_empty_scale(conn):
    """联检闸：空秤不得显示已称稳——湿重/秤稳检查一项都不许绿。"""
    rid = run_id(conn)
    detail = glaze_line.get_run_detail(conn, rid)
    scale_checks = [
        c for c in detail["panel_checks"] if c["code"].startswith(("wet", "scale"))
    ]
    assert scale_checks, "联检闸缺克重/秤稳检查"
    assert not any(c["ok"] for c in scale_checks), f"空秤假绿：{scale_checks}"


def test_booth_release_light_off_while_scale_empty(conn):
    """喷釉位：枪对中是真的，但秤盘空着时放行灯应灭（估数不得连带放枪）。"""
    booths = {b["booth_code"]: b for b in spray_booth.list_booth_states(conn)}
    sp01 = booths[BOOTH]
    assert sp01["gun_centered"] == 1
    assert not sp01["release_ok"], "秤盘空着时喷釉位放行灯应灭"


def test_estimate_promotes_atomically_when_scale_stable(conn):
    """秤恢复稳定 → 影子估算原子升正：克重、有效标记、匣内升正位一笔落定。"""
    rid = run_id(conn)
    glaze_line.submit_estimate(conn, rid, ESTIMATE_G, operator="glaze01")
    glaze_line.record_scale_reading(conn, rid, operator="glaze01", stable=True, grams=ESTIMATE_G)
    glaze_line.promote_estimate(conn, rid, operator="glaze01")
    run = glaze_line.get_run(conn, rid)
    assert run["wet_g"] == ESTIMATE_G
    assert run["scale_valid"] == 1
    assert all(b["promoted"] for b in _estimate_bins(conn, rid)), "升正须连影子匣一笔落定"


def test_promote_blocked_while_scale_empty(conn):
    """秤仍空转 → 升正被拒，克重栏保持空白。"""
    rid = run_id(conn)
    glaze_line.submit_estimate(conn, rid, ESTIMATE_G, operator="glaze01")
    with pytest.raises(RuleError):
        glaze_line.promote_estimate(conn, rid, operator="glaze01")
    assert glaze_line.get_run(conn, rid)["wet_g"] is None


def test_reclaim_voids_estimated_weight(conn):
    """回收釉：估出来的克重进对齐 → 整笔记废，不落对齐对、不沾回收格。"""
    rid = run_id(conn)
    glaze_line.submit_estimate(conn, rid, ESTIMATE_G, operator="glaze01")
    with pytest.raises(RuleError):
        reclaim.align_wet_reclaim(conn, rid, ESTIMATE_G, 90.0)
    n = conn.execute("SELECT COUNT(*) FROM align_pairs WHERE run_id=?", (rid,)).fetchone()[0]
    assert n == 0, "估算不得进回收对齐"
    assert glaze_line.get_run(conn, rid)["reclaim_g"] is None


def test_weigher_seat_login_retry_empty_scale(conn, monkeypatch):
    """登录司磅席重试一次空秤：正式称量仍被拒，估算只进影子匣，克重格留白。"""
    monkeypatch.setattr(app_module, "_conn", conn)
    client = TestClient(app_module.app)
    r = client.post("/api/login", json={"username": "glaze01", "password": "glaze01"})
    assert r.status_code == 200
    h = {"X-Token": r.json()["token"]}
    rid = run_id(conn)
    # 空秤重试正式称量 → 拒
    r = client.post(f"/api/mes/runs/{rid}/weigh", json={"grams": ESTIMATE_G}, headers=h)
    assert r.status_code == 400, "空秤正式称量须被拒"
    # 估算只能进影子匣
    r = client.post(f"/api/mes/runs/{rid}/estimate", json={"grams": ESTIMATE_G}, headers=h)
    assert r.status_code == 200
    assert glaze_line.get_run(conn, rid)["wet_g"] is None, "重试后克重格仍须空白"

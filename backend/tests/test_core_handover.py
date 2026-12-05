"""芯样交接（C902）验收回归测试。

覆盖任务描述中的全部硬约束：
- C902 拆出两袋与交出事件、交接时间线含去向/责任人/时间；
- 并排看板按接收点分列同源不同接收点记录，两个有效待办；
- 旧号/旧封签/补贴新封签/新号解析到同一个物理乙袋，无第二个实物；
- 甲袋已签收归属不随乙袋改签改变；
- 两份同批请求均登记未交付，冲突下并发领取只发一份接收凭证；
- 未中选点保留初始申请并可看到转送依据；
- 新旧封签核验到同一次乙袋实际交付；
- 签收结果回写材料取样清单。
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest

from app.services.core_handover import CoreHandoverService


@pytest.fixture()
def svc(tmp_path):
    return CoreHandoverService(db_path=tmp_path / "handover.sqlite3", sync_material=False)


def _bag(svc, bag_id):
    return next(b for b in svc.overview()["state"]["bags"] if b["bag_id"] == bag_id)


def test_canonical_c902_scenario_seeded(svc):
    state = svc.overview()["state"]
    assert state["source_cases"][0]["source_code"] == "C902"
    bags = {b["bag_id"]: b for b in state["bags"]}
    assert set(bags) == {"BAG-C902-A", "BAG-C902-B"}
    assert bags["BAG-C902-A"]["status"] == "已签收"
    assert bags["BAG-C902-A"]["current_receipt_id"] == "RCPT-C902-A-001"
    assert bags["BAG-C902-B"]["status"] == "待分送"
    assert not bags["BAG-C902-B"]["current_receipt_id"]
    assert all(b["review"]["status"] == "已复核" for b in state["bags"])
    b_requests = [r for r in state["requests"] if r["bag_id"] == "BAG-C902-B"]
    assert {r["point_id"] for r in b_requests} == {"LAB-COMP", "LAB-ORIG"}
    assert all(r["status"] == "已登记" and r["initial"] for r in b_requests)
    assert len(state["basis"]) == 1 and state["basis"][0]["bag_id"] == "BAG-C902-B"


def test_timeline_has_split_and_handover_out_with_owner_destination_time(svc):
    result = svc.timeline(source="C902")
    assert result["ok"]
    items = result["items"]
    kinds = [e["kind"] for e in items]
    assert "split" in kinds
    assert "handover_out" in kinds
    split = next(e for e in items if e["kind"] == "split")
    assert "甲袋" in split["title"] and "乙袋" in split["title"]
    for event in items:
        assert event["time"], event
        assert event["destination"], event
        assert event["owner"], event


def test_board_lists_same_source_different_points(svc):
    board = svc.board("C902")
    assert board["ok"]
    columns = {c["point_id"]: c for c in board["columns"]}
    assert {"LAB-JIA", "LAB-COMP", "LAB-ORIG"} <= set(columns)
    assert columns["LAB-COMP"]["qualified"] is True
    assert columns["LAB-ORIG"]["qualified"] is True
    assert columns["LAB-COMP"]["active_todo_count"] == 1
    assert columns["LAB-ORIG"]["active_todo_count"] == 1
    assert any(t["request_id"] == "REQ-C902-B-COMP" for t in columns["LAB-COMP"]["todos"])
    assert any(t["request_id"] == "REQ-C902-B-ORIG" for t in columns["LAB-ORIG"]["todos"])
    # 两个收件点都能看到转送依据
    assert columns["LAB-COMP"]["basis"] and columns["LAB-ORIG"]["basis"]
    assert board["same_source"]["physical_bag_count"] == 2
    assert board["same_source"]["ownership_conflict"] is True


@pytest.mark.parametrize(
    "code",
    ["C902-B", "FS-C902-B-01", "C902-Y2", "FS-C902-B-02", "BAG-C902-B"],
)
def test_old_and_new_codes_resolve_same_physical_bag(svc, code):
    resolved = svc.resolve(code)
    assert resolved is not None
    assert resolved["resolved"] == "bag"
    assert resolved["bag"]["bag_id"] == "BAG-C902-B"


def test_original_code_shows_both_split_bags(svc):
    resolved = svc.resolve("C902")
    assert resolved["resolved"] == "source"
    assert resolved["physical_bag_count"] == 2
    assert {b["bag_id"] for b in resolved["bags"]} == {"BAG-C902-A", "BAG-C902-B"}


def test_jia_signed_record_unchanged_after_yi_claim(svc):
    before = svc.verify(voucher_no="XSPZ-C902-A-20261203-01")["verification"]
    assert before["receiver_person"] == "陈默"
    receipt, message = svc.claim(
        code="FS-C902-B-02", point_id="LAB-COMP", receiver_signer="许衡"
    )
    assert receipt is not None, message
    after = svc.verify(voucher_no="XSPZ-C902-A-20261203-01")["verification"]
    assert after["status"] == "当前签收"
    assert after["point_id"] == "LAB-JIA"
    assert after["receiver_person"] == "陈默"
    assert after["handover_person"] == "林浩"
    assert len(after["signatures"]) == 2
    jia_bag = svc.resolve("FS-C902-A-01")["bag"]
    assert jia_bag["current_receipt_id"] == "RCPT-C902-A-001"


def test_concurrent_claims_issue_exactly_one_voucher(tmp_path):
    db = tmp_path / "concurrent.sqlite3"
    service = CoreHandoverService(db_path=db, sync_material=False)

    def claim(index):
        # 每个线程使用独立服务实例，但指向同一个 SQLite 文件
        worker = CoreHandoverService(db_path=db, sync_material=False)
        return worker.claim(
            bag_id="BAG-C902-B",
            point_id="LAB-COMP" if index % 2 == 0 else "LAB-ORIG",
            receiver_signer=f"竞取人{index}",
        )

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(claim, range(16)))

    successes = [receipt for receipt, message in results if receipt is not None]
    failures = [message for receipt, message in results if receipt is None]
    assert len(successes) == 1
    assert len(failures) == 15
    assert all("接收凭证" in m for m in failures)

    state = service.overview()["state"]
    active = [
        r for r in state["receipts"]
        if r["bag_id"] == "BAG-C902-B" and r.get("status") == "当前签收"
    ]
    assert len(active) == 1
    assert len({r["voucher_no"] for r in active}) == 1
    # 甲袋凭证始终唯一且未被触碰
    assert len([r for r in state["receipts"] if r["bag_id"] == "BAG-C902-A"]) == 1


def test_duplicate_claim_same_physical_bag_rejected(svc):
    first, msg = svc.claim(bag_id="BAG-C902-B", point_id="LAB-COMP", receiver_signer="许衡")
    assert first is not None, msg
    second, conflict = svc.claim(
        code="C902-Y2", point_id="LAB-ORIG", receiver_signer="吴迪"
    )
    assert second is None
    assert "同一实物重复接收" in conflict and "只准发一份接收凭证" in conflict
    state = svc.overview()["state"]
    assert len([r for r in state["receipts"] if r["bag_id"] == "BAG-C902-B"]) == 1


def test_losing_point_keeps_initial_request_and_sees_basis(svc):
    receipt, _ = svc.claim(bag_id="BAG-C902-B", point_id="LAB-COMP", receiver_signer="许衡")
    assert receipt is not None
    board = svc.board("C902")
    orig = next(c for c in board["columns"] if c["point_id"] == "LAB-ORIG")
    initial = next(t for t in orig["todos"] if t["request_id"] == "REQ-C902-B-ORIG")
    assert initial["status"] == "已登记"
    assert initial["initial"] is True
    assert orig["basis"], "未中选收件点必须能看到转送依据"
    assert orig["basis"][0]["to_point_id"] == "LAB-COMP"
    comp = next(c for c in board["columns"] if c["point_id"] == "LAB-COMP")
    won = next(t for t in comp["todos"] if t["request_id"] == "REQ-C902-B-COMP")
    assert won["status"] == "已交付签收"
    assert won["receipt_id"] == receipt["receipt_id"]


def test_old_and_new_seals_verify_same_delivery_and_point(svc):
    receipt, _ = svc.claim(bag_id="BAG-C902-B", point_id="LAB-COMP", receiver_signer="许衡")
    old_view = svc.verify(code="FS-C902-B-01")["verification"]
    new_view = svc.verify(code="FS-C902-B-02")["verification"]
    new_code_view = svc.verify(code="C902-Y2")["verification"]
    assert old_view["voucher_no"] == new_view["voucher_no"] == new_code_view["voucher_no"] == receipt["voucher_no"]
    assert old_view["sampling_location"] == new_view["sampling_location"]
    assert old_view["point_id"] == "LAB-COMP"
    assert old_view["handover_person"] == "林浩"
    assert {s["role"] for s in old_view["signatures"]} == {"移交人", "接收人"}


def test_reroute_adds_alias_without_second_physical_bag(svc):
    bag, message = svc.reroute(
        code="C902-B",
        new_seal_code="FS-C902-B-03",
        new_code="C902-Y3",
        target_point_id="LAB-COMP",
        reason="测试性补贴封签",
    )
    assert bag is not None and bag["bag_id"] == "BAG-C902-B"
    resolved = svc.resolve("C902-Y3")
    assert resolved["bag"]["bag_id"] == "BAG-C902-B"
    state = svc.overview()["state"]
    assert len([b for b in state["bags"] if b["source_code"] == "C902"]) == 2
    # 重复贴同一封签幂等
    again, msg = svc.reroute(new_seal_code="FS-C902-B-03", code="C902-B")
    assert again is not None and "未重复建袋" in msg


def test_dispatch_single_destination_enforced(svc):
    bag, msg = svc.dispatch(bag_id="BAG-C902-B", point_id="LAB-COMP")
    assert bag is not None, msg
    assert bag["destination_point_id"] == "LAB-COMP"
    conflict, bad = svc.dispatch(bag_id="BAG-C902-B", point_id="LAB-ORIG")
    assert conflict is None and "只能交到一个实验点" in bad
    # 已签收后不允许再分送
    receipt, _ = svc.claim(bag_id="BAG-C902-B", point_id="LAB-COMP", receiver_signer="许衡")
    assert receipt is not None
    _, msg2 = svc.dispatch(bag_id="BAG-C902-B", point_id="LAB-ORIG")
    assert "接收凭证" in msg2


def test_register_extra_request_requires_qualified_point(svc):
    req, msg = svc.register_request(point_id="LAB-ORIG", purpose="追加同批申请", applicant="吴迪")
    assert req is not None and req["status"] == "已登记", msg
    assert req["request_id"].startswith("REQ-C902-B-LAB-ORIG-")
    bad, bad_msg = svc.register_request(point_id="LAB-UNKNOWN")
    assert bad is None and "未登记" in bad_msg


def test_claim_writes_back_material_checklist(tmp_path, monkeypatch):
    material_rows = [{"id": 1, "取样编号": "MATE-0001", "status": "草稿"}]

    class FakeWorkbenchStore:
        # 与 app.store.Store.edit 的契约一致：edit 不 yield 列表，
        # 事务内通过 rows(module) 取得同一份记录 list。
        @contextmanager
        def edit(self, module):
            assert module == "material"
            yield

        def rows(self, module):
            assert module == "material"
            return material_rows

    import app.services.core_handover as handover_module

    monkeypatch.setattr(handover_module, "workbench_store", FakeWorkbenchStore())
    svc = CoreHandoverService(db_path=tmp_path / "writeback.sqlite3", sync_material=True)

    receipt, message = svc.claim(
        code="C902-B", point_id="LAB-ORIG", receiver_signer="吴迪", handover_signer="林浩"
    )
    assert receipt is not None, message
    synced = [r for r in material_rows if r.get("接收凭证") == receipt["voucher_no"]]
    assert len(synced) == 1
    row = synced[0]
    assert row["关联芯样"] == "BAG-C902-B"
    assert row["取样编号"] == "QY-C902-B"
    assert "已签收" in row["签收结果"]
    assert "吴迪" in row["负责人"]
    assert "K12+300" in row["附注"] and "林浩" in row["附注"]
    assert row["status"] == "已确认" and row["pending"] is False


def test_reset_restores_canonical_conflict(svc):
    svc.claim(bag_id="BAG-C902-B", point_id="LAB-COMP", receiver_signer="许衡")
    result = svc.reset()
    assert result["ok"]
    state = svc.overview()["state"]
    assert not _bag(svc, "BAG-C902-B")["current_receipt_id"]
    # 重置后只剩甲袋的种子凭证，乙袋无任何凭证
    assert len([r for r in state["receipts"] if r["bag_id"] == "BAG-C902-B"]) == 0
    assert len(state["receipts"]) == 1
    assert state["receipts"][0]["bag_id"] == "BAG-C902-A"
    board = svc.board("C902")
    assert board["same_source"]["ownership_conflict"] is True


def test_fastapi_routes_registered():
    """路由装配检查：交接接口已挂到应用（经 OpenAPI 路径表核对）。"""
    from app.main import app

    paths = set(app.openapi()["paths"].keys())
    for expected in [
        "/api/core/handover/overview",
        "/api/core/handover/timeline",
        "/api/core/handover/board",
        "/api/core/handover/resolve",
        "/api/core/handover/claim",
        "/api/core/handover/requests",
        "/api/core/handover/reroute",
        "/api/core/handover/dispatch",
        "/api/core/handover/verify",
        "/api/core/handover/action",
    ]:
        assert expected in paths, expected


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

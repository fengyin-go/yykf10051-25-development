"""芯样实物交接领域服务（C902 场景）。

业务约定（对应芯样交接验收口径）：

* 物理事实以「物理袋」为唯一身份：原号 C902、物理子样号、旧封签号、改签补贴的
  新封签号/新号都只是同一个物理袋的查询别名，不得因改签产生第二个实物。
* 交接时间线按袋记录每个事件的去向、责任人和时间。
* 并排看板按接收点分列，列出同源（C902 同批）而接收点不同的待办与签收记录。
* 同一物理袋只允许存在一个「当前签收」接收凭证；并发领取由 SQLite
  ``BEGIN IMMEDIATE`` 事务串行化，失败者拿到冲突说明而不是第二张凭证。
* 领取签收后把签收结果回写材料取样清单（material 模块行）。
* 已签收的甲袋归属不因乙袋改签/改送而改变。
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from app.store import store as workbench_store

SOURCE_CODE = "C902"

# 实验点 / 接收点台账
POINTS: list[dict[str, Any]] = [
    {
        "point_id": "LAB-JIA",
        "name": "甲接收点（甲实验室）",
        "short_name": "甲接收点",
        "kind": "receiver",
        "contact": "陈默",
        "qualified": True,
        "role": "最先领取甲袋并完成签收",
    },
    {
        "point_id": "LAB-COMP",
        "name": "同批对照实验点",
        "short_name": "对照实验点",
        "kind": "test",
        "contact": "许衡",
        "qualified": True,
        "role": "负责与已签收的甲袋 C902-A 做同批对照试验",
    },
    {
        "point_id": "LAB-ORIG",
        "name": "原分送约定实验点",
        "short_name": "原约定实验点",
        "kind": "test",
        "contact": "吴迪",
        "qualified": True,
        "role": "按原分送约定接收 C902 乙袋",
    },
]


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _compact_now() -> str:
    return datetime.now().strftime("%Y%m%d%H%M%S")


def build_canonical_state() -> dict[str, Any]:
    """构造任务描述的 C902 初始场景：甲袋已归甲签收，乙袋双码待分送、两请求冲突。"""
    points = [dict(p) for p in POINTS]
    state: dict[str, Any] = {
        "version": 1,
        "source_cases": [
            {
                "source_code": SOURCE_CODE,
                "core_no": SOURCE_CODE,
                "batch_no": "PC20261201-C902",
                "name": "C902 路面芯样（K12+300 上行）",
                "sampling_location": "K12+300 上行行车道芯样位",
                "sampling_point": "K12+300",
                "sampler": "林浩",
                "sampled_at": "2026-12-01 09:10",
                "note": "同一根 C902 芯样现场拆出甲、乙两个物理袋，同批登记。",
            }
        ],
        "points": points,
        "bags": [
            {
                "bag_id": "BAG-C902-A",
                "bag_label": "甲袋",
                "physical_code": "C902-A",
                "source_code": SOURCE_CODE,
                "batch_no": "PC20261201-C902",
                "sampling_location": "K12+300 上行行车道（C902 芯样上段）",
                "diameter": "φ100mm",
                "seals": [
                    {
                        "seal_code": "FS-C902-A-01",
                        "label": "原封签",
                        "kind": "旧封签",
                        "issued_at": "2026-12-01 10:08",
                        "active": True,
                    }
                ],
                "code_aliases": ["C902-A", "FS-C902-A-01"],
                "review": {
                    "status": "已复核",
                    "reviewer": "周岚",
                    "reviewed_at": "2026-12-02 14:20",
                    "conclusion": "合格",
                },
                "status": "已签收",
                "current_receipt_id": "RCPT-C902-A-001",
                "destination_point_id": "LAB-JIA",
                "owner": "甲·陈默（甲接收点）",
            },
            {
                "bag_id": "BAG-C902-B",
                "bag_label": "乙袋",
                "physical_code": "C902-B",
                "source_code": SOURCE_CODE,
                "batch_no": "PC20261201-C902",
                "sampling_location": "K12+300 上行行车道（C902 芯样下段）",
                "diameter": "φ100mm",
                "seals": [
                    {
                        "seal_code": "FS-C902-B-01",
                        "label": "旧封签",
                        "kind": "旧封签",
                        "issued_at": "2026-12-01 10:08",
                        "active": True,
                    },
                    {
                        "seal_code": "FS-C902-B-02",
                        "label": "补贴封签",
                        "kind": "改签新封签",
                        "new_code": "C902-Y2",
                        "issued_at": "2026-12-03 15:40",
                        "active": True,
                        "note": "改签后补贴封签，新号 C902-Y2 仍指向同一物理乙袋",
                    },
                ],
                "code_aliases": [
                    "C902-B",
                    "FS-C902-B-01",
                    "C902-Y2",
                    "FS-C902-B-02",
                ],
                "review": {
                    "status": "已复核",
                    "reviewer": "周岚",
                    "reviewed_at": "2026-12-02 14:26",
                    "conclusion": "合格",
                },
                "status": "待分送",
                "current_receipt_id": None,
                "destination_point_id": None,
                "planned_point_id": "LAB-COMP",
                "owner": "仓库待分送区（仓管 孙敏）",
                "reroute_basis_id": "BASIS-C902-B-GQ01",
            },
        ],
        "events": [
            {
                "event_id": "EVT-C902-01",
                "time": "2026-12-01 09:10",
                "kind": "sample",
                "kind_label": "采样登记",
                "title": "C902 芯样采集登记",
                "source_code": SOURCE_CODE,
                "bag_id": None,
                "bag_label": None,
                "destination": "现场样品登记台",
                "owner": "采样人 林浩",
                "actor": "林浩",
                "detail": "在 K12+300 上行行车道采集 C902 芯样，原号 C902 登记，同批批次 PC20261201-C902。",
            },
            {
                "event_id": "EVT-C902-02",
                "time": "2026-12-01 10:05",
                "kind": "split",
                "kind_label": "拆袋拆分",
                "title": "C902 拆出甲袋、乙袋两个物理袋",
                "source_code": SOURCE_CODE,
                "bag_id": None,
                "bag_label": "甲袋、乙袋",
                "destination": "样品封装台",
                "owner": "封装员 赵琦",
                "actor": "赵琦",
                "detail": "同一 C902 芯样按试验用途拆为两个物理子样：甲袋 C902-A、乙袋 C902-B；拆出事件可按原号 C902 追查。",
            },
            {
                "event_id": "EVT-C902-03",
                "time": "2026-12-01 10:08",
                "kind": "pack",
                "kind_label": "封装贴签",
                "title": "甲袋 C902-A 封装并加贴原封签 FS-C902-A-01",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-A",
                "bag_label": "甲袋",
                "destination": "芯样暂存柜 A-03",
                "owner": "封装员 赵琦",
                "actor": "赵琦",
                "detail": "甲袋为独立物理子样，封签号 FS-C902-A-01。",
            },
            {
                "event_id": "EVT-C902-04",
                "time": "2026-12-01 10:08",
                "kind": "pack",
                "kind_label": "封装贴签",
                "title": "乙袋 C902-B 封装并加贴旧封签 FS-C902-B-01",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-B",
                "bag_label": "乙袋",
                "destination": "芯样暂存柜 A-03",
                "owner": "封装员 赵琦",
                "actor": "赵琦",
                "detail": "乙袋为独立物理子样，旧封签号 FS-C902-B-01；改签前按原分送约定指向原约定实验点。",
            },
            {
                "event_id": "EVT-C902-05",
                "time": "2026-12-02 14:20",
                "kind": "review",
                "kind_label": "复核完成",
                "title": "甲袋复核完成，结论合格",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-A",
                "bag_label": "甲袋",
                "destination": "复核室",
                "owner": "复核人 周岚",
                "actor": "周岚",
                "detail": "甲袋 C902-A 核对采样位置与直径，复核合格。",
            },
            {
                "event_id": "EVT-C902-06",
                "time": "2026-12-02 14:26",
                "kind": "review",
                "kind_label": "复核完成",
                "title": "乙袋复核完成，结论合格",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-B",
                "bag_label": "乙袋",
                "destination": "复核室",
                "owner": "复核人 周岚",
                "actor": "周岚",
                "detail": "乙袋 C902-B 核对采样位置与直径，复核合格，具备分送条件。",
            },
            {
                "event_id": "EVT-C902-07",
                "time": "2026-12-02 16:00",
                "kind": "handover_out",
                "kind_label": "交出移交",
                "title": "甲袋交出：采样组向仓库交接台移交",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-A",
                "bag_label": "甲袋",
                "destination": "仓库待分送区",
                "owner": "移交人 林浩；接收仓管 孙敏",
                "actor": "林浩",
                "detail": "交出事件记录移交人林浩与仓库接收人孙敏，封签完好。",
            },
            {
                "event_id": "EVT-C902-08",
                "time": "2026-12-02 16:06",
                "kind": "handover_out",
                "kind_label": "交出移交",
                "title": "乙袋交出：采样组向仓库交接台移交",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-B",
                "bag_label": "乙袋",
                "destination": "仓库待分送区",
                "owner": "移交人 林浩；接收仓管 孙敏",
                "actor": "林浩",
                "detail": "交出事件记录移交人林浩与仓库接收人孙敏，旧封签 FS-C902-B-01 完好。",
            },
            {
                "event_id": "EVT-C902-09",
                "time": "2026-12-03 09:30",
                "kind": "claim",
                "kind_label": "领取签收",
                "title": "甲先收甲袋：甲接收点签收并取得接收凭证",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-A",
                "bag_label": "甲袋",
                "destination": "甲接收点（甲实验室）",
                "owner": "甲·陈默",
                "actor": "陈默（接收人）／林浩（移交人）",
                "voucher_no": "XSPZ-C902-A-20261203-01",
                "detail": "甲率先领取甲袋 C902-A，双方签收，发放芯样收样凭证 XSPZ-C902-A-20261203-01；该当前签收此后不因乙袋改签受影响。",
            },
            {
                "event_id": "EVT-C902-10",
                "time": "2026-12-03 10:15",
                "kind": "request",
                "kind_label": "请求登记",
                "title": "同批请求①：同批对照实验点申请乙袋做对照",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-B",
                "bag_label": "乙袋",
                "destination": "同批对照实验点（LAB-COMP）",
                "owner": "申请人 许衡",
                "actor": "许衡",
                "request_id": "REQ-C902-B-COMP",
                "detail": "两份同批请求之一：申请乙袋与已签收甲袋 C902-A 做同批对照试验，实验点资质合格。",
            },
            {
                "event_id": "EVT-C902-11",
                "time": "2026-12-03 10:22",
                "kind": "request",
                "kind_label": "请求登记",
                "title": "同批请求②：原分送约定实验点申请乙袋",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-B",
                "bag_label": "乙袋",
                "destination": "原分送约定实验点（LAB-ORIG）",
                "owner": "申请人 吴迪",
                "actor": "吴迪",
                "request_id": "REQ-C902-B-ORIG",
                "detail": "两份同批请求之二：按原分送约定接收乙袋，实验点资质合格；请求已登记但尚未交付。",
            },
            {
                "event_id": "EVT-C902-12",
                "time": "2026-12-03 15:40",
                "kind": "reroute",
                "kind_label": "改签补贴封签",
                "title": "乙袋改签并补贴新封签 FS-C902-B-02（新号 C902-Y2）",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-B",
                "bag_label": "乙袋",
                "destination": "改送至同批对照实验点（LAB-COMP）",
                "owner": "仓库管理员 孙敏",
                "actor": "孙敏",
                "basis_id": "BASIS-C902-B-GQ01",
                "detail": (
                    "办理改签单 GQ-C902-B-20261203-01：补贴封签 FS-C902-B-02 并标注新号 C902-Y2；"
                    "旧号 C902-B/旧封签 FS-C902-B-01 与新号同为物理乙袋 BAG-C902-B 的别名，没有第二个实物。"
                    "改签转送依据见 BASIS-C902-B-GQ01。"
                ),
            },
            {
                "event_id": "EVT-C902-13",
                "time": "2026-12-03 16:00",
                "kind": "dispatch_todo",
                "kind_label": "分送待办",
                "title": "同一份乙袋分送尚未发车，两个实验点各有一个有效待办",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-B",
                "bag_label": "乙袋",
                "destination": "仓库分送调度台",
                "owner": "仓库管理员 孙敏",
                "actor": "孙敏",
                "detail": "仓库只处理同一份 C902 乙袋分送单；LAB-COMP 与 LAB-ORIG 的两个有效待办都可核对请求与转送依据。",
            },
        ],
        "requests": [
            {
                "request_id": "REQ-C902-B-COMP",
                "batch_no": "PC20261201-C902",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-B",
                "point_id": "LAB-COMP",
                "purpose": "与甲袋 C902-A（甲已签收）做同批对照试验，需要乙袋实物",
                "applicant": "许衡",
                "contact": "许衡",
                "registered_at": "2026-12-03 10:15",
                "status": "已登记",
                "initial": True,
                "note": "两份同批请求之一；改签后的拟送接收点",
            },
            {
                "request_id": "REQ-C902-B-ORIG",
                "batch_no": "PC20261201-C902",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-B",
                "point_id": "LAB-ORIG",
                "purpose": "按原分送约定接收 C902 乙袋并完成原约定试验",
                "applicant": "吴迪",
                "contact": "吴迪",
                "registered_at": "2026-12-03 10:22",
                "status": "已登记",
                "initial": True,
                "note": "两份同批请求之一；原分送约定接收点，改签后仍保留初始申请",
            },
        ],
        "basis": [
            {
                "basis_id": "BASIS-C902-B-GQ01",
                "type": "改签转送依据",
                "document": "改签单 GQ-C902-B-20261203-01",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-B",
                "from_point_id": "LAB-ORIG",
                "to_point_id": "LAB-COMP",
                "reason": (
                    "为使乙袋与已由甲接收的甲袋 C902-A 完成同批对照，乙袋办理改签并补贴封签；"
                    "本次安排仅将乙袋交到一个实验点（同批对照实验点）。原约定实验点的初始申请 REQ-C902-B-ORIG 保留有效，"
                    "可凭本转送依据核对去向。"
                ),
                "operator": "仓库管理员 孙敏",
                "created_at": "2026-12-03 15:40",
                "visible_to": ["LAB-COMP", "LAB-ORIG", "LAB-JIA"],
            }
        ],
        "receipts": [
            {
                "receipt_id": "RCPT-C902-A-001",
                "voucher_no": "XSPZ-C902-A-20261203-01",
                "source_code": SOURCE_CODE,
                "bag_id": "BAG-C902-A",
                "point_id": "LAB-JIA",
                "receiver_signer": "陈默",
                "receiver_role": "甲接收点签收人（甲）",
                "handover_signer": "林浩",
                "handover_role": "采样移交人",
                "issued_at": "2026-12-03 09:30",
                "signed_at": "2026-12-03 09:30",
                "status": "当前签收",
                "signatures": [
                    {"role": "移交人", "name": "林浩", "signed_at": "2026-12-02 16:00"},
                    {"role": "接收人", "name": "陈默", "signed_at": "2026-12-03 09:30"},
                ],
                "remark": "甲先收甲袋；乙袋后续改签不影响本签收归属。",
                "material_synced": False,
                "material_no": None,
            }
        ],
        "counters": {"event": 13, "request": 2, "receipt": 1, "basis": 1, "dispatch": 0},
    }
    return state


class HandoverStateStore:
    """芯样交接状态的 SQLite JSON 仓库；写事务用 BEGIN IMMEDIATE 串行化。"""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else workbench_store.path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path, timeout=15) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS core_handover_state ("
                "id INTEGER PRIMARY KEY CHECK (id = 1), "
                "payload TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            row = db.execute("SELECT id FROM core_handover_state WHERE id = 1").fetchone()
            if row is None:
                db.execute(
                    "INSERT INTO core_handover_state (id, payload, updated_at) VALUES (1, ?, ?)",
                    (json.dumps(build_canonical_state(), ensure_ascii=False), _now()),
                )
            db.commit()

    def load(self) -> dict[str, Any]:
        with sqlite3.connect(self.path, timeout=15) as db:
            row = db.execute(
                "SELECT payload FROM core_handover_state WHERE id = 1"
            ).fetchone()
        if row is None:  # 极端情况下表被清空时重建标准场景
            fresh = build_canonical_state()
            self.replace(fresh)
            return fresh
        return json.loads(row[0])

    @contextmanager
    def transaction(self) -> Iterator[dict[str, Any]]:
        db = sqlite3.connect(self.path, timeout=15)
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT payload FROM core_handover_state WHERE id = 1"
            ).fetchone()
            state = json.loads(row[0])
            yield state
            db.execute(
                "UPDATE core_handover_state SET payload = ?, updated_at = ? WHERE id = 1",
                (json.dumps(state, ensure_ascii=False), _now()),
            )
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def replace(self, state: dict[str, Any]) -> None:
        with self.transaction() as current:
            current.clear()
            current.update(json.loads(json.dumps(state, ensure_ascii=False)))


class CoreHandoverService:
    """芯样交接视图与实物追查的领域服务。"""

    def __init__(self, db_path: str | Path | None = None, *, sync_material: bool = True) -> None:
        self.store = HandoverStateStore(db_path)
        self.sync_material_enabled = sync_material
        if sync_material:
            self.sync_seed_receipts()

    # ------------------------------------------------------------------ 读取
    def overview(self) -> dict[str, Any]:
        state = self.store.load()
        return {"ok": True, "generated_at": _now(), "state": state}

    def _point_map(self, state: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return {p["point_id"]: p for p in state["points"]}

    def _find_bag(self, state: dict[str, Any], *, bag_id: str | None, code: str | None) -> dict[str, Any] | None:
        if bag_id:
            return next((b for b in state["bags"] if b["bag_id"] == bag_id), None)
        if code:
            return self._resolve_bag(state, code)
        return None

    def _alias_names(self, bag: dict[str, Any]) -> list[str]:
        names = [bag["bag_id"], bag["physical_code"], *bag.get("code_aliases", [])]
        for seal in bag.get("seals", []):
            names.append(seal["seal_code"])
            if seal.get("new_code"):
                names.append(seal["new_code"])
        return [n for n in dict.fromkeys(names) if n]

    def _resolve_bag(self, state: dict[str, Any], code: str) -> dict[str, Any] | None:
        key = code.strip().casefold()
        for bag in state["bags"]:
            if any(name.casefold() == key for name in self._alias_names(bag)):
                return bag
        return None

    def _current_receipt(self, state: dict[str, Any], bag: dict[str, Any]) -> dict[str, Any] | None:
        if bag.get("current_receipt_id"):
            return next(
                (r for r in state["receipts"] if r["receipt_id"] == bag["current_receipt_id"]),
                None,
            )
        return next(
            (r for r in state["receipts"] if r["bag_id"] == bag["bag_id"] and r.get("status") == "当前签收"),
            None,
        )

    def _bag_dto(self, state: dict[str, Any], bag: dict[str, Any]) -> dict[str, Any]:
        dto = dict(bag)
        dto["aliases"] = [
            {"code": code, "kind": self._alias_kind(bag, code)} for code in self._alias_names(bag)
        ]
        dto["current_receipt"] = self._current_receipt(state, bag)
        point = self._point_map(state).get(bag.get("destination_point_id") or "")
        dto["destination_point_name"] = point["name"] if point else None
        return dto

    @staticmethod
    def _alias_kind(bag: dict[str, Any], code: str) -> str:
        if code == bag["physical_code"]:
            return "物理子样号"
        if code == bag["bag_id"]:
            return "内部物理袋身份"
        for seal in bag.get("seals", []):
            if seal["seal_code"] == code:
                return seal.get("kind", "封签号")
            if seal.get("new_code") == code:
                return f"新号（{seal['label']}）"
        return "查询别名"

    def timeline(self, *, source: str | None = None, code: str | None = None) -> dict[str, Any]:
        state = self.store.load()
        source_code = source or SOURCE_CODE
        if code:
            resolved = self.resolve(code)
            if resolved is None:
                return {"ok": False, "message": f"未找到编码 {code} 对应的芯样实物"}
            source_code = resolved.get("source_code") or source_code
        items = [e for e in state["events"] if e.get("source_code") == source_code]
        items = sorted(items, key=lambda e: (e.get("time", ""), e.get("event_id", "")))
        return {"ok": True, "source_code": source_code, "items": items}

    def board(self, source: str = SOURCE_CODE) -> dict[str, Any]:
        """按接收点并排组装同源看板列。"""
        state = self.store.load()
        points = self._point_map(state)
        source_bags = [b for b in state["bags"] if b.get("source_code") == source]
        source_requests = [r for r in state["requests"] if r.get("source_code") == source]
        source_basis = [b for b in state["basis"] if b.get("source_code") == source]
        source_receipts = [r for r in state["receipts"] if r.get("source_code") == source]

        columns: list[dict[str, Any]] = []
        for point in state["points"]:
            pid = point["point_id"]
            todos = [dict(r) for r in source_requests if r["point_id"] == pid]
            bag_ids: list[str] = []
            for req in todos:
                if req.get("bag_id") and req["bag_id"] not in bag_ids:
                    bag_ids.append(req["bag_id"])
            for receipt in source_receipts:
                if receipt["point_id"] == pid and receipt["bag_id"] not in bag_ids:
                    bag_ids.append(receipt["bag_id"])
            for bag in source_bags:
                if bag.get("destination_point_id") == pid and bag["bag_id"] not in bag_ids:
                    bag_ids.append(bag["bag_id"])
            records = [
                self._bag_dto(state, bag)
                for bid in bag_ids
                if (bag := next((b for b in source_bags if b["bag_id"] == bid), None)) is not None
            ]
            basis = [
                dict(b)
                for b in source_basis
                if pid in b.get("visible_to", []) or b.get("from_point_id") == pid or b.get("to_point_id") == pid
            ]
            for b in basis:
                b["from_point_name"] = points.get(b.get("from_point_id", ""), {}).get("name")
                b["to_point_name"] = points.get(b.get("to_point_id", ""), {}).get("name")
            columns.append(
                {
                    "point_id": pid,
                    "point_name": point["name"],
                    "short_name": point["short_name"],
                    "kind": point["kind"],
                    "contact": point["contact"],
                    "qualified": bool(point["qualified"]),
                    "role": point["role"],
                    "todos": todos,
                    "active_todo_count": sum(1 for r in todos if r["status"] == "已登记"),
                    "records": records,
                    "basis": basis,
                }
            )

        active_b_requests = [
            r for r in source_requests
            if r["bag_id"] == "BAG-C902-B" and r["status"] == "已登记"
        ]
        b_bag = next((b for b in source_bags if b["bag_id"] == "BAG-C902-B"), None)
        conflict = bool(
            b_bag is not None
            and not self._current_receipt(state, b_bag)
            and len({r["point_id"] for r in active_b_requests}) >= 2
        )
        return {
            "ok": True,
            "source_code": source,
            "source": next((s for s in state["source_cases"] if s["source_code"] == source), None),
            "columns": columns,
            "same_source": {
                "source_code": source,
                "batch_no": next((s.get("batch_no") for s in state["source_cases"] if s["source_code"] == source), None),
                "physical_bag_count": len(source_bags),
                "bags": [self._bag_dto(state, b) for b in source_bags],
                "active_request_count": sum(1 for r in source_requests if r["status"] == "已登记"),
                "current_receipt_count": len([r for r in source_receipts if r.get("status") == "当前签收"]),
                "ownership_conflict": conflict,
            },
            "summary": {
                "bag_total": len(source_bags),
                "signed_bag_total": sum(1 for b in source_bags if self._current_receipt(state, b)),
                "pending_request_total": sum(1 for r in source_requests if r["status"] == "已登记"),
                "point_total": len(state["points"]),
            },
        }

    def resolve(self, code: str) -> dict[str, Any] | None:
        """按原号/物理子样号/新旧封签/新号/凭证号追查实际对象。"""
        code = (code or "").strip()
        if not code:
            return None
        state = self.store.load()
        key = code.casefold()

        for source in state["source_cases"]:
            if source["source_code"].casefold() == key or source.get("core_no", "").casefold() == key:
                bags = [b for b in state["bags"] if b.get("source_code") == source["source_code"]]
                return {
                    "ok": True,
                    "query": code,
                    "resolved": "source",
                    "source_code": source["source_code"],
                    "source": source,
                    "bags": [self._bag_dto(state, b) for b in bags],
                    "physical_bag_count": len(bags),
                    "timeline": sorted(
                        (e for e in state["events"] if e.get("source_code") == source["source_code"]),
                        key=lambda e: (e.get("time", ""), e.get("event_id", "")),
                    ),
                }

        for receipt in state["receipts"]:
            if receipt["voucher_no"].casefold() == key or receipt["receipt_id"].casefold() == key:
                bag = next((b for b in state["bags"] if b["bag_id"] == receipt["bag_id"]), None)
                return {
                    "ok": True,
                    "query": code,
                    "resolved": "voucher",
                    "source_code": receipt["source_code"],
                    "receipt": receipt,
                    "bag": self._bag_dto(state, bag) if bag else None,
                }

        bag = self._resolve_bag(state, code)
        if bag is not None:
            return {
                "ok": True,
                "query": code,
                "resolved": "bag",
                "source_code": bag["source_code"],
                "bag": self._bag_dto(state, bag),
                "current_receipt": self._current_receipt(state, bag),
                "delivery": self._delivery_dto(state, bag),
                "timeline": sorted(
                    (e for e in state["events"] if e.get("bag_id") == bag["bag_id"]),
                    key=lambda e: (e.get("time", ""), e.get("event_id", "")),
                ),
            }
        return None

    def _delivery_dto(self, state: dict[str, Any], bag: dict[str, Any]) -> dict[str, Any] | None:
        receipt = self._current_receipt(state, bag)
        if receipt:
            point = self._point_map(state).get(receipt["point_id"], {})
            return {
                "delivered": True,
                "voucher_no": receipt["voucher_no"],
                "point_id": receipt["point_id"],
                "point_name": point.get("name"),
                "receiver_signer": receipt["receiver_signer"],
                "handover_signer": receipt["handover_signer"],
                "signed_at": receipt["signed_at"],
                "sampling_location": bag.get("sampling_location"),
            }
        dispatch = next(
            (e for e in reversed(state["events"]) if e.get("kind") == "dispatch" and e.get("bag_id") == bag["bag_id"]),
            None,
        )
        if dispatch:
            return {
                "delivered": False,
                "dispatched": True,
                "point_id": dispatch.get("point_id"),
                "point_name": dispatch.get("destination"),
                "operator": dispatch.get("actor"),
                "dispatched_at": dispatch.get("time"),
                "sampling_location": bag.get("sampling_location"),
            }
        return None

    def verify(self, *, voucher_no: str | None = None, code: str | None = None) -> dict[str, Any]:
        state = self.store.load()
        receipt: dict[str, Any] | None = None
        if voucher_no:
            key = voucher_no.strip().casefold()
            receipt = next(
                (r for r in state["receipts"]
                 if r["voucher_no"].casefold() == key or r["receipt_id"].casefold() == key),
                None,
            )
        if receipt is None and code:
            resolved = self.resolve(code)
            if resolved is None:
                return {"ok": False, "valid": False, "message": f"未找到编码 {code} 对应的芯样收样凭证或实物"}
            if resolved.get("resolved") == "voucher":
                receipt = resolved["receipt"]
            elif resolved.get("current_receipt"):
                receipt = resolved["current_receipt"]
            elif resolved.get("receipt"):
                receipt = resolved["receipt"]
        if receipt is None:
            return {"ok": True, "valid": False, "message": "该实物尚无当前签收凭证，无法核对收样"}

        bag = next((b for b in state["bags"] if b["bag_id"] == receipt["bag_id"]), None)
        point = self._point_map(state).get(receipt["point_id"], {})
        return {
            "ok": True,
            "valid": receipt.get("status") == "当前签收",
            "verification": {
                "voucher_no": receipt["voucher_no"],
                "receipt_id": receipt["receipt_id"],
                "status": receipt["status"],
                "source_code": receipt["source_code"],
                "bag_id": receipt["bag_id"],
                "bag_label": bag["bag_label"] if bag else None,
                "physical_code": bag["physical_code"] if bag else None,
                "seal_codes": [s["seal_code"] for s in bag.get("seals", [])] if bag else [],
                "sampling_location": bag.get("sampling_location") if bag else None,
                "sampling_point": next(
                    (s.get("sampling_point") for s in state["source_cases"]
                     if s["source_code"] == receipt["source_code"]),
                    None,
                ),
                "handover_person": receipt.get("handover_signer"),
                "receiver_person": receipt.get("receiver_signer"),
                "point_id": receipt["point_id"],
                "point_name": point.get("name"),
                "signatures": receipt.get("signatures", []),
                "issued_at": receipt.get("issued_at"),
                "signed_at": receipt.get("signed_at"),
                "material_no": receipt.get("material_no"),
            },
        }

    # ------------------------------------------------------------------ 写操作
    def register_request(
        self,
        *,
        point_id: str,
        purpose: str = "",
        applicant: str = "",
        contact: str = "",
        code: str | None = None,
        bag_id: str | None = None,
        source_code: str = SOURCE_CODE,
        batch_no: str | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        with self.store.transaction() as state:
            point = self._point_map(state).get(point_id)
            if point is None:
                return None, f"实验点 {point_id} 未登记，不能发起分送请求"
            if not point.get("qualified"):
                return None, f"实验点 {point['name']} 资质不合格，不能参与分送"
            bag = self._find_bag(state, bag_id=bag_id, code=code)
            if bag is None:
                bag = next((b for b in state["bags"] if b["source_code"] == source_code and b["bag_label"] == "乙袋"), None)
            if bag is None:
                return None, "未找到要申请分送的芯样物理袋"
            now = _now()
            seq = state["counters"].get("request", 0) + 1
            state["counters"]["request"] = seq
            request_id = f"REQ-{bag['physical_code']}-{point_id}-{seq:02d}"
            req = {
                "request_id": request_id,
                "batch_no": batch_no or bag.get("batch_no"),
                "source_code": bag["source_code"],
                "bag_id": bag["bag_id"],
                "point_id": point_id,
                "purpose": purpose or point.get("role", ""),
                "applicant": applicant or point.get("contact", ""),
                "contact": contact or point.get("contact", ""),
                "registered_at": now,
                "status": "已登记",
                "initial": False,
                "note": "工作台新增的同批分送请求",
            }
            state["requests"].append(req)
            state["events"].append(
                {
                    "event_id": f"EVT-NEW-{uuid.uuid4().hex[:8]}",
                    "time": now,
                    "kind": "request",
                    "kind_label": "请求登记",
                    "title": f"{point['short_name']}登记 {bag['bag_label']} 分送请求 {request_id}",
                    "source_code": bag["source_code"],
                    "bag_id": bag["bag_id"],
                    "bag_label": bag["bag_label"],
                    "destination": point["name"],
                    "owner": f"申请人 {req['applicant']}",
                    "actor": req["applicant"],
                    "request_id": request_id,
                    "detail": req["purpose"],
                }
            )
        return req, f"分送请求 {request_id} 已登记，{point['short_name']} 生成有效待办"

    def reroute(
        self,
        *,
        new_seal_code: str,
        code: str | None = None,
        bag_id: str | None = None,
        new_code: str | None = None,
        reason: str = "",
        basis_no: str | None = None,
        target_point_id: str | None = None,
        operator: str = "仓库管理员 孙敏",
    ) -> tuple[dict[str, Any] | None, str]:
        """改签 / 补贴封签：只增加别名与转送依据，绝不新建物理袋。"""
        if not new_seal_code.strip():
            return None, "补贴封签号不能为空"
        with self.store.transaction() as state:
            bag = self._find_bag(state, bag_id=bag_id, code=code)
            if bag is None:
                return None, "未找到改签对应的物理袋"
            if any(s["seal_code"].casefold() == new_seal_code.strip().casefold() for s in bag.get("seals", [])):
                return bag, f"封签 {new_seal_code} 已登记在同一物理袋 {bag['physical_code']} 上，未重复建袋"
            point_map = self._point_map(state)
            target = point_map.get(target_point_id or bag.get("planned_point_id") or "")
            now = _now()
            seal = {
                "seal_code": new_seal_code.strip(),
                "label": "补贴封签",
                "kind": "改签新封签",
                "new_code": new_code.strip() if new_code else None,
                "issued_at": now,
                "active": True,
                "note": "改签后补贴封签，新旧编码指向同一物理袋",
            }
            bag.setdefault("seals", []).append(seal)
            aliases = bag.setdefault("code_aliases", [])
            if new_seal_code not in aliases:
                aliases.append(new_seal_code.strip())
            if new_code and new_code.strip() not in aliases:
                aliases.append(new_code.strip())
            if target:
                bag["planned_point_id"] = target["point_id"]
            seq = state["counters"].get("basis", 0) + 1
            state["counters"]["basis"] = seq
            basis_id = basis_no or f"BASIS-{bag['source_code']}-GQ{seq:02d}"
            basis = {
                "basis_id": basis_id,
                "type": "改签转送依据",
                "document": f"改签单 GQ-{bag['source_code']}-{now.replace('-', '').replace(' ', '')[:8]}",
                "source_code": bag["source_code"],
                "bag_id": bag["bag_id"],
                "from_point_id": bag.get("destination_point_id") or "LAB-ORIG",
                "to_point_id": target["point_id"] if target else bag.get("planned_point_id"),
                "reason": reason or "乙袋办理改签并补贴封签，按对照试验安排调整分送去向；原接收点初始申请保留。",
                "operator": operator,
                "created_at": now,
                "visible_to": ["LAB-COMP", "LAB-ORIG", "LAB-JIA"],
            }
            state["basis"].append(basis)
            bag["reroute_basis_id"] = basis_id
            state["events"].append(
                {
                    "event_id": f"EVT-NEW-{uuid.uuid4().hex[:8]}",
                    "time": now,
                    "kind": "reroute",
                    "kind_label": "改签补贴封签",
                    "title": f"{bag['bag_label']} 补贴新封签 {new_seal_code}" + (f"（新号 {new_code}）" if new_code else ""),
                    "source_code": bag["source_code"],
                    "bag_id": bag["bag_id"],
                    "bag_label": bag["bag_label"],
                    "destination": target["name"] if target else "改签待指定接收点",
                    "owner": operator,
                    "actor": operator,
                    "basis_id": basis_id,
                    "detail": "旧编码与新封签/新号均指向同一物理袋，不产生第二个实物；转送依据已留痕。",
                }
            )
            dto = self._bag_dto(state, bag)
        return dto, f"改签完成：{new_seal_code}（{new_code or '无新号'}）已挂到同一物理袋 {bag['physical_code']}，可由原号追到新号"

    def dispatch(
        self,
        *,
        point_id: str,
        code: str | None = None,
        bag_id: str | None = None,
        operator: str = "仓库管理员 孙敏",
        note: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        """仓库办理同一份样品分送：一个物理袋只能安排到一个实验点。"""
        with self.store.transaction() as state:
            point = self._point_map(state).get(point_id)
            if point is None:
                return None, f"实验点 {point_id} 未登记"
            if not point.get("qualified"):
                return None, f"实验点 {point['name']} 资质不合格，不能分送"
            bag = self._find_bag(state, bag_id=bag_id, code=code)
            if bag is None:
                return None, "未找到要分送的物理袋"
            active = self._current_receipt(state, bag)
            if active:
                return None, f"{bag['bag_label']} 已发放当前接收凭证 {active['voucher_no']}，不能再分送"
            existing_dispatch = next(
                (e for e in state["events"] if e.get("kind") == "dispatch" and e.get("bag_id") == bag["bag_id"]),
                None,
            )
            if existing_dispatch and existing_dispatch.get("point_id") and existing_dispatch["point_id"] != point_id:
                return None, (
                    f"{bag['bag_label']} 已安排分送至 {existing_dispatch.get('destination')}，"
                    "同一份样品只能交到一个实验点；如需改送请先走改签/转送依据"
                )
            now = _now()
            seq = state["counters"].get("dispatch", 0) + 1
            state["counters"]["dispatch"] = seq
            bag["status"] = "已分送待领取"
            bag["destination_point_id"] = point_id
            bag["owner"] = f"已分送 {point['short_name']}（仓管 {operator}）"
            state["events"].append(
                {
                    "event_id": f"EVT-NEW-{uuid.uuid4().hex[:8]}",
                    "time": now,
                    "kind": "dispatch",
                    "kind_label": "仓库分送",
                    "title": f"仓库办理 {bag['bag_label']} 分送 → {point['name']}",
                    "source_code": bag["source_code"],
                    "bag_id": bag["bag_id"],
                    "bag_label": bag["bag_label"],
                    "destination": point["name"],
                    "owner": f"仓库管理员 {operator}",
                    "actor": operator,
                    "point_id": point_id,
                    "detail": note or "同一份尚未发车的样品分送在此办理；对应实验点待办可核对。",
                }
            )
            for req in state["requests"]:
                if req["bag_id"] == bag["bag_id"] and req["point_id"] == point_id and req["status"] == "已登记":
                    req["status"] = "已分送待领取"
            dto = self._bag_dto(state, bag)
        return dto, f"{bag['bag_label']} 已分送至 {point['name']}（仅一个接收点），等待领取签收"

    def claim(
        self,
        *,
        code: str | None = None,
        bag_id: str | None = None,
        point_id: str | None = None,
        receiver_signer: str | None = None,
        handover_signer: str | None = None,
        remark: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        """领取签收并发放唯一接收凭证；并发安全的核心入口。"""
        with self.store.transaction() as state:
            bag = self._find_bag(state, bag_id=bag_id, code=code)
            if bag is None:
                return None, "未找到领取的芯样物理袋，请核对原号/封签编码"
            existing = self._current_receipt(state, bag)
            if existing is not None:
                return None, (
                    f"物理袋 {bag['bag_label']}（{bag['physical_code']}）已发放当前接收凭证 "
                    f"{existing['voucher_no']}（接收人 {existing['receiver_signer']}）；"
                    "同一实物重复接收不能出现两个当前签收，并发领取只准发一份接收凭证，本次领取不予发凭证"
                )
            point = self._point_map(state).get(point_id or "") if point_id else None
            receiver = (receiver_signer or (point.get("contact") if point else "") or "收件人").strip()
            handover = (handover_signer or "林浩").strip()
            now = _now()
            voucher_no = (
                f"XSPZ-{bag['physical_code']}-"
                f"{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"
            )
            receipt_id = f"RCPT-{uuid.uuid4().hex[:10].upper()}"
            receipt = {
                "receipt_id": receipt_id,
                "voucher_no": voucher_no,
                "source_code": bag["source_code"],
                "bag_id": bag["bag_id"],
                "point_id": point_id or bag.get("planned_point_id") or bag.get("destination_point_id"),
                "receiver_signer": receiver,
                "receiver_role": point["name"] if point else "实验点接收人",
                "handover_signer": handover,
                "handover_role": "采样移交人",
                "issued_at": now,
                "signed_at": now,
                "status": "当前签收",
                "signatures": [
                    {"role": "移交人", "name": handover, "signed_at": now},
                    {"role": "接收人", "name": receiver, "signed_at": now},
                ],
                "remark": remark,
                "material_synced": False,
                "material_no": None,
            }
            state["receipts"].append(receipt)
            bag["status"] = "已签收"
            bag["current_receipt_id"] = receipt_id
            if receipt["point_id"]:
                bag["destination_point_id"] = receipt["point_id"]
            bag["owner"] = f"{receiver}（{point['short_name'] if point else '接收点'}）"
            state["events"].append(
                {
                    "event_id": f"EVT-NEW-{uuid.uuid4().hex[:8]}",
                    "time": now,
                    "kind": "claim",
                    "kind_label": "领取签收",
                    "title": f"{bag['bag_label']} 领取签收，发放接收凭证 {voucher_no}",
                    "source_code": bag["source_code"],
                    "bag_id": bag["bag_id"],
                    "bag_label": bag["bag_label"],
                    "destination": point["name"] if point else (bag.get("destination_point_id") or "指定接收点"),
                    "owner": f"接收人 {receiver}",
                    "actor": f"{receiver}（接收）／{handover}（移交）",
                    "voucher_no": voucher_no,
                    "detail": (
                        f"凭芯样收样凭证定位实际接收袋 {bag['physical_code']}（封签 "
                        f"{'、'.join(s['seal_code'] for s in bag.get('seals', []))}），"
                        f"核对采样位置「{bag.get('sampling_location')}」、移交人 {handover} 与双方签收。"
                    ),
                }
            )
            for req in state["requests"]:
                if req["bag_id"] == bag["bag_id"] and req["status"] == "已登记":
                    if receipt["point_id"] and req["point_id"] == receipt["point_id"]:
                        req["status"] = "已交付签收"
                        req["receipt_id"] = receipt_id
                        req["delivered_at"] = now
                    # 未中选点的初始申请保持「已登记」，作为其初始申请留痕
            if receipt["point_id"]:
                for req in state["requests"]:
                    if (
                        req["bag_id"] == bag["bag_id"]
                        and req["point_id"] == receipt["point_id"]
                        and req["status"] == "已分送待领取"
                    ):
                        req["status"] = "已交付签收"
                        req["receipt_id"] = receipt_id
                        req["delivered_at"] = now
            receipt_dto = dict(receipt)

        # 事务提交后回写材料取样清单（独立事务，避免长事务持锁）
        material_no: str | None = None
        if self.sync_material_enabled:
            try:
                material_no = self.sync_material_receipt(receipt_dto)
            except Exception as exc:  # 回写失败不吞掉凭证事实，留待重试/人工核对
                receipt_dto["material_sync_error"] = str(exc)
            if material_no:
                with self.store.transaction() as state:
                    for r in state["receipts"]:
                        if r["receipt_id"] == receipt_dto["receipt_id"]:
                            r["material_synced"] = True
                            r["material_no"] = material_no
                receipt_dto["material_synced"] = True
                receipt_dto["material_no"] = material_no
        message = (
            f"已发放接收凭证 {voucher_no}：{bag['bag_label']}（{bag['physical_code']}）由 {receiver} 签收；"
            + (f"签收结果已回写材料取样清单（{material_no}）" if material_no else "凭证已生成，材料清单回写待处理")
        )
        return receipt_dto, message

    def reset(self) -> dict[str, Any]:
        self.store.replace(build_canonical_state())
        if self.sync_material_enabled:
            self.sync_seed_receipts()
        return {"ok": True, "message": "C902 交接场景已重置为初始状态"}

    # ------------------------------------------------------------- 材料清单回写
    def _material_no(self, receipt: dict[str, Any], bag: dict[str, Any] | None) -> str:
        tail = (bag or {}).get("physical_code", "").replace(f"{receipt['source_code']}-", "") or "B"
        return f"QY-{receipt['source_code']}-{tail}"

    def sync_material_receipt(self, receipt: dict[str, Any]) -> str:
        """把签收结果 upsert 到材料取样清单（material 模块），返回取样编号。"""
        state = self.store.load()
        bag = next((b for b in state["bags"] if b["bag_id"] == receipt["bag_id"]), None)
        point = self._point_map(state).get(receipt.get("point_id") or "", {})
        material_no = self._material_no(receipt, bag)
        location = (bag or {}).get("sampling_location", "")
        # Store.edit 不 yield 记录列表，事务内的记录通过 store.rows(module) 取到
        # （ContextVar 指向本次写事务的同一份 list，退出时统一写回 JSON）。
        with workbench_store.edit("material"):
            rows = workbench_store.rows("material")
            row = next(
                (
                    r for r in rows
                    if r.get("接收凭证") == receipt["voucher_no"]
                    or r.get("关联芯样") == receipt["bag_id"]
                    or r.get("取样编号") == material_no
                ),
                None,
            )
            if row is None:
                row = {"id": max((int(r.get("id", 0)) for r in rows), default=0) + 1}
                rows.append(row)
            row.update(
                {
                    "取样编号": material_no,
                    "材料类型": f"路面芯样（{receipt['source_code']} {(bag or {}).get('bag_label', '')}）",
                    "取样日期": ((bag or {}).get("review", {}) or {}).get("reviewed_at", "2026-12-01")[:10],
                    "试验室编号": receipt.get("point_id") or point.get("point_id") or "",
                    "负责人": receipt.get("receiver_signer", ""),
                    "附注": (
                        f"芯样签收回写：接收凭证 {receipt['voucher_no']}；"
                        f"物理子样 {(bag or {}).get('physical_code', '')}"
                        f"（封签 {'、'.join(s['seal_code'] for s in (bag or {}).get('seals', []))}）；"
                        f"采样位置 {location}；移交人 {receipt.get('handover_signer', '')}、"
                        f"接收人 {receipt.get('receiver_signer', '')} 双方签收于 {receipt.get('signed_at', '')}。"
                    ),
                    "签收结果": f"已签收（{point.get('short_name') or point.get('name') or receipt.get('receiver_role', '')} · {receipt.get('receiver_signer', '')}）",
                    "接收凭证": receipt["voucher_no"],
                    "关联芯样": receipt["bag_id"],
                    "status": "已确认",
                    "pending": False,
                    "abnormal": False,
                }
            )
        return material_no

    def sync_seed_receipts(self) -> None:
        """启动/重置时把种子中已存在的甲袋签收同步到材料取样清单。"""
        state = self.store.load()
        for receipt in state["receipts"]:
            if receipt.get("status") == "当前签收" and not receipt.get("material_synced"):
                try:
                    material_no = self.sync_material_receipt(receipt)
                except Exception:
                    continue
                with self.store.transaction() as current:
                    for r in current["receipts"]:
                        if r["receipt_id"] == receipt["receipt_id"]:
                            r["material_synced"] = True
                            r["material_no"] = material_no


# 进程内单例：路由与前端 API 共用同一仓库。
handover_service = CoreHandoverService()

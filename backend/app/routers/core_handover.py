"""芯样交接视图路由：时间线、并排看板、编码追查、请求登记、改签、分送、领取凭证与核验。

业务判断全部在 ``app.services.core_handover``，路由层只做参数收发与契约封装。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.core_handover import handover_service

router = APIRouter(prefix="/api/core/handover", tags=["芯样交接"])


class RequestPayload(BaseModel):
    point_id: str
    purpose: str = ""
    applicant: str = ""
    contact: str = ""
    code: str | None = None
    bag_id: str | None = None
    source_code: str = "C902"
    batch_no: str | None = None


class ReroutePayload(BaseModel):
    new_seal_code: str
    code: str | None = None
    bag_id: str | None = None
    new_code: str | None = None
    reason: str = ""
    basis_no: str | None = None
    target_point_id: str | None = None
    operator: str = "仓库管理员 孙敏"


class DispatchPayload(BaseModel):
    point_id: str
    code: str | None = None
    bag_id: str | None = None
    operator: str = "仓库管理员 孙敏"
    note: str = ""


class ClaimPayload(BaseModel):
    code: str | None = None
    bag_id: str | None = None
    point_id: str | None = None
    receiver_signer: str | None = None
    handover_signer: str | None = None
    remark: str = ""


class VerifyPayload(BaseModel):
    voucher_no: str | None = None
    code: str | None = None


class ActionPayload(BaseModel):
    action: str
    values: dict[str, Any] = Field(default_factory=dict)


def _ok(message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": True, "message": message, **extra}


def _fail(message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": False, "message": message, **extra}


@router.get("/overview")
def overview() -> dict[str, Any]:
    """交接视图全量状态（袋、事件、请求、转送依据、凭证）。"""
    return handover_service.overview()


@router.get("/timeline")
def timeline(source: str | None = None, code: str | None = None) -> dict[str, Any]:
    return handover_service.timeline(source=source, code=code)


@router.get("/board")
def board(source: str = "C902") -> dict[str, Any]:
    return handover_service.board(source=source)


@router.get("/resolve")
def resolve(code: str) -> dict[str, Any]:
    """旧号/新旧封签/新号/凭证号统一解析到实际物理袋与交付记录。"""
    result = handover_service.resolve(code)
    if result is None:
        raise HTTPException(status_code=404, detail=f"未找到编码 {code} 对应的芯样实物")
    return result


@router.get("/verify")
def verify_get(voucher_no: str | None = None, code: str | None = None) -> dict[str, Any]:
    return handover_service.verify(voucher_no=voucher_no, code=code)


@router.post("/verify")
def verify_post(payload: VerifyPayload) -> dict[str, Any]:
    return handover_service.verify(voucher_no=payload.voucher_no, code=payload.code)


@router.post("/requests")
def register_request(payload: RequestPayload) -> dict[str, Any]:
    req, message = handover_service.register_request(
        point_id=payload.point_id,
        purpose=payload.purpose,
        applicant=payload.applicant,
        contact=payload.contact,
        code=payload.code,
        bag_id=payload.bag_id,
        source_code=payload.source_code,
        batch_no=payload.batch_no,
    )
    if req is None:
        return _fail(message)
    return _ok(message, request=req)


@router.post("/reroute")
def reroute(payload: ReroutePayload) -> dict[str, Any]:
    bag, message = handover_service.reroute(
        new_seal_code=payload.new_seal_code,
        code=payload.code,
        bag_id=payload.bag_id,
        new_code=payload.new_code,
        reason=payload.reason,
        basis_no=payload.basis_no,
        target_point_id=payload.target_point_id,
        operator=payload.operator,
    )
    if bag is None:
        return _fail(message)
    return _ok(message, bag=bag)


@router.post("/dispatch")
def dispatch(payload: DispatchPayload) -> dict[str, Any]:
    bag, message = handover_service.dispatch(
        point_id=payload.point_id,
        code=payload.code,
        bag_id=payload.bag_id,
        operator=payload.operator,
        note=payload.note,
    )
    if bag is None:
        return _fail(message)
    return _ok(message, bag=bag)


@router.post("/claim")
def claim(payload: ClaimPayload) -> dict[str, Any]:
    """领取签收：同一物理袋并发领取时只有一次成功，只发一份接收凭证。"""
    receipt, message = handover_service.claim(
        code=payload.code,
        bag_id=payload.bag_id,
        point_id=payload.point_id,
        receiver_signer=payload.receiver_signer,
        handover_signer=payload.handover_signer,
        remark=payload.remark,
    )
    if receipt is None:
        # 业务冲突沿用全站契约：HTTP 200 + ok=false，便于前端直接展示冲突说明。
        return _fail(message)
    return _ok(message, receipt=receipt, voucher=receipt)


@router.post("/reset")
def reset() -> dict[str, Any]:
    return handover_service.reset()


# 中文动作名的统一分派通道，便于按业务动作名调用（与通用资源动作风格一致）。
_ACTION_MAP = {
    "交接时间线": "timeline",
    "并排看板": "board",
    "编码追查": "resolve",
    "凭证核验": "verify",
    "登记分送请求": "requests",
    "改签": "reroute",
    "改签补贴封签": "reroute",
    "补贴封签": "reroute",
    "仓库分送": "dispatch",
    "分送": "dispatch",
    "领取签收": "claim",
    "发放接收凭证": "claim",
    "领取": "claim",
    "重置场景": "reset",
}


@router.post("/action")
def action_dispatch(payload: ActionPayload) -> dict[str, Any]:
    """按中文动作名分派到上述用例；读取类动作把 values 作为查询参数。"""
    name = _ACTION_MAP.get(payload.action.strip())
    if name is None:
        return _fail(f"动作「{payload.action}」不属于芯样交接可执行范围")
    values = payload.values
    if name == "timeline":
        return handover_service.timeline(source=values.get("source"), code=values.get("code"))
    if name == "board":
        return handover_service.board(source=values.get("source", "C902"))
    if name == "resolve":
        result = handover_service.resolve(str(values.get("code", "")))
        return result if result is not None else _fail(f"未找到编码 {values.get('code')} 对应的芯样实物")
    if name == "verify":
        return handover_service.verify(
            voucher_no=values.get("voucher_no"), code=values.get("code")
        )
    if name == "requests":
        req, message = handover_service.register_request(**values)
        return _ok(message, request=req) if req is not None else _fail(message)
    if name == "reroute":
        bag, message = handover_service.reroute(**values)
        return _ok(message, bag=bag) if bag is not None else _fail(message)
    if name == "dispatch":
        bag, message = handover_service.dispatch(**values)
        return _ok(message, bag=bag) if bag is not None else _fail(message)
    if name == "claim":
        receipt, message = handover_service.claim(**values)
        return _ok(message, receipt=receipt) if receipt is not None else _fail(message)
    if name == "reset":
        return handover_service.reset()
    return _fail(f"动作「{payload.action}」尚未实现")

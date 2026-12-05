"""业务路由汇总：通用资源路由 + 芯样交接专用路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import core_handover, resource

# 芯样交接路由前缀更具体，先注册以避免 /api/core/handover 被通用动态路由按整数 id 拦截。
ROUTERS = [core_handover, resource]

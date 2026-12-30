"""capabilities 域只读路由：终端能力对比数据（唯一真相源 core/capabilities.py）。

只读、无浏览器申请、无 SQLite 写入；供 Web「能力对比」页直接渲染。
"""
from fastapi import APIRouter

from core.capabilities import generate_capability_contract

router = APIRouter(tags=["capabilities"])


@router.get("/api/capabilities")
def get_capabilities():
    """返回能力 × 终端对比所需的全部只读元数据。"""
    return generate_capability_contract()

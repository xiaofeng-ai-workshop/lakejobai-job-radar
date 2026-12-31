"""settings 域路由：设置读写（PUT 全量更新）（架构重组 §4.5 P5）。

全部端点：2 条。
"""

from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel

from boss_state import get_all_settings, set_setting
from web.deps import (
    broadcast_ws,
)

router = APIRouter(tags=["settings"])


class SettingsUpdate(BaseModel):
    greeting_template: Optional[str] = None
    greeting_mode: Optional[str] = None
    smart_greeting_prompt: Optional[str] = None
    title_filter_keywords: Optional[str] = None
    greeting_enabled: Optional[str] = None
    ai_reply_style: Optional[str] = None
    daily_apply_limit: Optional[str] = None
    auto_reply_enabled: Optional[str] = None
    min_reply_delay_sec: Optional[str] = None
    max_reply_delay_sec: Optional[str] = None
    batch_delay_min_sec: Optional[str] = None
    batch_delay_max_sec: Optional[str] = None
    resume_summary: Optional[str] = None
    wechat_id: Optional[str] = None
    search_keywords: Optional[str] = None  # 逗号分隔的搜索关键词
    default_city: Optional[str] = None  # 默认搜索城市
    selector_overrides: Optional[str] = None  # JSON 格式的选择器覆盖
    ai_api_key: Optional[str] = None  # AI API Key
    ai_base_url: Optional[str] = None  # AI Base URL
    ai_model: Optional[str] = None  # AI 模型名称
    ai_platform: Optional[str] = None  # AI 平台选择
    user_location: Optional[str] = None  # 所在城市
    conversation_cooldown_sec: Optional[str] = None  # 会话冷却
    reply_rules_system_prompt: Optional[str] = None  # AI 回复提示词
    filter_inactive_hr: Optional[str] = None  # 跳过不活跃HR开关
    dedup_company_by_default: Optional[str] = None  # 公司去重开关
    max_hr_inactive_days: Optional[str] = None  # HR不活跃天数阈值
    # V2 匹配闸门与周期评估默认口径
    apply_threshold: Optional[str] = None  # 全局投递门槛（默认 80）
    eval_cycle_default: Optional[str] = None  # 默认评估周期（weekly/biweekly/monthly/quarterly/yearly）
    collect_frequency_default: Optional[str] = None  # 默认采集频率（daily/weekly/biweekly/monthly）
    collect_time_default: Optional[str] = None  # 默认采集时刻 HH:MM
    force_apply_enabled: Optional[str] = None  # 强制投递开关（true/false）



@router.get("/api/settings")
def read_settings():
    settings = get_all_settings()
    # 检查AI Key是否已配置
    ai_key = settings.get("ai_api_key", "")
    settings["ai_key_configured"] = "true" if ai_key and len(ai_key) > 10 else "false"
    # 不回显明文 Key，前端仅依赖 ai_key_configured 标志
    settings["ai_api_key"] = ""
    return {"settings": settings}





@router.put("/api/settings")
async def update_settings(req: SettingsUpdate):
    updates = {}
    for k, v in req.model_dump().items():
        if k == "ai_api_key" and v:
            set_setting("ai_api_key", str(v))
            updates["ai_key_configured"] = "true"
            continue
        if v is not None:
            # 允许保存空字符串（用于清空过滤关键词等场景）
            set_setting(k, str(v))
            updates[k] = str(v)
    await broadcast_ws({"type": "settings_updated", "updates": updates})
    return {"status": "ok", "updated": updates}


# ══════════════════════════════════════
#  公司信息 (CHANGES §3 / BUG-006 修复)
# ══════════════════════════════════════

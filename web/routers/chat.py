"""chat 域路由：会话/消息/同步/手动发送/自动回复暂停/会话清空（架构重组 §4.5 P5）。

全部端点：9 条。
"""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from typing import Optional, List
from web import deps
from boss_state import (list_active_conversations, get_conversation, get_messages,
    replace_conversation_messages, add_message, get_or_create_conversation,
    update_conversation_status, set_auto_reply, get_setting)
from boss_replier import generate_greeting
from core.scrape import browser_session, BrowserBusy, BrowserDailyLimit


from web.deps import (
    automation, monitor_task, ws_clients, monitor_paused,
    _run_pw, broadcast_ws, _playwright_executor,
    CITY_MAP, DISTRICTS,
    get_automation, set_automation,
    is_monitor_paused, set_monitor_paused,
    set_monitor_task, get_ws_clients,
)


router = APIRouter(tags=["chat"])


class SendMessageRequest(BaseModel):
    content: str



def _clean_messages_for_web(messages: List[dict]) -> List[dict]:
    """清理 BOSS DOM 里混入的已读/送达状态，保持 Web 端只展示聊天正文。"""
    cleaned = []
    status_words = ("已读", "未读", "送达", "发送失败", "已发送")
    for msg in messages:
        item = dict(msg)
        content = (item.get("content") or "").strip()
        for word in status_words:
            if content.startswith(word):
                content = content[len(word) :].strip()
            if content.endswith(word):
                content = content[: -len(word)].strip()
        item["content"] = content
        if content:
            cleaned.append(item)
    return cleaned


# ══════════════════════════════════════
#  入库前过滤 (BUG-028 修复: 标题黑名单 + 乱码兜底)
# ══════════════════════════════════════

# 默认标题黑名单: 即使 BOSS 模糊匹配, 这些岗位 Jeff 也不投
# 来源: 截图里'宣传员/视频剪辑/PPT'这种 + 历史经验
# 默认黑名单留空 — 过滤完全由用户通过前端「岗位关键词过滤」输入框控制
# 用户输入的关键词保存在 settings.title_filter_keywords, 投递时自动追加
_DEFAULT_TITLE_BLACKLIST = ()

# 名称乱码模式: BOSS 详情页偶尔有 ? 占位符 / 全角字符 / 不可识别字符
# BOSS 自定义数字编码: 0xE030-0xE039 映射 0-9, 混入标题时显示为不可见字符
_GARBLE_RE = __import__("re").compile(r"\?{3,}|[\uFFFD]{2,}|[\uE030-\uE039]{2,}")





def _is_garbled_text(text: str) -> bool:
    """检查文本是否含乱码/占位符.

    Examples:
        >>> _is_garbled_text("垃圾分类宣传回收专员")
        False
        >>> _is_garbled_text("??")
        False
        >>> _is_garbled_text("???垃圾")
        True
        >>> _is_garbled_text("AI ??? 工程师")
        True
    """
    if not text:
        return False
    # 多个连续 '?' 或 '?' 出现在中文中
    return bool(_GARBLE_RE.search(text))





@router.get("/api/conversations")
def list_conversations():
    convs = list_active_conversations()
    return {"conversations": convs}





@router.get("/api/conversations/{conv_id}")
def get_conversation_detail(conv_id: int):
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="会话不存在")
    messages = _clean_messages_for_web(get_messages(conv_id, 100))
    return {"conversation": conv, "messages": messages}





@router.get("/api/conversations/{conv_id}/messages")
def get_conversation_messages(conv_id: int, limit: int = 50):
    # 这个接口被前端频繁轮询，必须只读本地缓存，不能每次都控制浏览器。
    return {"messages": _clean_messages_for_web(get_messages(conv_id, limit))}





@router.post("/api/conversations/{conv_id}/sync")
async def sync_conversation_messages(conv_id: int):
    """按需从当前 BOSS 浏览器会话同步一次消息。"""
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="会话不存在")
    if not automation or automation.page is None:
        return {
            "success": False,
            "message": "浏览器未启动",
            "messages": _clean_messages_for_web(get_messages(conv_id, 100)),
        }

    hr_name = conv.get("hr_name", "")
    if not hr_name:
        raise HTTPException(status_code=400, detail="会话缺少HR姓名")

    try:
        async with browser_session("sync"):
            opened = await asyncio.wait_for(_run_pw(automation.open_conversation_by_name, hr_name), timeout=8)
            if not opened:
                return {
                    "success": False,
                    "message": f"无法打开 {hr_name} 的会话",
                    "messages": _clean_messages_for_web(get_messages(conv_id, 100)),
                }

            live_messages = await asyncio.wait_for(_run_pw(automation.read_visible_messages), timeout=5)
            online_status = await asyncio.wait_for(_run_pw(automation.read_chat_online_status), timeout=3)
            header_info = await asyncio.wait_for(_run_pw(automation.read_chat_header_info), timeout=3)
            _jt = (header_info.get('jobTitle') or '').strip()
            _sal = (header_info.get('salary') or '').strip()
            _city = (header_info.get('city') or '').strip()
            _parts = [p for p in [_jt, _sal, _city] if p]
            _job_str = ' · '.join(_parts) if _parts else '-'
            print(f"  [同步] {hr_name}: {len(live_messages or [])}条消息, 在线={online_status}, 岗位={_job_str}")
            if live_messages:
                replace_conversation_messages(conv_id, live_messages)
                # 更新在线状态和公司信息
                try:
                    from boss_state import get_db
                    db = get_db()
                    updates = []
                    params = []
                    if online_status:
                        updates.append("online_status=?")
                        params.append(online_status)
                    else:
                        # 对方离线时清空在线状态
                        updates.append("online_status=?")
                        params.append("")
                    if _jt:
                        updates.append("job_title=?")
                        params.append(_jt)
                    if _sal:
                        updates.append("salary=?")
                        params.append(_sal)
                    if _city:
                        updates.append("city=?")
                        params.append(_city)
                    if updates:
                        params.append(conv_id)
                        db.execute(f"UPDATE conversations SET {', '.join(updates)} WHERE id=?", params)
                        db.commit()
                        print(f"  [同步] 已更新: {updates}")
                except Exception:
                    pass
                last = live_messages[-1]
                # 过滤BOSS系统通知，不算真正的HR回复
                _sys_prefixes = ("你与该职位竞争者PK情况","竞争力分析","BOSS安全提示","系统消息","沟通分析","今日推荐","该Boss已查看了你的简历")
                last_content = (last.get("content") or "").strip()
                is_system = last.get("sender") == "hr" and len(last_content) <= 80 and any(last_content.startswith(p) for p in _sys_prefixes)
                if not is_system:
                    update_conversation_last_message(conv_id, last.get("content", ""), last.get("sender", "hr"))
    except BrowserBusy:
        return {
            "success": False,
            "message": "浏览器正忙，先显示缓存",
            "messages": _clean_messages_for_web(get_messages(conv_id, 100)),
        }
    except BrowserDailyLimit:
        return {
            "success": False,
            "message": "今日浏览器操作已达上限",
            "messages": _clean_messages_for_web(get_messages(conv_id, 100)),
        }
    except asyncio.TimeoutError:
        return {
            "success": False,
            "message": "同步超时，先显示缓存",
            "messages": _clean_messages_for_web(get_messages(conv_id, 100)),
        }

    return {
        "success": True,
        "messages": _clean_messages_for_web(get_messages(conv_id, 100)),
    }





@router.post("/api/conversations/{conv_id}/send")
async def send_manual_message(conv_id: int, req: SendMessageRequest):
    if not automation:
        raise HTTPException(status_code=503, detail="浏览器未启动")
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="会话不存在")
    hr_name = conv.get("hr_name", "")
    if not hr_name:
        raise HTTPException(status_code=400, detail="会话缺少HR姓名")

    try:
        async with browser_session("send"):
            # 先打开对应会话
            opened = await _run_pw(automation.open_conversation_by_name, hr_name)
            if not opened:
                raise HTTPException(status_code=500, detail=f"无法在浏览器中打开 {hr_name} 的会话")
            browser_ok = await _run_pw(automation.send_message, req.content, False)
    except BrowserBusy:
        raise HTTPException(status_code=409, detail="浏览器正忙，请稍后重试")
    except BrowserDailyLimit:
        raise HTTPException(status_code=429, detail="今日浏览器操作已达上限")
    if not browser_ok:
        raise HTTPException(status_code=500, detail="浏览器发送失败，本地不会写入这条消息")

    add_message(conv_id, "me", req.content, ai_generated=False)
    # 手动发送后清零未读计数
    update_conversation_last_message(conv_id, req.content, "me", -999)
    await broadcast_ws(
        {
            "type": "manual_message_sent",
            "conversation_id": conv_id,
        }
    )
    return {"success": True, "browser_sent": browser_ok}





@router.post("/api/conversations/{conv_id}/open")
async def open_conversation_in_browser(conv_id: int):
    """在浏览器中打开对应会话。"""
    if not automation:
        raise HTTPException(status_code=503, detail="浏览器未启动")
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="会话不存在")
    hr_name = conv.get("hr_name", "")
    if not hr_name:
        raise HTTPException(status_code=400, detail="会话缺少HR姓名")
    try:
        async with browser_session("open-conversation"):
            success = await _run_pw(automation.open_conversation_by_name, hr_name)
    except BrowserBusy:
        raise HTTPException(status_code=409, detail="浏览器正忙，请稍后重试")
    except BrowserDailyLimit:
        raise HTTPException(status_code=429, detail="今日浏览器操作已达上限")
    return {
        "success": success,
        "message": f"已在浏览器中打开 {hr_name} 的会话" if success else "打开失败",
    }





@router.post("/api/conversations/{conv_id}/pause")
async def pause_auto_reply(conv_id: int):
    set_auto_reply(conv_id, False)
    await broadcast_ws(
        {
            "type": "auto_reply_toggled",
            "conversation_id": conv_id,
            "enabled": False,
        }
    )
    return {"status": "ok"}





@router.post("/api/conversations/{conv_id}/resume")
async def resume_auto_reply(conv_id: int):
    set_auto_reply(conv_id, True)
    update_conversation_status(conv_id, "active")
    await broadcast_ws(
        {
            "type": "auto_reply_toggled",
            "conversation_id": conv_id,
            "enabled": True,
        }
    )
    return {"status": "ok"}





@router.post("/api/conversations/clear")
async def api_clear_conversations():
    """一键清空所有聊天数据。"""
    deleted = clear_all_conversations()
    await broadcast_ws({"type": "conversations_cleared"})
    return {"success": True, "deleted": deleted}


# ══════════════════════════════════════
#  设置
# ══════════════════════════════════════

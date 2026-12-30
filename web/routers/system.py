"""system 域路由：状态/诊断/浏览器控制/监控/WebSocket/调试/公司信息（架构重组 §4.5 P5）。

全部端点：19 条。
"""

import asyncio
import json
import re
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from boss_automation import BossAutomation
from boss_firefox import pause
from boss_state import (
    count_applied_applications,
    count_filtered_applications,
    count_hours_replied_in_range,
    count_interest_level,
    get_daily_limit,
    get_daily_stats,
    get_setting,
    get_today_application_count,
    get_today_pending_count,
    get_total_application_count,
    list_active_conversations,
    list_applications,
)
from core.scrape import BrowserBusy, BrowserDailyLimit, browser_session
from web import deps
from web.deps import (
    DISTRICTS,
    _run_pw,
    broadcast_ws,
    chat_monitor_loop,
)

router = APIRouter(tags=["system"])


class SelectorTest(BaseModel):
    selector: str



class CompanyInfoRequest(BaseModel):
    company: str
    company_id: Optional[str] = None
    use_cache: bool = True
    max_age_hours: int = 24
    no_cache: bool = False  # 强制刷新



class CompanyCheckRequest(BaseModel):
    company: str
    company_id: Optional[str] = None



async def _scrape_company_page(company: str, company_id: str = ""):
    """BOSS 公司详情页抓取, 简化版, 单页能拿的字段都拿."""
    if not deps.automation or deps.automation.page is None:
        return None
    from boss_firefox import BossScraper  # noqa: F401  (保留导入，供后续扩展兜底解析)

    if not company_id:
        # 简化: 没 company_id 就走 BOSS 搜索, 拿第一条匹配公司的链接
        try:
            kw = company
            url = f"https://www.zhipin.com/web/geek/job?query={quote_plus(kw)}"
            deps.automation.page.goto(url, wait_until="domcontentloaded", timeout=20000)
            pause(2, 3)
            company_link = deps.automation.page.locator('a[href*="/gongsi/"]').first
            if company_link:
                href = company_link.get_attribute("href") or ""
                m = re.search(r"/gongsi/([a-zA-Z0-9_\-]+)\.html", href)
                if m:
                    company_id = m[1]
                    # 进入公司详情页
                    deps.automation.page.goto(f"https://www.zhipin.com{href}", wait_until="domcontentloaded", timeout=20000)
                    pause(2, 3)
        except Exception as e:
            print(f"  ⚠️ 找 company_id 失败: {e}")
            return None
    else:
        try:
            deps.automation.page.goto(f"https://www.zhipin.com/gongsi/{company_id}.html", wait_until="domcontentloaded", timeout=20000)
            pause(2, 3)
        except Exception as e:
            print(f"  ⚠️ 打开公司页失败: {e}")
            return None

    # 从 DOM 抓取
    try:
        info = deps.automation.page.evaluate("""() => {
            const body = document.body.innerText || '';
            const lines = body.split('\\n').map(s => s.trim()).filter(Boolean);
            const result = { industry: '', scale: '', stage: '', founded: '', employee_count: '', open_positions: [] };
            // BOSS 公司详情页常见结构: "行业: 互联网" / "规模: 100-499人" / "融资: A轮"
            for (const l of lines) {
                if (/^行业[::]/.test(l) && !result.industry) result.industry = l.replace(/^行业[::]\\s*/, '');
                if (/^(公司规模|规模)[::]/.test(l) && !result.scale) result.scale = l.replace(/^(公司规模|规模)[::]\\s*/, '');
                if (/^融资[::]/.test(l) && !result.stage) result.stage = l.replace(/^融资[::]\\s*/, '');
                if (/^成立[日期]*[::]/.test(l) && !result.founded) result.founded = l.replace(/^成立[日期]*[::]\\s*/, '');
            }
            // 在招岗位: li 里的岗位名
            document.querySelectorAll('a[href*="/job_detail/"]').forEach(a => {
                const t = (a.innerText || '').trim().split('\\n')[0];
                if (t && t.length < 40 && !result.open_positions.includes(t)) {
                    result.open_positions.push(t);
                }
            });
            result.description = body.slice(0, 1000);
            return result;
        }""")
        if not info:
            return None
        info["name"] = company
        info["company_id"] = company_id
        info["source_url"] = f"https://www.zhipin.com/gongsi/{company_id}.html" if company_id else ""
        return info
    except Exception as e:
        print(f"  ⚠️ 抓取公司页 DOM 失败: {e}")
        return None





@router.get("/api/status")
def get_status():
    browser_ok = deps.automation is not None and deps.automation.page is not None
    return {
        "browser_running": browser_ok,
        "auto_reply_enabled": get_setting("auto_reply_enabled", "false") == "true",
        "monitor_running": deps.monitor_task is not None and not deps.monitor_task.done(),
        "monitor_paused": deps.monitor_paused,
        "today_applications": get_today_application_count(),
        "active_conversations": len(list_active_conversations()),
        "daily_stats": get_daily_stats(),
    }





@router.get("/api/stats")
def get_stats():
    """投递转化漏斗统计。"""
    today = get_daily_stats()
    return {
        "today_applications": get_today_application_count(),
        # 待投递：用 list_applications 同步统计，保持和 /api/jobs?status=pending 一致
        "pending": len(list_applications(status="pending", limit=10000)),
        # 搜索页 funnel + 聊天页「收到回复」卡片：最近24小时 HR 回复数
        "replied": count_hours_replied_in_range(24),
        # 聊天页「面试/微信」卡片 + 搜索页 funnel：interest_level='high' 的会话数
        "interview": count_interest_level("high"),
        "active_conversations": len(list_active_conversations()),
        # 每日上限：读 settings.daily_apply_limit，而不是 daily_stats 表
        "daily_limit": get_daily_limit(),
        # 已过滤：全量 status='filtered' 计数
        "filtered": count_filtered_applications(),
        # 岗位列表总数：投递记录页「岗位列表」卡片
        "total_jobs": get_total_application_count(),
        # 列表内投递：全量 status='applied' 计数，投递记录页「列表内投递」卡片
        "applied": count_applied_applications(),
        "daily_stats": today,
    }





@router.get("/api/doctor")
async def doctor():
    """诊断环境：解释器、浏览器二进制、运行状态、登录态、AI配置等。"""
    import sys as _sys

    try:
        _sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "interview"))
        from llm_client import _load_ai_config

        cfg = _load_ai_config()
        ai_key_ok = bool(cfg.get("api_key") and len(cfg["api_key"]) > 10)
    except Exception:
        ai_key_ok = False

    from core.browser_check import check_firefox_binary

    binary = check_firefox_binary()
    browser_ok = deps.automation is not None and deps.automation.page is not None
    if browser_ok:
        # 只读当前页 URL 与登录提示，不导航、不触发采集；须在 Playwright 专属线程执行
        try:
            login_ok = bool(await _run_pw(deps.automation.check_logged_in))
            login_detail = "已登录" if login_ok else "登录已过期，请重新扫码"
        except Exception as exc:
            login_ok, login_detail = False, f"校验失败: {exc}"
    else:
        login_ok, login_detail = False, "浏览器未启动，无法校验登录态"

    profile_dir = Path(__file__).resolve().parents[2] / ".boss_profile"
    profile_ok = (profile_dir / "firefox_user_data").is_dir()
    profile_detail = "已存在" if profile_ok else "未初始化（首次启动浏览器时创建）"

    in_venv = _sys.prefix != _sys.base_prefix
    checks = {
        "python": {
            "ok": True,
            "detail": f"{_sys.version.split()[0]} ({'venv' if in_venv else '系统解释器'}: {Path(_sys.executable).name})",
        },
        "browser_binary": binary,
        "browser": {"ok": browser_ok, "detail": "运行中" if browser_ok else "未启动"},
        "boss_login": {"ok": login_ok, "detail": login_detail},
        "profile": {"ok": profile_ok, "detail": profile_detail},
        "ai_key": {"ok": ai_key_ok, "detail": "已配置" if ai_key_ok else "未配置"},
        "today_applications": get_today_application_count(),
        "pending_jobs": get_today_pending_count(),
    }
    all_ok = all(v.get("ok", True) for v in checks.values())
    return {"ok": all_ok, "checks": checks}





@router.post("/api/system/start")
async def start_automation():
    if deps.automation is not None and deps.automation.page is not None:
        return {"status": "already_started"}

    # 旧实例可能 page 为空但仍持有 Playwright，同线程并存两个实例会破坏 greenlet 驱动
    if deps.automation is not None:
        try:
            await _run_pw(deps.automation.close)
        except Exception:
            pass
        deps.automation = None
    # 淘汰可能被上次失败启动污染的 Playwright 线程
    await asyncio.to_thread(deps.reset_pw_executor)

    # 在后台线程启动浏览器，避免阻塞事件循环
    def _do_start():
        a = BossAutomation(headless=False)
        a.start()
        return a

    try:
        deps.automation = await _run_pw(_do_start)
    except Exception as e:
        deps.automation = None
        return {"status": "error", "message": f"浏览器启动失败: {e}"}

    if deps.automation is None or deps.automation.page is None:
        deps.automation = None
        return {"status": "error", "message": "浏览器启动后页面为空，请重试"}

    if deps.monitor_task is None or deps.monitor_task.done():
        deps.monitor_task = asyncio.create_task(chat_monitor_loop())
    await broadcast_ws({"type": "system", "event": "started"})
    return {"status": "started"}





@router.post("/api/system/stop")
async def stop_automation():
    if deps.monitor_task and not deps.monitor_task.done():
        deps.monitor_task.cancel()
        deps.monitor_task = None
    if deps.automation:
        try:
            await _run_pw(deps.automation._save_state)  # 正常关闭时保存登录态
        except Exception:
            pass
        try:
            await _run_pw(deps.automation.close)
        except Exception:
            pass
        deps.automation = None
    await broadcast_ws({"type": "system", "event": "stopped"})
    return {"status": "stopped"}





@router.post("/api/system/relogin")
async def relogin():
    """重新登录 BOSS直聘。会打开浏览器让用户扫码。"""
    if deps.monitor_task and not deps.monitor_task.done():
        deps.monitor_task.cancel()
        deps.monitor_task = None
    if deps.automation:
        try:
            await _run_pw(deps.automation.close)
        except Exception:
            pass
        deps.automation = None
    await asyncio.to_thread(deps.reset_pw_executor)

    def _do_relogin():
        a = BossAutomation(headless=False)
        a.start()
        a.login()
        # login() 会轮询等用户扫码，完成后保存状态
        return a

    try:
        deps.automation = await _run_pw(_do_relogin)
    except Exception as e:
        deps.automation = None
        return {"status": "error", "message": f"登录失败: {e}"}

    if deps.automation is None or deps.automation.page is None:
        deps.automation = None
        return {"status": "error", "message": "登录后页面异常，请重试"}

    if deps.monitor_task is None or deps.monitor_task.done():
        deps.monitor_task = asyncio.create_task(chat_monitor_loop())
    await broadcast_ws({"type": "system", "event": "relogin_ok"})
    return {"status": "ok", "message": "扫码登录成功"}





@router.post("/api/system/heartbeat")
async def manual_heartbeat():
    """手动心跳保活。"""
    if not deps.automation or deps.automation.page is None:
        raise HTTPException(status_code=503, detail="浏览器未启动")
    try:
        async with browser_session("heartbeat"):
            alive = await _run_pw(deps.automation.heartbeat)
    except BrowserBusy:
        raise HTTPException(status_code=409, detail="浏览器正忙，请稍后重试")
    except BrowserDailyLimit:
        raise HTTPException(status_code=429, detail="今日浏览器操作已达上限")
    if not alive:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")
    return {"status": "ok", "alive": True}





@router.post("/api/monitor/pause")
async def pause_monitor():
    deps.monitor_paused = True
    await broadcast_ws({"type": "monitor_paused"})
    return {"status": "paused"}





@router.post("/api/monitor/resume")
async def resume_monitor():
    deps.monitor_paused = False
    await broadcast_ws({"type": "monitor_resumed"})
    return {"status": "resumed"}





@router.post("/api/system/navigate-chat")
async def navigate_to_chat_page():
    """在浏览器中打开 BOSS 直聘聊天页。"""
    if not deps.automation or deps.automation.page is None:
        raise HTTPException(status_code=503, detail="浏览器未启动")
    try:
        async with browser_session("navigate-chat"):
            success = await _run_pw(deps.automation.navigate_to_chat)
    except BrowserBusy:
        raise HTTPException(status_code=409, detail="浏览器正忙，请稍后重试")
    except BrowserDailyLimit:
        raise HTTPException(status_code=429, detail="今日浏览器操作已达上限")
    return {
        "status": "ok" if success else "error",
        "message": "已跳转到聊天页" if success else "跳转失败，请检查登录状态",
    }





@router.get("/api/health")
def health():
    return {"status": "ok", "browser": deps.automation is not None}


# ══════════════════════════════════════
#  调试 / 页面分析（BOSS改版时诊断选择器）
# ══════════════════════════════════════





@router.post("/api/debug/selector-test")
async def test_selector(req: SelectorTest):
    """测试任意 CSS 选择器，返回匹配元素数和文本。"""
    if not deps.automation or deps.automation.page is None:
        raise HTTPException(status_code=503, detail="浏览器未启动")
    result = await _run_pw(
        lambda: deps.automation.page.evaluate(
            """(sel) => {
            try {
                const els = document.querySelectorAll(sel);
                const items = [];
                for (let i = 0; i < Math.min(els.length, 10); i++) {
                    items.push((els[i].innerText || '').trim().substring(0, 200));
                }
                return {count: els.length, samples: items};
            } catch(e) {
                return {error: e.message};
            }
        }""",
            req.selector,
        )
    )
    return result





@router.get("/api/debug/page-stats")
async def page_stats():
    """返回当前页面 DOM 统计，帮助诊断选择器失效。"""
    if not deps.automation or deps.automation.page is None:
        raise HTTPException(status_code=503, detail="浏览器未启动")
    result = await _run_pw(
        lambda: deps.automation.page.evaluate("""() => {
        const stats = {};
        stats.url = window.location.href;
        stats.title = document.title;
        stats.bodyLength = (document.body?.innerText || '').length;
        // 关键元素计数
        stats.liCount = document.querySelectorAll('li').length;
        stats.inputCount = document.querySelectorAll('input, textarea, [contenteditable]').length;
        stats.buttonCount = document.querySelectorAll('button').length;
        stats.messageItems = document.querySelectorAll('li.message-item, [class*="message-item"]').length;
        stats.listItems = document.querySelectorAll('li[role="listitem"]').length;
        stats.chatInput = document.querySelector('#chat-input') ? 1 : 0;
        stats.sendButton = document.querySelector('button[type="send"]') ? 1 : 0;
        // body 前 500 字符
        stats.bodyPreview = (document.body?.innerText || '').substring(0, 500);
        return stats;
    }""")
    )
    return result





@router.get("/api/debug/selectors-status")
async def selectors_status():
    """检查所有关键选择器的有效性。"""
    if not deps.automation or deps.automation.page is None:
        raise HTTPException(status_code=503, detail="浏览器未启动")
    from boss_automation import SELECTORS

    result = await _run_pw(
        lambda: deps.automation.page.evaluate(
            """(groups) => {
            const res = {};
            for (const [key, sels] of Object.entries(groups)) {
                for (const sel of sels) {
                    try {
                        const count = document.querySelectorAll(sel).length;
                        if (count > 0) {
                            res[key] = {selector: sel, count: count, ok: true};
                            break;
                        }
                    } catch(e) {}
                }
                if (!res[key]) res[key] = {selector: sels[sels.length-1], count: 0, ok: false};
            }
            return res;
        }""",
            SELECTORS,
        )
    )
    return result


# ══════════════════════════════════════
#  岗位搜索 & 管理
# ══════════════════════════════════════





@router.get("/api/districts")
def get_districts(city: str = ""):
    """返回指定城市的区县列表，供前端下拉使用"""
    if city and city in DISTRICTS:
        return {"city": city, "districts": DISTRICTS[city]}
    return {"city": city, "districts": {}}





@router.post("/api/company/info")
async def fetch_company_info(req: CompanyInfoRequest):
    """抓取公司信息. 优先读 24h 缓存, 缓存 miss 或强制刷新时调浏览器抓 BOSS /gongsi/<id>.html."""
    from boss_state import get_cached_company, save_company_cache

    if not req.company and not req.company_id:
        raise HTTPException(status_code=400, detail="company 或 company_id 必填一项")

    if not req.no_cache and req.use_cache:
        cached = get_cached_company(req.company, req.company_id, req.max_age_hours)
        if cached:
            return {"source": "cache", "data": cached}

    if not deps.automation or deps.automation.page is None:
        raise HTTPException(status_code=503, detail="浏览器未启动, 无法实时抓取")

    # 实时抓取: 委托 boss_firefox._fetch_company_info (暂无, 走兜底 HTML 解析)
    data = await _run_pw(_scrape_company_page, req.company, req.company_id)
    if not data:
        raise HTTPException(status_code=404, detail="未找到该公司信息")

    # 写缓存 (company_id 空时 upsert 走 name only, UNIQUE 约束会冲突, 改用 INSERT OR REPLACE)
    try:
        save_company_cache(
            name=req.company or data.get("name", ""),
            company_id=req.company_id or data.get("company_id", ""),
            industry=data.get("industry", ""),
            scale=data.get("scale", ""),
            stage=data.get("stage", ""),
            employee_count=data.get("employee_count", ""),
            founded=data.get("founded", ""),
            open_positions=data.get("open_positions", []),
            description=data.get("description", ""),
            source_url=data.get("source_url", ""),
        )
    except Exception as e:
        print(f"  ⚠️ save_company_cache 失败: {e}")

    return {"source": "live", "data": data}





@router.get("/api/company/cache/{name}")
async def company_cache_lookup(name: str, company_id: str = ""):
    """只查缓存, 不抓 BOSS."""
    from boss_state import get_cached_company
    cached = get_cached_company(name, company_id)
    if not cached:
        raise HTTPException(status_code=404, detail="缓存不存在")
    return {"data": cached}





@router.post("/api/company/check-applied")
async def check_company_applied(req: CompanyCheckRequest):
    """检查某公司是否已投递过."""
    from boss_state import has_company_been_applied
    if not req.company and not req.company_id:
        raise HTTPException(status_code=400, detail="company 或 company_id 必填一项")
    return has_company_been_applied(req.company, req.company_id or "")





@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    deps.ws_clients.append(websocket)
    try:
        await websocket.send_json(
            {
                "type": "connected",
                "status": {
                    "browser_running": deps.automation is not None,
                    "monitor_running": deps.monitor_task is not None and not deps.monitor_task.done(),
                },
            }
        )
        while True:
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
                if msg.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})
            except Exception:
                pass
    except WebSocketDisconnect:
        pass
    finally:
        if websocket in deps.ws_clients:
            deps.ws_clients.remove(websocket)


# ══════════════════════════════════════
#  后台监控循环
# ══════════════════════════════════════

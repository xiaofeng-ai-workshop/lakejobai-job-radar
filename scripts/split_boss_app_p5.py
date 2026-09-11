"""一次性切分脚本 — 把 boss_app.py 拆到 web/ 目录。

执行后不修改 boss_app.py，留作 shim 验证。最后一步单独删 boss_app.py。

本脚本可重复运行（幂等）：目标文件已存在则覆盖。
"""
import re
import subprocess
import pathlib

# ── 从 git HEAD 读 boss_app.py（P5 已把它改为 shim，需读稳定历史版本） ──
_HEAD = subprocess.run(
    ["git", "show", "HEAD:boss_app.py"],
    capture_output=True, text=True, cwd="."
).stdout
LINES = _HEAD.splitlines(keepends=True)
SRC = None  # 不再引用工作区 boss_app.py（已是 shim）


def extract(start, end):
    """提取 L[start..end]（1-indexed，包含两端）。"""
    return "".join(LINES[start-1:end])


# ── 路由分类 ──
ROUTER_OF = {
    "/api/jobs/search": "jobs",
    "/api/jobs/scan": "jobs",
    "/api/jobs/scan-and-apply": "jobs",
    "/api/jobs/fetch-details": "jobs",
    "/api/jobs/chat-suggestion": "jobs",
    "/api/jobs/apply": "apply",
    "/api/jobs/apply-batch": "apply",
    "/api/companies/applied": "apply",
    "/api/jobs/analyze": "analyze",
    "/api/jobs/optimize-resume": "analyze",
    "/api/conversations": "chat",
    "/api/jobs/{job_id}": "jobs",
    "/api/jobs/{job_id}/skip": "jobs",
    "/api/jobs": "jobs",
    "/api/shortlists": "jobs",
    "/api/shortlists/{sid}": "jobs",
    "/api/wechat-exchanges": "jobs",
    "/api/applications/clear": "jobs",
    "/api/districts": "system",
    "/api/settings": "settings",
    "/api/status": "system",
    "/api/stats": "system",
    "/api/doctor": "system",
    "/api/system/start": "system",
    "/api/system/stop": "system",
    "/api/system/relogin": "system",
    "/api/system/heartbeat": "system",
    "/api/system/navigate-chat": "system",
    "/api/monitor/pause": "system",
    "/api/monitor/resume": "system",
    "/api/health": "system",
    "/api/debug/selector-test": "system",
    "/api/debug/page-stats": "system",
    "/api/debug/selectors-status": "system",
    "/api/company/info": "system",
    "/api/company/cache/{name}": "system",
    "/api/company/check-applied": "system",
    "/": "system",
    "/ws": "system",
    "/api/conversations/clear": "chat",
    "/api/conversations/{conv_id}": "chat",
    "/api/conversations/{conv_id}/messages": "chat",
    "/api/conversations/{conv_id}/sync": "chat",
    "/api/conversations/{conv_id}/send": "chat",
    "/api/conversations/{conv_id}/open": "chat",
    "/api/conversations/{conv_id}/pause": "chat",
    "/api/conversations/{conv_id}/resume": "chat",
}

# ── Pydantic models 域映射（含起止行号）──
PYDANTIC_RANGES = {
    "jobs":      [(983,1007), (1026,1032), (1043,1052), (1062,1070)],
    "apply":     [(1009,1018), (1020,1024)],
    "analyze":   [(1034,1041), (1054,1060)],
    "chat":      [(1072,1074)],
    "settings":  [(1076,1104)],
    "system":    [(1358,1360), (2391,2397), (2399,2402)],
}

# ── Helper 函数起止行号（按域分组）──
HELPERS = {
    "jobs":    [(860,866), (867,885), (938,951), (952,967), (968,982)],
    "chat":    [(886,918), (919,937)],
    "system":  [(2445,2515)],
}


def find_route_ranges():
    """扫描所有 @app.X 装饰器，返回 [(deco_line, func_start, func_end, method, path)]"""
    routes = []
    SKIP_PATHS = {"/"}  # / 路径由 main.py 自己处理，不归任何 router
    i = 0
    while i < len(LINES):
        line = LINES[i].strip()
        m = re.match(r'@app\.(get|post|put|delete|websocket)\("([^"]+)"', line)
        if m:
            path = m.group(2)
            method = m.group(1).upper()
            if path in SKIP_PATHS:
                # 跳过整个函数（含装饰器 + def + 函数体）
                j = i + 1
                while j < len(LINES) and LINES[j].lstrip().startswith("@"):
                    j += 1
                if j < len(LINES) and (LINES[j].lstrip().startswith("def ") or LINES[j].lstrip().startswith("async def ")):
                    k = j + 1
                    while k < len(LINES):
                        s = LINES[k].lstrip()
                        if s and not s.startswith("#"):
                            indent = len(LINES[k]) - len(s)
                            if indent == 0 and (s.startswith("def ") or s.startswith("async def ") or s.startswith("@app.") or s.startswith("class ")):
                                break
                        k += 1
                    i = k
                    continue
                i += 1
                continue
            deco = i + 1
            j = i + 1
            while j < len(LINES) and LINES[j].lstrip().startswith("@"):
                j += 1
            if j >= len(LINES):
                break
            stripped = LINES[j].lstrip()
            if not (stripped.startswith("def ") or stripped.startswith("async def ")):
                i += 1
                continue
            func_start = j + 1
            k = func_start
            while k < len(LINES):
                s = LINES[k].lstrip()
                if s and not s.startswith("#"):
                    indent = len(LINES[k]) - len(s)
                    if indent == 0 and (s.startswith("def ") or s.startswith("async def ") or s.startswith("@app.") or s.startswith("class ")):
                        break
                k += 1
            func_end = k
            routes.append((deco, func_start, func_end, method, path))
            i = k
        else:
            i += 1
    return routes


# ── Imports 块（从 boss_app.py 头部抽取）──
# L1-2 shebang/docstring 不需要（main.py 自己写）
# L8-19: 标准库 imports
# L21-27: builtins monkey patch（移到 deps.py）
# L29-76: 第三方 + 项目内 imports

DEPS_PY_HEADER = '''"""web/deps.py — 共享依赖与全局状态（架构重组 §4.5 P5）。

提供：
- 全局状态变量：automation（浏览器单例）、monitor_task、ws_clients、monitor_paused
- 共享执行器：_playwright_executor（单线程）、_run_pw（Playwright 同步 API 异步包装）
- 共享 helper：broadcast_ws（WebSocket 广播）、CITY_MAP（城市代码）、DISTRICTS（区县筛选）
- 后台监控循环：chat_monitor_loop
- 全局 setter 函数：供 router 跨模块修改共享状态（Python `global` 不能跨模块）
"""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional

from fastapi import WebSocket

from boss_automation import BossAutomation
from boss_state import get_db, get_setting

# ── 给 print 加时间戳（保留 boss_app.py 原有行为） ──
from datetime import datetime
import builtins
_original_print = builtins.print
def _ts_print(*args, **kwargs):
    ts = datetime.now().strftime('%H:%M:%S')
    _original_print(f"[{ts}]", *args, **kwargs)
builtins.print = _ts_print

'''

DEPS_PY_GLOBALS = '''
# ══════════════════════════════════════
#  全局状态（架构重组 §4.5 P5，提到 deps.py 统一管理）
# ══════════════════════════════════════

automation: Optional[BossAutomation] = None
monitor_task: Optional[asyncio.Task] = None
ws_clients: List[WebSocket] = []
monitor_paused: bool = False


# ── setter 函数（Python `global` 不能跨模块，router 改共享状态必须走 setter） ──
def get_automation() -> Optional[BossAutomation]:
    return automation


def set_automation(value: Optional[BossAutomation]) -> None:
    global automation
    automation = value


def is_monitor_paused() -> bool:
    return monitor_paused


def set_monitor_paused(value: bool) -> None:
    global monitor_paused
    monitor_paused = value


def set_monitor_task(value: Optional[asyncio.Task]) -> None:
    global monitor_task
    monitor_task = value


def get_ws_clients() -> List[WebSocket]:
    return ws_clients


# Playwright 同步 API 要求所有操作在同一线程 —— 用单线程池保证
_playwright_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pw")


async def _run_pw(fn, *args, **kwargs):
    """在 Playwright 专属线程中执行同步操作，清除该线程的 asyncio 状态。"""

    def _wrapper():
        # Playwright sync API 检测到 event loop 会拒绝运行，先清掉
        try:
            asyncio.set_event_loop(None)
        except Exception:
            pass
        return fn(*args, **kwargs)

    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_playwright_executor, _wrapper)


# ══════════════════════════════════════
#  共享常量
# ══════════════════════════════════════

'''

DEPS_PY_FOOTER = '''


# ══════════════════════════════════════
#  WebSocket 广播 + 后台监控循环
# ══════════════════════════════════════

'''


def build_deps_py():
    """组装 deps.py：imports + globals/setters + executor/_run_pw + 常量 + broadcast_ws + chat_monitor_loop"""
    parts = [DEPS_PY_HEADER]
    # globals + setters
    parts.append(DEPS_PY_GLOBALS)
    # _playwright_executor + _run_pw（从 boss_app.py L136-152）
    parts.append(extract(136, 152))
    parts.append("\n\n")
    # CITY_MAP（从 L155-273）
    parts.append(extract(155, 273))
    parts.append("\n\n")
    # DISTRICTS（从 L275-857）
    parts.append(extract(275, 857))
    parts.append("\n\n\n")
    # broadcast_ws + chat_monitor_loop 头部
    parts.append(DEPS_PY_FOOTER)
    # broadcast_ws（L1111-1127）
    parts.append(extract(1111, 1127))
    parts.append("\n\n\n")
    # chat_monitor_loop（L2581-2707）
    parts.append(extract(2581, 2707))
    parts.append("\n")
    return "".join(parts)


# ── main.py 模板 ──
MAIN_PY = '''"""web/main.py — FastAPI 工厂 + 生命周期 + 静态 + 启动入口（架构重组 §4.5 P5）。

启动命令：python -m web.main [--port 8010] [--host 127.0.0.1] [--auto-start]

所有路由按域拆分到 web/routers/*.py，通过 include_router 挂载。
所有 /api/* 路径保持不变（架构 §4.5 收益：终端用户无感知）。
"""

import argparse
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from core.config import get_version
from web.deps import automation, monitor_task, chat_monitor_loop, set_monitor_task
from web.routers import jobs, apply, analyze, chat, settings as settings_router, system


def create_app() -> FastAPI:
    """FastAPI 工厂：可被测试或 ASGI 服务器复用。"""
    app = FastAPI(title="BOSS直聘自动化控制台", version=get_version())

    app.add_middleware(
        CORSMiddleware,
        # 仅允许本机来源，防止任意网页跨域读取本地控制台（含 API Key 等敏感设置）
        allow_origin_regex=r"^https?://(127\\.0\\.0\\.1|localhost|\\[::1\\])(:\\d+)?$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── 静态文件 ──
    static_dir = Path(__file__).parent / "static"
    static_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(static_dir), html=False), name="static")

    # ── 根路径：返回 dashboard.html ──
    @app.get("/", response_class=HTMLResponse)
    def index():
        html_path = static_dir / "dashboard.html"
        if html_path.exists():
            resp = HTMLResponse(content=html_path.read_text(encoding="utf-8"))
            resp.headers["Cache-Control"] = "no-cache"
            return resp
        return HTMLResponse(content="<h1>BOSS直聘自动化控制台</h1><p>dashboard.html 未找到</p>")

    # ── 路由挂载（按域）──
    app.include_router(jobs.router)
    app.include_router(apply.router)
    app.include_router(analyze.router)
    app.include_router(chat.router)
    app.include_router(settings_router.router)
    app.include_router(system.router)

    # ── 启动钩子（清理 junk + 启动监控）──
    @app.on_event("startup")
    async def on_startup():
        # 清理旧垃圾会话 + 合并同名重复会话
        try:
            db = get_db()
            junk_names = [
                "HR",
                "你好",
                "消息",
                "未知HR",
                "AI简历",
                "简历更新",
                "附件简历制作",
                "附件上传",
            ]
            for name in junk_names:
                db.execute("DELETE FROM conversations WHERE hr_name = ?", (name,))
            db.execute("DELETE FROM conversations WHERE hr_name IS NULL OR length(hr_name) < 2")
            # 合并同名重复：保留最早的，把重复的改成 closed
            db.execute("""
                UPDATE conversations SET status = 'closed'
                WHERE id NOT IN (
                    SELECT MIN(id) FROM conversations WHERE status != 'closed' GROUP BY hr_name
                ) AND status != 'closed'
            """)
            db.commit()
        except Exception:
            pass
        if automation is not None and automation.page is not None:
            set_monitor_task(asyncio.create_task(chat_monitor_loop()))

    return app


# ── 模块级 app（uvicorn / TestClient 入口） ──
import asyncio  # noqa: E402
app = create_app()


def main():
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--auto-start", action="store_true", help="启动时自动打开浏览器")
    args = parser.parse_args()

    if args.auto_start:
        try:
            from boss_automation import BossAutomation
            from web.deps import set_automation, _playwright_executor

            def _do_start():
                a = BossAutomation(headless=False)
                a.start()
                return a

            set_automation(_playwright_executor.submit(_do_start).result())
            print("✅ 浏览器已启动")
        except Exception as e:
            print(f"⚠️ 自动启动失败: {e}")

    print(f"\\n🚀 BOSS直聘自动化控制台: http://{args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
'''


# ── Router 文件模板 ──
ROUTER_IMPORTS = '''"""{} web/routers/{}.py — {} 域（架构重组 §4.5 P5）。

{}
"""

from fastapi import APIRouter, HTTPException, Request

from web.deps import {}

router = APIRouter(tags=["{}"])

'''

ROUTER_HELPERS_IMPORT = '''
# ── 域内 helper（来自 boss_app.py） ──
'''


def build_router(domain, helpers_imports):
    """组装一个 router 文件：imports + router + Pydantic models + helper + 路由函数"""
    parts = []
    # 头部说明
    desc_map = {
        "jobs":    "jobs 域路由：搜索/扫描/详情补齐/岗位列表/候选池/微信交换等",
        "apply":   "apply 域路由：单岗位投递、批量投递、已投递公司列表",
        "analyze": "analyze 域路由：JD 匹配度分析、简历优化",
        "chat":    "chat 域路由：会话/消息/同步/手动发送/自动回复暂停/会话清空",
        "settings": "settings 域路由：设置读写（PUT 全量更新）",
        "system":  "system 域路由：状态/诊断/浏览器控制/监控/WebSocket/调试/公司信息",
    }
    parts.append(ROUTER_IMPORTS.format(
        desc_map.get(domain, ""),
        domain,
        desc_map.get(domain, ""),
        f"全部端点：{len([r for r in find_route_ranges() if ROUTER_OF.get(r[4]) == domain])} 条",
        helpers_imports,
        domain,
    ))
    # Pydantic models
    for s, e in PYDANTIC_RANGES.get(domain, []):
        parts.append("\n\n")
        parts.append(extract(s, e))
    # 域内 helper
    if domain in HELPERS:
        parts.append("\n\n")
        parts.append(ROUTER_HELPERS_IMPORT)
        for s, e in HELPERS[domain]:
            parts.append("\n\n")
            parts.append(extract(s, e))
    # 路由函数（按装饰器行号顺序）
    routes = [r for r in find_route_ranges() if ROUTER_OF.get(r[4]) == domain]
    routes.sort(key=lambda r: r[0])  # 按装饰器行号排序
    for deco, fs, fe, method, path in routes:
        parts.append("\n\n\n")
        # 装饰器行 + 函数体
        func_text = extract(deco, fe)
        # 改 @app.X → @router.X
        func_text = re.sub(r'^@app\.(\w+)\(', f'@router.\\1(', func_text, flags=re.M)
        # 改 global X（Python 不能跨模块 global）→ setter
        func_text = _rewrite_globals(func_text)
        parts.append(func_text)
    return "".join(parts) + "\n"


def _rewrite_globals(func_text):
    """把函数体里的 `global monitor_paused` / `global automation, monitor_task` 改成 setter 调用。"""
    # global monitor_paused → from web.deps import set_monitor_paused; set_monitor_paused(...)
    # 实际我们改用模块属性直接赋值: deps.monitor_paused = True
    # 但这需要在函数体内 import web.deps as deps（顶部 import 已加）
    # 更简单：函数体内 `global monitor_paused; monitor_paused = True` → `set_monitor_paused(True)`
    # 这里把 `global xxx;` 去掉，把 `xxx = value` 改成 `set_xxx(value)` 或 `from web.deps import xxx; xxx = value`（仍需 global）
    # Python 规则：函数内给变量赋值（且该变量在本文件未声明为 global）会创建局部变量，丢掉模块引用。
    # 我们 router 文件不 import monitor_paused 等可变全局为局部名，而是通过 web.deps 直接访问。
    # 简化：函数体里 `monitor_paused = True` 改成 `from web.deps import monitor_paused as _mp; _mp = True` —— 不行。
    # 正确做法：去掉 global，把赋值改成 setter 调用。
    # 精确替换：
    func_text = re.sub(r'^(\s+)global\s+(\w[\w,\s]*)\s*\n', '', func_text, flags=re.M)
    # 现在剩下的 `monitor_paused = True` 等，会因为 Python 函数内赋值成为局部变量——丢失模块引用
    # 解决：函数体顶部注入 `import web.deps` + 把 `monitor_paused = True` 改成 `web.deps.monitor_paused = True`
    # 检测函数体内所有赋值的目标名（仅替换已知全局）
    for name in ('monitor_paused', 'automation', 'monitor_task', 'ws_clients'):
        # 形如 `    monitor_paused = True` → `    web.deps.monitor_paused = True`
        func_text = re.sub(
            rf'^(\s+){name}\s*=\s*',
            lambda m, n=name: f'{m.group(1)}web.deps.{n} = ',
            func_text, flags=re.M,
        )
    return func_text


# ── 顶部 router imports（自动从 boss_app.py 头部抽取必要的） ──
# 简化处理：每个 router 顶部加 `from web import deps` + 常用第三方 import
def router_top_imports(domain):
    base = (
        "from fastapi import APIRouter, HTTPException, Request\n"
        "from fastapi.responses import HTMLResponse\n"
        "from pydantic import BaseModel\n"
        "from typing import Optional, List\n"
        "from web import deps\n"
    )
    # 按域加额外 imports
    extras = {
        "jobs":    "from boss_state import (add_application, get_application_by_url, list_applications,\n    update_application_from_job, add_to_shortlist, remove_from_shortlist,\n    list_shortlists, is_in_shortlist, get_setting, get_wechat_exchanges,\n    update_application_status, get_application, list_applications)\nfrom core.scrape import browser_session, BrowserBusy, BrowserDailyLimit\nfrom boss_replier import generate_greeting\n",
        "apply":   "from boss_state import (add_application, get_application_by_url, get_application,\n    update_application_from_job, get_today_application_count, list_applications)\nfrom boss_replier import generate_greeting\nfrom core.scrape import browser_session, BrowserBusy, BrowserDailyLimit\n",
        "analyze": "from boss_state import get_setting\nfrom core.analyze import analyze_single_jd\n",
        "chat":    "from boss_state import (list_active_conversations, get_conversation, get_messages,\n    replace_conversation_messages, add_message, get_or_create_conversation,\n    update_conversation_status, set_auto_reply, get_setting)\nfrom boss_replier import generate_greeting\nfrom core.scrape import browser_session, BrowserBusy, BrowserDailyLimit\n",
        "settings":"from boss_state import get_all_settings, set_setting\n",
        "system":  "from boss_state import (get_setting, set_setting, list_active_conversations,\n    count_filtered_applications, get_total_application_count,\n    count_applied_applications, get_daily_limit, count_hours_replied_in_range)\nfrom boss_automation import BossAutomation\nfrom boss_replier import generate_greeting\nfrom core.scrape import browser_session, BrowserBusy, BrowserDailyLimit\nfrom web.deps import _playwright_executor\nfrom fastapi import WebSocket, WebSocketDisconnect\n",
    }
    return base + extras.get(domain, "")


def build_router_v2(domain):
    """组装 router 文件：顶部 imports（含 web.deps 别名用于 setter 替代）+ Pydantic + 路由"""
    desc_map = {
        "jobs":    "jobs 域路由：搜索/扫描/详情补齐/岗位列表/候选池/微信交换等",
        "apply":   "apply 域路由：单岗位投递、批量投递、已投递公司列表",
        "analyze": "analyze 域路由：JD 匹配度分析、简历优化",
        "chat":    "chat 域路由：会话/消息/同步/手动发送/自动回复暂停/会话清空",
        "settings":"settings 域路由：设置读写（PUT 全量更新）",
        "system":  "system 域路由：状态/诊断/浏览器控制/监控/WebSocket/调试/公司信息",
    }
    routes_in = [r for r in find_route_ranges() if ROUTER_OF.get(r[4]) == domain]
    routes_in.sort(key=lambda r: r[0])

    parts = []
    parts = []
    parts.append(f'"""{desc_map.get(domain, "")}（架构重组 §4.5 P5）。\n\n')
    parts.append(f"全部端点：{len(routes_in)} 条。\n")
    parts.append('"""\n\n')
    # 顶部 imports
    parts.append(router_top_imports(domain))
    parts.append("\n\n")
    # ── 共享全局导入（web.deps 内单例）──
    parts.append(
        "from web.deps import (\n"
        "    automation, monitor_task, ws_clients, monitor_paused,\n"
        "    _run_pw, broadcast_ws, _playwright_executor,\n"
        "    CITY_MAP, DISTRICTS,\n"
        "    get_automation, set_automation,\n"
        "    is_monitor_paused, set_monitor_paused,\n"
        "    set_monitor_task, get_ws_clients,\n"
        ")\n"
    )
    parts.append("\n\n")
    # router 定义
    parts.append(f'router = APIRouter(tags=["{domain}"])\n')
    parts.append("\n\n")
    # Pydantic models（按行号顺序）
    for s, e in sorted(PYDANTIC_RANGES.get(domain, []), key=lambda x: x[0]):
        parts.append(extract(s, e))
        parts.append("\n\n")
    # 域内 helper
    if domain in HELPERS:
        for s, e in HELPERS[domain]:
            parts.append(extract(s, e))
            parts.append("\n\n\n")
    # 路由函数
    for deco, fs, fe, method, path in routes_in:
        func_text = extract(deco, fe)
        # 改 @app.X → @router.X
        func_text = re.sub(r'^@app\.(\w+)\(', r'@router.\1(', func_text, flags=re.M)
        # 处理 global 跨模块：去掉 global 关键字，把赋值改成 web.deps.X = ...
        func_text = _rewrite_globals(func_text)
        parts.append(func_text)
        parts.append("\n\n\n")
    return "".join(parts).rstrip() + "\n"


if __name__ == "__main__":
    routes = find_route_ranges()
    print(f"扫描到 {len(routes)} 个路由")
    for d in ('jobs', 'apply', 'analyze', 'chat', 'settings', 'system'):
        n = sum(1 for r in routes if ROUTER_OF.get(r[4]) == d)
        print(f"  {d}: {n} 路由")

    # 写 deps.py
    pathlib.Path("web/deps.py").write_text(build_deps_py(), encoding="utf-8")
    print(f"\n[OK] web/deps.py written")

    # 写 main.py
    pathlib.Path("web/main.py").write_text(MAIN_PY, encoding="utf-8")
    print(f"[OK] web/main.py written")

    # 写 6 个 router
    for d in ('jobs', 'apply', 'analyze', 'chat', 'settings', 'system'):
        p = pathlib.Path(f"web/routers/{d}.py")
        p.write_text(build_router_v2(d), encoding="utf-8")
        size = p.stat().st_size
        print(f"[OK] web/routers/{d}.py written ({size} bytes)")

    print("\n⚠️  boss_app.py 暂未删除，留作过渡 shim（最终验证后单独删）")
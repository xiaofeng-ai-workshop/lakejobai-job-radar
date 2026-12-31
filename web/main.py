"""web/main.py — FastAPI 工厂 + 生命周期 + 静态 + 启动入口（架构重组 §4.5 P5）。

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

from boss_state import get_db
from core.config import get_version
from web import deps
from web.deps import chat_monitor_loop, set_monitor_task
from web.routers import analyze, apply, capabilities, chat, jobs, system
from web.routers import profiles as profiles_router
from web.routers import resumes as resumes_router
from web.routers import settings as settings_router
from web.routers import targets as targets_router


def create_app() -> FastAPI:
    """FastAPI 工厂：可被测试或 ASGI 服务器复用。"""
    app = FastAPI(title="BOSS直聘自动化控制台", version=get_version())

    app.add_middleware(
        CORSMiddleware,
        # 仅允许本机来源，防止任意网页跨域读取本地控制台（含 API Key 等敏感设置）
        allow_origin_regex=r"^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$",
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
    app.include_router(capabilities.router)
    # V2：简历资产 / 目标岗位 / 画像快照
    app.include_router(resumes_router.router)
    app.include_router(targets_router.router)
    app.include_router(profiles_router.router)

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
        if deps.automation is not None and deps.automation.page is not None:
            set_monitor_task(asyncio.create_task(chat_monitor_loop()))
        # V2 进程内轻量调度器：定时采集 + 周期评估（只对显式启用的目标生效，无到期目标时为空转）
        from web import scheduler as scheduler_mod

        app.state.scheduler_task = asyncio.create_task(scheduler_mod.scheduler_loop())

    @app.on_event("shutdown")
    async def on_shutdown():
        task = getattr(app.state, "scheduler_task", None)
        if task is not None and not task.done():
            task.cancel()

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
            from web.deps import _run_pw, set_automation

            def _do_start():
                a = BossAutomation(headless=False)
                a.start()
                return a

            set_automation(asyncio.run(_run_pw(_do_start)))
            print("[OK] 浏览器已启动")
        except Exception as e:
            print(f"[WARN] 自动启动失败: {e}")

    print(f"\n[START] BOSS直聘自动化控制台: http://{args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()

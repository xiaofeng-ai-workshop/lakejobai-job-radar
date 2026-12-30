"""P1 修复：Web 调用面路由面验证（守住重组后的路由面）。

约束：import `web.main` 会经 `boss_automation` 拉起 `playwright.sync_api` 的 driver
后台进程，与 pytest 的 stdout 捕获冲突（I/O closed file），且该冲突与测试逻辑无关。
因此用环境变量门控：
- 默认 `pytest` 不触发 playwright，本文件所有用例 skip（不影响套件全绿）；
- 在有浏览器/真实依赖的环境运行：`LAKEJOB_WEB_TESTS=1 pytest -s tests/test_web_api.py`

验证目标（静态，无需真实请求）：
- create_app 工厂可构造、路由按域挂载无冲突（导入即触发 include_router）；
- openapi 暴露的核心端点真实存在（守住路由不被误删）；
- 无重复 operation_id（重组 P5 明确禁止，否则 FastAPI warning）。
"""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def _load_app():
    if not os.environ.get("LAKEJOB_WEB_TESTS"):
        pytest.skip(
            "playwright driver 与 pytest 捕获冲突；"
            "在有浏览器环境运行：LAKEJOB_WEB_TESTS=1 pytest -s tests/test_web_api.py"
        )
    from web import main as web_main

    return web_main.app


@pytest.fixture
def web_app():
    return _load_app()


def test_app_factory_builds(web_app):
    assert web_app is not None
    assert hasattr(web_app, "openapi")


def test_openapi_exposes_core_endpoints(web_app):
    spec = web_app.openapi()
    paths = set(spec["paths"].keys())
    for ep in [
        "/api/jobs/search",
        "/api/jobs/analyze",
        "/api/jobs/optimize-resume",
        "/api/jobs/chat-suggestion",
        "/api/capabilities",
        "/api/conversations",
        "/api/system/relogin",
    ]:
        assert ep in paths, f"openapi 缺失核心端点 {ep}"


def test_no_duplicate_operation_ids(web_app):
    op_ids = [
        r.operation_id
        for r in web_app.routes
        if getattr(r, "operation_id", None)
    ]
    assert len(op_ids) == len(set(op_ids)), f"存在重复 operation_id: {op_ids}"


# ── 无副作用只读端点冒烟（P5 漏搬 import 的回归护栏）──
# 背景：openapi 只能证明路由挂上了，证明不了函数体跑得通。P5 拆分时多个 router
# 丢了 asyncio/json/sys/Path/boss_state 函数等 import，路由在 openapi 里一切正常，
# 真正请求时才 NameError → 500。这里逐个打一遍只读端点，把这类问题钉死在测试里。
READONLY_ENDPOINTS = [
    "/api/capabilities",
    "/api/health",
    "/api/status",
    "/api/stats",
    "/api/doctor",
    "/api/jobs",
    "/api/conversations",
    "/api/settings",
    "/api/shortlists",
    "/api/districts?city=武汉",
]


def test_readonly_endpoints_smoke(web_app):
    from fastapi.testclient import TestClient

    client = TestClient(web_app)
    failures = []
    for ep in READONLY_ENDPOINTS:
        resp = client.get(ep)
        if resp.status_code >= 500:
            failures.append(f"{ep} -> {resp.status_code} {resp.text[:200]}")
    assert not failures, "只读端点 5xx（多为未定义名 / 导入缺失）:\n" + "\n".join(failures)


# ── Playwright 专属线程残留 _running_loop 回归护栏 ──
# Playwright sync API 在 greenlet 中 run_until_complete，启动失败或未关闭时
# 会在工作线程残留 _running_loop；复用该线程再次 start 会报
# "using Playwright Sync API inside the asyncio loop"。
# 修复方式：新建浏览器前调用 reset_pw_executor 淘汰旧线程，而非清 _running_loop
# （强行清会破坏旧实例的 stop()）。
def test_reset_pw_executor_discards_stale_loop(web_app):
    import asyncio

    from web import deps

    async def _case():
        loop = asyncio.get_running_loop()
        old_executor = deps._playwright_executor
        await loop.run_in_executor(old_executor, asyncio._set_running_loop, loop)

        await asyncio.to_thread(deps.reset_pw_executor)
        assert deps._playwright_executor is not old_executor
        assert await deps._run_pw(lambda: asyncio._get_running_loop()) is None

        for _ in range(3):
            assert await deps._run_pw(lambda: asyncio._get_running_loop()) is None

    asyncio.run(_case())


# ── /api/doctor 浏览器二进制与登录态真校验护栏 ──
# 旧实现把 boss_login 直接等同 browser_ok（浏览器起来即报已登录），
# 且不检查 Playwright 浏览器二进制是否安装，导致启动失败前诊断不出根因。
def test_doctor_checks_binary_and_real_login(web_app):
    from types import SimpleNamespace

    from fastapi.testclient import TestClient

    from web import deps

    client = TestClient(web_app)
    original = deps.automation
    try:
        deps.automation = SimpleNamespace(page=object(), check_logged_in=lambda: False)
        checks = client.get("/api/doctor").json()["checks"]
        assert checks["browser"]["ok"] is True
        assert checks["boss_login"]["ok"] is False
        assert "过期" in checks["boss_login"]["detail"]
        assert "expected_revision" in checks["browser_binary"]
        assert "profile" in checks

        deps.automation.check_logged_in = lambda: True
        checks = client.get("/api/doctor").json()["checks"]
        assert checks["boss_login"] == {"ok": True, "detail": "已登录"}
    finally:
        deps.automation = original

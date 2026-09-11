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

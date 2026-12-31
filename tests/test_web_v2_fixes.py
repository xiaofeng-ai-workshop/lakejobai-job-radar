"""V2 修复回归：闸门覆盖翻页投递、采集补 JD 后打分、画像按城市、登录失效暂停、简历详情/下载。

全部使用临时库与 mock，不触网、不启动浏览器、不触发真实采集。
"""

import pytest
from fastapi.testclient import TestClient

import boss_state as bs
from core import analyze as analyze_mod
from core import matcher, profile
from web import deps, target_jobs


@pytest.fixture
def db(tmp_path, monkeypatch):
    bs._local.conn = None
    old_path = bs.DB_PATH
    bs.DB_PATH = tmp_path / "v2_fixes.db"
    bs.init_db()
    yield tmp_path
    try:
        if getattr(bs._local, "conn", None) is not None:
            bs._local.conn.close()
    except Exception:
        pass
    bs._local.conn = None
    bs.DB_PATH = old_path


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setattr("core.resume_files.ATTACHMENT_DIR", db / ".boss_profile" / "resumes")
    monkeypatch.setattr("core.resume_files.ROOT", db)
    from web import main as web_main

    with TestClient(web_main.app) as c:
        yield c


class _FakeSession:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


def _fake_llm_json(prompt, system_prompt, temperature=0.4):
    dims = {}
    for key, score in zip(["keywords", "experience", "skills", "priority"], [90, 80, 70, 60]):
        dims[key] = {"score": score, "hit": [f"{key}-hit"], "gap": [f"{key}-gap"], "suggestion": "建议"}
    return {"dimensions": dims, "summary": "匹配结论", "rewrite_example": "改写示例"}


class _FakeAutomation:
    """只实现 collect_target 用到的 search / fetch_detail 协议。"""

    def __init__(self, jobs, details):
        self.page = object()
        self.last_search_issue = ""
        self._jobs = jobs
        self._details = details
        self.detail_calls = []

    def search(self, keyword, city_code="100010000", **kwargs):
        return list(self._jobs)

    def fetch_detail(self, url):
        self.detail_calls.append(url)
        return dict(self._details.get(url, {}))


def _make_role():
    rid = bs.create_resume(
        {
            "name": "通用简历",
            "kind": "general",
            "text_content": "五年 Python 后端开发经验，熟悉 FastAPI 与 Kubernetes 平台建设。",
            "text_hash": "h-resume",
            "source_kind": "original",
        }
    )
    bs.set_default_resume(rid)
    tid = bs.create_target_role(
        {"keyword": "后端", "city": "北京", "resume_id": rid, "collect_enabled": 1, "collect_frequency": "daily"}
    )
    return rid, bs.get_target_role(tid)


def test_collect_target_fills_jd_then_scores(db, monkeypatch):
    rid, role = _make_role()
    url = "https://www.zhipin.com/job_detail/collect-1.html"
    auto = _FakeAutomation(
        jobs=[
            {
                "title": "后端开发工程师",
                "company": "示例公司",
                "url": "/job_detail/collect-1.html",
                "salary": "20-30K",
                "city": "北京·朝阳区",
                "hr_active_days": -1,
            }
        ],
        details={url: {"description": "岗位职责：负责 Python 与 FastAPI 服务开发，熟悉 K8s 优先。"}},
    )
    monkeypatch.setattr(target_jobs.deps, "automation", auto)
    monkeypatch.setattr(target_jobs.deps, "_run_pw", lambda fn, *a, **k: _async_call(fn, *a, **k))
    monkeypatch.setattr(target_jobs, "browser_session", lambda reason="": _FakeSession())
    monkeypatch.setattr(matcher, "_llm_json", _fake_llm_json)

    import asyncio

    res = asyncio.run(target_jobs.collect_target(role))

    assert res["saved"] == 1
    assert res["jd_filled"] == 1
    assert res["scored"] == 1
    assert auto.detail_calls == [url]
    app = bs.get_application_by_url(url)
    assert app and "Python" in app["description"]
    assert app["match_score"] is not None
    assert app["resume_id"] == rid
    # 采集后仍不自动投递
    assert app["status"] == "pending"


async def _async_call(fn, *a, **k):
    return fn(*a, **k)


def test_collect_target_pauses_on_login_issue(db, monkeypatch):
    _, role = _make_role()
    auto = _FakeAutomation(jobs=[], details={})
    auto.last_search_issue = "登录态已失效，请重新扫码登录"
    monkeypatch.setattr(target_jobs.deps, "automation", auto)
    monkeypatch.setattr(target_jobs.deps, "_run_pw", lambda fn, *a, **k: _async_call(fn, *a, **k))
    monkeypatch.setattr(target_jobs, "browser_session", lambda reason="": _FakeSession())

    import asyncio

    res = asyncio.run(target_jobs.collect_target(role))
    assert res["skipped"] == "login_required"
    assert "登录" in res["message"]
    assert bs.get_target_role(role["id"])["collect_enabled"] == 0


def test_analyze_market_filters_by_city(monkeypatch):
    jobs = [
        {"description": "Python FastAPI 后端 " * 5, "job_title": "后端开发", "city": "北京·朝阳区"},
        {"description": "Python 后端开发工程师 " * 5, "job_title": "后端开发", "city": "上海·浦东新区"},
    ]
    monkeypatch.setattr(analyze_mod, "fetch_jobs_with_jd", lambda *a, **k: list(jobs))
    monkeypatch.setattr(
        analyze_mod,
        "split_jobs",
        lambda jobs_all, kws, kw_scope=None, direction=None: (jobs_all, [], [], []),
    )
    monkeypatch.setattr(analyze_mod, "is_tech_job", lambda j: True)

    out, *_ = analyze_mod.analyze_market(10, kws=["后端"], city="北京")
    assert len(out) == 1 and out[0]["city"].startswith("北京")

    out_all, *_ = analyze_mod.analyze_market(10, kws=["后端"], city="全国")
    assert len(out_all) == 2

    with pytest.raises(RuntimeError, match="成都"):
        analyze_mod.analyze_market(10, kws=["后端"], city="成都")


def test_build_snapshot_passes_city(monkeypatch):
    seen = {}

    def fake_analyze(limit, **kwargs):
        seen.update(kwargs)
        return [], [], [], [], [], [], {}

    monkeypatch.setattr(profile, "analyze_market", fake_analyze)
    profile.build_snapshot({"keyword": "后端", "city": "武汉", "eval_cycle": "weekly"})
    assert seen.get("city") == "武汉"


def test_scan_and_apply_route_uses_gate(client, monkeypatch):
    ok_url = "https://www.zhipin.com/job_detail/ok.html"
    low_url = "https://www.zhipin.com/job_detail/unevaluated.html"

    class FakeScanner:
        def __init__(self):
            self.page = object()
            self.applied = []

        def scan_and_apply_all_pages(
            self, max_pages=5, greeting=None, dedup_company=True, filter_inactive_hr=True, gate=None, on_scanned=None
        ):
            cards = [
                {
                    "title": "后端开发",
                    "company": "甲公司",
                    "url": ok_url,
                    "salary": "20-30K",
                    "city": "北京·朝阳区",
                    "hr_active_days": -1,
                },
                {
                    "title": "数据开发",
                    "company": "乙公司",
                    "url": low_url,
                    "salary": "25-35K",
                    "city": "北京·海淀区",
                    "hr_active_days": -1,
                },
            ]
            if on_scanned is not None:
                on_scanned(cards)
            applied = 0
            for j in cards:
                ok = True
                if gate is not None:
                    verdict = gate(j.get("url", ""), j)
                    ok = verdict[0] if isinstance(verdict, tuple) else bool(verdict)
                if ok:
                    applied += 1
                    self.applied.append(j["url"])
            return {
                "pages_processed": 1,
                "total_scanned": len(cards),
                "total_applied": applied,
                "total_failed": 0,
                "total_skipped_company": 0,
                "total_skipped_inactive_hr": 0,
                "total_filtered_keyword": 0,
                "total_blocked": 0,
            }

    fake = FakeScanner()
    monkeypatch.setattr(deps, "automation", fake)
    monkeypatch.setattr("web.routers.jobs._run_pw", _async_call)
    monkeypatch.setattr("web.routers.jobs.browser_session", lambda reason="": _FakeSession())

    # 达标岗位预置分数；另一条保持未评估
    aid = bs.add_application(
        {"title": "后端开发", "company": "甲公司", "url": ok_url, "description": "JD " * 20}
    )
    bs.set_application_match(aid, 88.0, "{}", "k", None)

    resp = client.post("/api/jobs/scan-and-apply", json={"max_pages": 1})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_applied"] == 1
    assert data["total_blocked"] == 1
    assert data["blocked"][0]["code"] == "not_evaluated"
    assert fake.applied == [ok_url]
    # 扫描到的卡片已入库（闸门才能查分）
    assert bs.get_application_by_url(low_url) is not None


def test_resume_detail_download_and_best_score(client):
    text = "五年 Python 后端开发经验，熟悉 FastAPI、Kubernetes 与 MySQL 调优。"
    created = client.post("/api/resumes", json={"name": "通用版", "kind": "general", "text_content": text})
    rid = created.json()["resume"]["id"]

    detail = client.get(f"/api/resumes/{rid}")
    assert detail.status_code == 200 and detail.json()["text"] == text

    dl = client.get(f"/api/resumes/{rid}/download")
    assert dl.status_code == 200 and dl.text == text

    aid = bs.add_application({"title": "后端开发", "company": "甲公司", "url": "https://example.com/j1"})
    bs.set_application_match(aid, 86.5, "{}", "k", rid)
    listed = client.get("/api/resumes").json()["resumes"]
    row = next(r for r in listed if r["id"] == rid)
    assert row["best_match_score"] == 86.5

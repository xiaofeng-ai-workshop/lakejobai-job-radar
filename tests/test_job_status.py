"""岗位关闭检测（方案 2 回访核实 + 方案 3 投递前拦截）回归测试。"""

import asyncio
from datetime import datetime
from types import SimpleNamespace

import pytest

import boss_state as bs
from core.job_status import (
    JOB_STATUS_ACTIVE,
    JOB_STATUS_CLOSED,
    JOB_STATUS_GONE,
    parse_job_status,
)


@pytest.fixture
def fresh_db(tmp_path):
    bs._local.conn = None
    old_path = bs.DB_PATH
    bs.DB_PATH = tmp_path / "job_status_test.db"
    bs.init_db()
    yield bs.DB_PATH
    try:
        if getattr(bs._local, "conn", None) is not None:
            bs._local.conn.close()
    except Exception:
        pass
    bs._local.conn = None
    bs.DB_PATH = old_path


class _FakePage:
    """最小页面桩：只实现 detect_job_status 用到的 evaluate / title。"""

    def __init__(self, status_text="", title=""):
        self._status_text = status_text
        self._title = title

    def evaluate(self, _js):
        return self._status_text

    def title(self):
        return self._title


class _FakeGotoPage(_FakePage):
    def __init__(self, status_text):
        super().__init__(status_text)
        self.url = "https://www.zhipin.com/job_detail/x.html"

    def goto(self, url, **kw):
        return SimpleNamespace(status=200)


class _NullSession:
    """替代 browser_session：不碰全局锁与频率闸门。"""

    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def test_parse_job_status_variants():
    # 2026-12-31 实机核对：在线「招聘中」/ 关闭「职位已关闭」/ 404 页面不存在
    assert parse_job_status("招聘中") == JOB_STATUS_ACTIVE
    assert parse_job_status("职位已关闭") == JOB_STATUS_CLOSED
    assert parse_job_status("", http_status=404) == JOB_STATUS_GONE
    assert parse_job_status("", title="您访问的页面不存在-BOSS直聘") == JOB_STATUS_GONE
    assert parse_job_status("") == ""
    assert parse_job_status("其他没见过的文案") == ""


def test_set_job_status_records_closed_at_and_clears_on_reopen(fresh_db):
    aid = bs.add_application({"title": "项目", "company": "A", "url": "https://www.zhipin.com/job_detail/a.html"})
    assert bs.set_job_status(aid, "closed")["job_status"] == "closed"
    row = bs.get_application(aid)
    assert row["status_checked_at"] and row["closed_at"]

    # 恢复在招：清空 closed_at
    bs.set_job_status(aid, "active")
    row = bs.get_application(aid)
    assert row["job_status"] == "active" and row["closed_at"] is None

    # 非法状态不落库
    assert bs.set_job_status(aid, "whatever") is None
    assert bs.get_application(aid)["job_status"] == "active"


def test_recheck_candidates_skip_closed_and_stale(fresh_db):
    never = bs.add_application({"title": "项目", "url": "https://www.zhipin.com/job_detail/never.html"})
    fresh = bs.add_application({"title": "项目", "url": "https://www.zhipin.com/job_detail/fresh.html"})
    stale = bs.add_application({"title": "项目", "url": "https://www.zhipin.com/job_detail/stale.html"})
    closed = bs.add_application({"title": "项目", "url": "https://www.zhipin.com/job_detail/closed.html"})
    filtered = bs.add_application({"title": "项目", "url": "https://www.zhipin.com/job_detail/filtered.html"})

    bs.update_application_status(filtered, "filtered")
    bs.set_job_status(fresh, "active")  # 刚查过 → 不在 stale 窗口
    bs.set_job_status(closed, "closed")  # 已关闭 → 不再回访
    bs.set_job_status(stale, "active")
    db = bs.get_db()
    db.execute("UPDATE applications SET status_checked_at=datetime('now','-5 days') WHERE id=?", (stale,))
    db.commit()

    rows = bs.list_jobs_for_status_recheck(stale_days=3, limit=10)
    ids = [r["id"] for r in rows]
    assert never in ids and stale in ids
    assert fresh not in ids and closed not in ids and filtered not in ids
    # 从未检查过的排最前，其次是最久没查的
    assert ids.index(never) < ids.index(stale)


def test_detect_job_status_with_fake_page():
    import boss_firefox

    scraper = boss_firefox.BossScraper(headless=True)
    scraper.page = _FakePage("职位已关闭")
    assert scraper.detect_job_status(SimpleNamespace(status=200)) == JOB_STATUS_CLOSED
    scraper.page = _FakePage("招聘中")
    assert scraper.detect_job_status(SimpleNamespace(status=200)) == JOB_STATUS_ACTIVE
    scraper.page = _FakePage("", "您访问的页面不存在-BOSS直聘")
    assert scraper.detect_job_status(SimpleNamespace(status=404)) == JOB_STATUS_GONE
    scraper.page = _FakePage("")
    assert scraper.detect_job_status(SimpleNamespace(status=200)) == ""


def test_apply_to_job_blocks_closed_job(fresh_db, monkeypatch):
    import boss_automation

    monkeypatch.setattr(boss_automation, "pause", lambda *a, **k: None)
    url = "https://www.zhipin.com/job_detail/closed.html"
    aid = bs.add_application({"title": "项目", "company": "A", "url": url, "description": "JD " * 20})

    auto = boss_automation.BossAutomation.__new__(boss_automation.BossAutomation)
    auto.page = _FakeGotoPage("职位已关闭")
    auto.check_page_safety = lambda: True
    auto._has_text = lambda *a, **k: False

    res = auto.apply_to_job(url)
    assert res["success"] is False
    assert res.get("closed") is True
    assert res["job_status"] == JOB_STATUS_CLOSED
    assert bs.get_application(aid)["job_status"] == JOB_STATUS_CLOSED


def _fake_auto(results):
    class _Auto:
        page = object()

        def fetch_detail(self, url):
            return results[url]

    return _Auto()


def test_recheck_job_status_writes_back_and_respects_daily_cap(fresh_db, monkeypatch):
    from web import target_jobs

    async def _run(fn, *a, **k):
        return fn(*a, **k)

    monkeypatch.setattr(target_jobs, "browser_session", _NullSession)
    monkeypatch.setattr(target_jobs.deps, "_run_pw", _run)

    urls = [f"https://www.zhipin.com/job_detail/r{i}.html" for i in range(3)]
    ids = [bs.add_application({"title": "项目", "company": "A", "url": u}) for u in urls]
    fake = {
        urls[0]: {"job_status": "closed"},
        urls[1]: {"job_status": "active"},
        urls[2]: {"job_status": "gone"},
    }
    auto = _fake_auto(fake)

    res = asyncio.run(target_jobs.recheck_job_status(limit=10, force=True, automation=auto))
    assert res["checked"] == 3
    assert res["closed"] == 1 and res["active"] == 1 and res["gone"] == 1
    assert bs.get_application(ids[0])["job_status"] == "closed"
    assert bs.get_application(ids[2])["job_status"] == "gone"
    assert int(bs.get_setting("status_recheck_count")) == 3

    # 每日上限：已用 29 条时只允许再回访 1 条，满 30 后直接跳过
    extra_url = "https://www.zhipin.com/job_detail/rextra.html"
    extra_id = bs.add_application({"title": "项目", "url": extra_url})
    fake[extra_url] = {"job_status": "active"}
    bs.set_setting("status_recheck_count", "29")
    bs.set_setting("status_recheck_day", datetime.now().strftime("%Y-%m-%d"))
    bs.set_setting("status_recheck_at", "2000-01-01 00:00:00")

    res2 = asyncio.run(target_jobs.recheck_job_status(limit=10, force=False, automation=auto))
    assert res2["checked"] == 1
    assert bs.get_application(extra_id)["job_status"] == "active"
    assert bs.get_setting("status_recheck_count") == "30"

    res3 = asyncio.run(target_jobs.recheck_job_status(limit=10, force=True, automation=auto))
    assert res3["skipped"] == "daily_cap" and res3["checked"] == 0


def test_recheck_stops_on_login_required(fresh_db, monkeypatch):
    from web import target_jobs

    async def _run(fn, *a, **k):
        return fn(*a, **k)

    monkeypatch.setattr(target_jobs, "browser_session", _NullSession)
    monkeypatch.setattr(target_jobs.deps, "_run_pw", _run)

    url = "https://www.zhipin.com/job_detail/login.html"
    aid = bs.add_application({"title": "项目", "url": url})
    auto = _fake_auto({url: {"login_required": True, "job_status": ""}})

    res = asyncio.run(target_jobs.recheck_job_status(limit=10, force=True, automation=auto))
    assert res["login_required"] is True and res["checked"] == 0
    assert "登录" in res["message"]
    # 登录失效不写岗位状态
    assert (bs.get_application(aid)["job_status"] or "") == ""


def test_scheduler_tick_appends_recheck_only_when_checked(fresh_db):
    from web import scheduler as web_scheduler

    async def _tick(recheck_fn):
        return await web_scheduler.scheduler_tick(now=datetime(2026, 12, 30, 9, 30), recheck_fn=recheck_fn)

    res = asyncio.run(_tick(lambda: {"checked": 2, "closed": 1}))
    assert any(r["type"] == "recheck_status" and r["result"]["checked"] == 2 for r in res)

    res2 = asyncio.run(_tick(lambda: {"checked": 0, "skipped": "too_soon"}))
    assert not any(r["type"] == "recheck_status" for r in res2)


def test_search_payload_exposes_job_status():
    from web.routers.jobs import _search_job_payload

    p = _search_job_payload(
        {},
        {"job_title": "项目", "job_url": "u", "job_status": "closed", "closed_at": "2026-12-31 10:00:00"},
    )
    assert p["job_status"] == "closed"
    assert p["closed_at"].startswith("2026-12-31")

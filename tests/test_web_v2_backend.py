"""V2 后端能力单测（T0–T7）：数据底座、附件解析、三层评分、画像差异、调度与投递闸门。

全部使用匿名样例文本与临时数据库，不触发真实采集、不调用大模型（LLM 由 monkeypatch 替换）。
"""

import asyncio
import io
import json
import sqlite3
from datetime import datetime

import pytest

import boss_state as bs
from core import matcher, profile, scheduler
from core.resume_files import AttachmentError, save_attachment, text_hash
from web.gate import verify_apply_gate


@pytest.fixture
def fresh_db(tmp_path):
    bs._local.conn = None
    old_path = bs.DB_PATH
    bs.DB_PATH = tmp_path / "v2_test.db"
    bs.init_db()
    yield bs.DB_PATH
    try:
        if getattr(bs._local, "conn", None) is not None:
            bs._local.conn.close()
    except Exception:
        pass
    bs._local.conn = None
    bs.DB_PATH = old_path


# ══════════════════════════════════════
# T0 数据与设置底座
# ══════════════════════════════════════


def test_schema_and_legacy_migration(tmp_path):
    legacy = tmp_path / "legacy.db"
    con = sqlite3.connect(str(legacy))
    con.executescript(
        """
        CREATE TABLE applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_title TEXT NOT NULL,
            company TEXT,
            salary TEXT,
            job_url TEXT UNIQUE NOT NULL,
            city TEXT,
            experience TEXT,
            education TEXT,
            hr_name TEXT,
            hr_title TEXT,
            description TEXT,
            status TEXT DEFAULT 'pending',
            greeting_text TEXT,
            greeting_sent_at TIMESTAMP,
            search_kw TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        INSERT INTO applications (job_title, company, job_url) VALUES ('样例岗位', '样例公司', 'https://example.com/legacy-1');
        """
    )
    con.commit()
    con.close()

    bs._local.conn = None
    old = bs.DB_PATH
    bs.DB_PATH = legacy
    try:
        bs.init_db()
        db = bs.get_db()
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"resumes", "target_roles", "role_profiles"} <= tables
        cols = {r[1] for r in db.execute("PRAGMA table_info(applications)")}
        assert {
            "match_score", "match_breakdown_json", "match_at", "resume_id",
            "force_applied", "force_reason", "target_role_id", "collected_at",
        } <= cols
        assert db.execute("SELECT COUNT(*) FROM applications").fetchone()[0] == 1
        assert bs.get_setting("apply_threshold") == "80"
        assert bs.get_setting("eval_cycle_default") == "weekly"
        assert bs.get_setting("collect_frequency_default") == "daily"
        assert bs.get_setting("collect_time_default") == "09:00"
        assert bs.get_setting("force_apply_enabled") == "true"
    finally:
        if getattr(bs._local, "conn", None) is not None:
            bs._local.conn.close()
        bs._local.conn = None
        bs.DB_PATH = old


# ══════════════════════════════════════
# T1 简历版本、附件解析与统计
# ══════════════════════════════════════


def _make_pdf(text: str = "Sample Resume Text") -> bytes:
    objs = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 144]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
    ]
    stream = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode()
    objs.append(b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream))
    objs.append(b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for idx, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (idx, body)
    xref_pos = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref_pos)
    return bytes(out)


def test_attachment_parse_pdf_docx_txt(fresh_db, monkeypatch, tmp_path):
    monkeypatch.setattr("core.resume_files.ATTACHMENT_DIR", tmp_path / ".boss_profile" / "resumes")
    monkeypatch.setattr("core.resume_files.ROOT", tmp_path)

    import docx

    doc = docx.Document()
    doc.add_paragraph("DOCX 样例简历文本，包含项目经历描述。")
    buf = io.BytesIO()
    doc.save(buf)

    saved_pdf = save_attachment("resume", "a.pdf", _make_pdf("PDF Sample Resume"))
    saved_docx = save_attachment("resume", "b.docx", buf.getvalue())
    saved_txt = save_attachment("jd", "c.txt", "TXT 样例职位描述文本，包含必备技能要求。".encode("utf-8"))
    for saved in (saved_pdf, saved_docx, saved_txt):
        assert saved["text"]
        assert saved["text_hash"] == text_hash(saved["text"])
        assert saved["file_path"].startswith(".boss_profile/resumes/")
        assert (tmp_path / saved["file_path"]).exists()
    assert "PDF Sample Resume" in saved_pdf["text"]
    assert "DOCX 样例简历文本" in saved_docx["text"]
    assert "TXT 样例职位描述文本" in saved_txt["text"]


def test_attachment_rejections(fresh_db):
    with pytest.raises(AttachmentError):
        save_attachment("resume", "resume.exe", b"MZ-binary")
    with pytest.raises(AttachmentError):
        save_attachment("resume", "resume.txt", b"")
    with pytest.raises(AttachmentError):
        save_attachment("resume", "big.txt", b"a" * (5 * 1024 * 1024 + 1))
    with pytest.raises(AttachmentError):
        save_attachment("resume", "bad.pdf", b"%PDF-broken")


def test_resume_crud_stats_and_binding(fresh_db, monkeypatch):
    parent_id = bs.create_resume({"name": "通用简历 A", "kind": "general", "text_content": "十年经验样例简历正文" * 3})
    bs.update_resume(parent_id, {"quality_score": 70.0, "text_hash": text_hash("old")})
    child_id = bs.create_resume(
        {
            "name": "通用简历 A · 优化版",
            "kind": "general",
            "text_content": "优化后的样例简历正文" * 3,
            "parent_resume_id": parent_id,
            "source_kind": "optimized",
            "quality_score": 82.0,
        }
    )
    stats = bs.resume_stats()
    assert stats["optimized_count"] == 1
    assert stats["avg_quality_delta"] == 12.0
    assert stats["avg_optimized_score"] == 82.0
    assert stats["high_match_ratio"] == 0.0

    aid = bs.add_application({"title": "样例岗位", "company": "样例公司", "url": "https://example.com/j1", "description": "x" * 40})
    bs.set_application_match(aid, 85.0, json.dumps({"dimensions": []}), "k1", parent_id)
    assert bs.resume_stats()["high_match_ratio"] == 1.0

    default = bs.set_default_resume(parent_id)
    assert default["is_default"] == 1
    assert bs.get_default_resume()["id"] == parent_id

    target_id = bs.create_target_role({"keyword": "样例方向", "city": "武汉", "resume_id": parent_id})
    with pytest.raises(ValueError):
        bs.delete_resume(parent_id)
    bs.set_target_resume(target_id, None)
    assert bs.delete_resume(parent_id) is True
    # 子版本保留
    assert bs.get_resume(child_id) is not None


# ══════════════════════════════════════
# T2 / T4 三层评分与加权口径
# ══════════════════════════════════════


def test_l2_breakdown_weighted_and_normalized(monkeypatch):
    fake = {
        "dimensions": {
            "keywords": {"score": 80, "hit": ["A"], "gap": ["B"], "suggestion": "补关键词"},
            "experience": {"score": 70, "hit": [], "gap": ["缺经历"], "suggestion": "前置项目"},
            "skills": {"score": 90, "hit": ["技能"], "gap": [], "suggestion": ""},
            "priority": {"score": 60, "hit": [], "gap": ["加分项"], "suggestion": "补量化"},
        },
        "summary": "匹配中等",
        "rewrite_example": "示例",
    }
    monkeypatch.setattr(matcher, "_llm_json", lambda *a, **k: fake)
    res = matcher.compute_match_breakdown("a" * 30, "b" * 30, "岗位", "公司")
    assert res["match_score"] == pytest.approx(0.3 * 80 + 0.3 * 70 + 0.25 * 90 + 0.15 * 60)
    assert [d["key"] for d in res["dimensions"]] == ["keywords", "experience", "skills", "priority"]
    assert [d["weight"] for d in res["dimensions"]] == [0.30, 0.30, 0.25, 0.15]
    assert res["dimensions"][0]["gap"] == ["B"]


def test_l1_quality_weighted(monkeypatch):
    fake = {
        "quality_score": 99,
        "dimensions": {
            "structure": {"score": 80, "comment": ""},
            "clarity": {"score": 80, "comment": ""},
            "quantification": {"score": 60, "comment": ""},
            "ats": {"score": 100, "comment": ""},
        },
        "ats": ["要点"],
        "rewrites": [],
        "quantified": [],
        "keywords": ["关键词"],
        "action_items": ["动作"],
        "summary": "结论",
        "optimized_text": "优化后的完整文本",
    }
    monkeypatch.setattr(matcher, "_llm_json", lambda *a, **k: fake)
    res = matcher.score_resume_quality("简历正文" * 10)
    assert res["quality_score"] == pytest.approx(80 * 0.25 + 80 * 0.25 + 60 * 0.25 + 100 * 0.25)
    assert res["optimized_text"] == "优化后的完整文本"


# ══════════════════════════════════════
# T3 / T7 画像快照与差异
# ══════════════════════════════════════


def test_build_snapshot_and_markdown(monkeypatch):
    jobs = [
        {"description": "Python FastAPI", "job_title": "后端", "salary": "20-30K", "experience": "3-5年", "education": "本科"},
        {"description": "Python SQL", "job_title": "后端", "salary": "25-35K", "experience": "3-5年", "education": "本科"},
    ]
    freq = [("python", 2), ("fastapi", 1), ("sql", 1)]
    monkeypatch.setattr(
        profile, "analyze_market",
        lambda *a, **k: (jobs, [], [], [], [], freq, {"python": "语言", "fastapi": "框架", "sql": "数据库"}),
    )
    snap = profile.build_snapshot({"keyword": "后端", "city": "武汉", "eval_cycle": "weekly"})
    skills = json.loads(snap["skills_json"])
    assert snap["sample_size"] == 2
    assert snap["low_sample"] is True
    assert [s["skill"] for s in skills] == ["python"]  # count>=2 去噪
    assert skills[0]["prevalence"] == 1.0
    salary = json.loads(snap["salary_band_json"])
    assert salary["lo_med"] == 22.5 and salary["hi_med"] == 32.5

    md = profile.render_report_markdown({"keyword": "后端", "city": "武汉", "sample_size": 2, **snap}, None)
    assert "TOP 技能覆盖率" in md and "样本偏少" in md


def test_diff_profiles_structure():
    prev = {
        "id": 1, "sample_size": 10,
        "skills_json": json.dumps([{"skill": "python", "prevalence": 0.9}, {"skill": "oldtool", "prevalence": 0.3}]),
        "salary_band_json": json.dumps({"lo_med": 20, "hi_med": 30}),
        "exp_dist_json": json.dumps([{"label": "3-5年", "ratio": 0.5}]),
        "edu_dist_json": "[]",
    }
    curr = {
        "id": 2, "sample_size": 12,
        "skills_json": json.dumps([{"skill": "python", "prevalence": 0.5}, {"skill": "rag", "prevalence": 0.4}, {"skill": "agent", "prevalence": 0.3}]),
        "salary_band_json": json.dumps({"lo_med": 23, "hi_med": 34}),
        "exp_dist_json": json.dumps([{"label": "3-5年", "ratio": 0.8}]),
        "edu_dist_json": "[]",
    }
    diff = profile.diff_profiles(prev, curr)
    assert {s["skill"] for s in diff["added_skills"]} == {"rag", "agent"}
    assert {s["skill"] for s in diff["removed_skills"]} == {"oldtool"}
    assert diff["prevalence_changes"][0]["skill"] == "python"
    assert diff["salary_shift"]["delta_lo"] == 3 and diff["salary_shift"]["delta_hi"] == 4
    assert diff["exp_changes"][0]["label"] == "3-5年"
    assert diff["significant"] is True


# ══════════════════════════════════════
# T6 调度时间判定
# ══════════════════════════════════════


def test_scheduler_window_states():
    role = {
        "collect_enabled": 1, "status": "active", "collect_frequency": "daily",
        "collect_time": "09:00", "created_at": "2026-12-30 08:00:00", "last_collect_at": None,
    }
    assert scheduler.is_collect_due(role, datetime(2026, 12, 30, 8, 30)) is False
    assert scheduler.is_collect_due(role, datetime(2026, 12, 30, 9, 30)) is True
    # 超过宽限期 → 视为停机错过，不补跑
    assert scheduler.is_collect_due(role, datetime(2026, 12, 30, 11, 0)) is False
    assert scheduler.collect_state(role, datetime(2026, 12, 30, 11, 0))[0] == "missed"
    # 停用即撤回授权
    assert scheduler.collect_state({**role, "collect_enabled": 0}, datetime(2026, 12, 30, 9, 30))[0] == "disabled"

    # 创建时刻晚于当天窗口 → 首次窗口顺延到次日
    late = {**role, "created_at": "2026-12-30 10:00:00"}
    assert scheduler.is_collect_due(late, datetime(2026, 12, 30, 23, 0)) is False
    assert scheduler.next_collect_at(late, datetime(2026, 12, 30, 10, 30)) == datetime(2026, 12, 31, 9, 0)

    # 已执行后按周期顺延
    done = {**role, "last_collect_at": "2026-12-30 09:05:00"}
    assert scheduler.is_collect_due(done, datetime(2026, 12, 30, 18, 0)) is False
    assert scheduler.is_collect_due(done, datetime(2026, 12, 31, 9, 10)) is True

    weekly = {"status": "active", "eval_cycle": "weekly", "created_at": "2026-12-01 08:00:00", "last_eval_at": "2026-12-01 09:10:00"}
    assert scheduler.is_eval_due(weekly, datetime(2026, 12, 7, 9, 0)) is False
    assert scheduler.is_eval_due(weekly, datetime(2026, 12, 8, 9, 30)) is True


def test_scheduler_tick_due_skip_and_missed(fresh_db):
    from web import scheduler as web_scheduler

    role_id = bs.create_target_role({"keyword": "样例方向", "city": "武汉", "collect_enabled": True, "eval_cycle": "monthly"})
    db = bs.get_db()
    db.execute("UPDATE target_roles SET created_at=? WHERE id=?", ("2026-12-30 08:00:00", role_id))
    db.commit()

    calls = []

    def fake_collect(role):
        calls.append(role["id"])
        return {"skipped": "", "saved": 1, "scored": 1}

    # 到期窗口内 → 触发采集并推进 last_collect_at
    res = asyncio.run(web_scheduler.scheduler_tick(now=datetime(2026, 12, 30, 9, 30), collect_fn=fake_collect))
    assert calls == [role_id]
    assert any(r["type"] == "collect" and r.get("result", {}).get("saved") == 1 for r in res)
    assert bs.get_target_role(role_id)["last_collect_at"].startswith("2026-12-30 09:30")

    # 同一窗口不重复触发
    res2 = asyncio.run(web_scheduler.scheduler_tick(now=datetime(2026, 12, 30, 9, 40), collect_fn=fake_collect))
    assert calls == [role_id]
    assert res2 == []

    # 停机错过：次日窗口已过宽限期 → 跳过并推进，不调用采集
    db.execute("UPDATE target_roles SET last_collect_at=? WHERE id=?", ("2026-12-30 09:30:00", role_id))
    db.commit()
    res3 = asyncio.run(web_scheduler.scheduler_tick(now=datetime(2026, 12, 31, 15, 0), collect_fn=fake_collect))
    assert calls == [role_id]
    assert any(r.get("skipped") == "missed_window" for r in res3)
    assert bs.get_target_role(role_id)["last_collect_at"].startswith("2025-12-31") is False
    assert bs.get_target_role(role_id)["last_collect_at"].startswith("2026-12-31 15:00")

    # 未启用的目标不触发采集
    off_id = bs.create_target_role({"keyword": "未启用方向", "collect_enabled": False})
    db.execute("UPDATE target_roles SET created_at=? WHERE id=?", ("2026-12-30 08:00:00", off_id))
    db.commit()
    asyncio.run(web_scheduler.scheduler_tick(now=datetime(2026, 12, 30, 9, 30), collect_fn=fake_collect))
    assert off_id not in calls


# ══════════════════════════════════════
# T5 服务端投递闸门
# ══════════════════════════════════════


def _add_scored_job(url: str, score, target_role_id=None, breakdown=None):
    aid = bs.add_application({"title": "样例岗位", "company": "样例公司", "url": url, "description": "JD " * 20})
    if score is not None:
        bs.set_application_match(
            aid, score,
            json.dumps(breakdown or {"dimensions": [{"label": "必备技能覆盖", "gap": ["K8s"]}]}, ensure_ascii=False),
            "k", 1, target_role_id=target_role_id,
        )
    return aid


def test_gate_blocks_unscored_and_low_score(fresh_db):
    from fastapi import HTTPException

    _add_scored_job("https://example.com/ok", 82.0)
    _add_scored_job("https://example.com/low", 61.0)
    _add_scored_job("https://example.com/new", None)

    ok = verify_apply_gate("https://example.com/ok")
    assert ok["forced"] is False and ok["threshold"] == 80

    with pytest.raises(HTTPException) as ei:
        verify_apply_gate("https://example.com/low")
    assert ei.value.status_code == 409
    assert ei.value.detail["code"] == "below_threshold"
    assert ei.value.detail["score"] == 61.0 and ei.value.detail["gaps"]

    with pytest.raises(HTTPException) as ei:
        verify_apply_gate("https://example.com/new")
    assert ei.value.detail["code"] == "not_evaluated"

    # 目标级门槛覆盖：目标门槛 60 → 61 分放行
    target_id = bs.create_target_role({"keyword": "样例方向", "threshold_override": 60})
    _add_scored_job("https://example.com/low2", 61.0, target_role_id=target_id)
    assert verify_apply_gate("https://example.com/low2")["threshold"] == 60


def test_gate_force_rules(fresh_db):
    from fastapi import HTTPException

    _add_scored_job("https://example.com/low", 61.0)

    # 强制投递必须填原因
    with pytest.raises(HTTPException) as ei:
        verify_apply_gate("https://example.com/low", force=True, force_reason="  ")
    assert ei.value.detail["code"] == "force_reason_required"

    # 开关开启：带原因放行并标记 forced
    res = verify_apply_gate("https://example.com/low", force=True, force_reason="方向非常契合")
    assert res["forced"] is True and res["force_reason"] == "方向非常契合"

    # 开关关闭：即使带原因也拒绝
    bs.set_setting("force_apply_enabled", "false")
    with pytest.raises(HTTPException) as ei:
        verify_apply_gate("https://example.com/low", force=True, force_reason="方向非常契合")
    assert ei.value.status_code == 403
    assert ei.value.detail["code"] == "force_disabled"


def test_apply_batch_gate_split_and_force_trace(fresh_db, monkeypatch):
    from web import deps
    from web.routers import apply as apply_router

    _add_scored_job("https://example.com/a", 88.0)
    _add_scored_job("https://example.com/b", 55.0)

    class _DummyAutomation:
        async def _noop(self):
            return None

    async def fake_run_pw(fn, *args, **kwargs):
        return fn(*args, **kwargs)

    applied_batches = []

    class _DummyAuto:
        def apply_batch(self, urls, greeting=None):
            applied_batches.append(list(urls))
            return [{"success": True, "job_url": u} for u in urls]

    class _DummySession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    monkeypatch.setattr(deps, "automation", _DummyAuto())
    monkeypatch.setattr(apply_router, "_run_pw", fake_run_pw)
    monkeypatch.setattr(apply_router, "browser_session", lambda *a, **k: _DummySession())

    req = apply_router.ApplyBatchRequest(job_urls=["https://example.com/a", "https://example.com/b"])
    res = asyncio.run(apply_router.apply_batch(req))
    assert applied_batches == [["https://example.com/a"]]
    assert res["passed_count"] == 1
    assert len(res["skipped"]) == 1 and res["skipped"][0]["code"] == "below_threshold"

    # 强制批量：带原因全部放行，并在投递成功后留痕
    req_force = apply_router.ApplyBatchRequest(
        job_urls=["https://example.com/a", "https://example.com/b"], force=True, force_reason="内推渠道"
    )
    res2 = asyncio.run(apply_router.apply_batch(req_force))
    assert applied_batches[-1] == ["https://example.com/a", "https://example.com/b"]
    assert res2["forced"] is True
    b_row = bs.get_application_by_url("https://example.com/b")
    assert b_row["force_applied"] == 1 and b_row["force_reason"] == "内推渠道"
    a_row = bs.get_application_by_url("https://example.com/a")
    assert a_row["force_applied"] == 1  # 强制批次下同样留痕

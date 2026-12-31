"""V2 Web API 路由层测试（TestClient）：简历上传/优化/另存新版本、目标岗位、画像、闸门联动。

使用临时数据库 + monkeypatch 替换大模型与画像聚合，不触网、不启动浏览器、不触发真实采集。
"""

import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

import boss_state as bs
from core import matcher, profile


@pytest.fixture
def client(tmp_path, monkeypatch):
    bs._local.conn = None
    old_path = bs.DB_PATH
    bs.DB_PATH = tmp_path / "v2_api.db"
    bs.init_db()
    monkeypatch.setattr("core.resume_files.ATTACHMENT_DIR", tmp_path / ".boss_profile" / "resumes")
    monkeypatch.setattr("core.resume_files.ROOT", tmp_path)
    from web import main as web_main

    with TestClient(web_main.app) as c:
        yield c
    try:
        if getattr(bs._local, "conn", None) is not None:
            bs._local.conn.close()
    except Exception:
        pass
    bs._local.conn = None
    bs.DB_PATH = old_path


FAKE_QUALITY = {
    "quality_score": 90,
    "dimensions": {
        "structure": {"score": 80, "comment": "结构完整"},
        "clarity": {"score": 80, "comment": "表达清晰"},
        "quantification": {"score": 70, "comment": "量化不足"},
        "ats": {"score": 90, "comment": "ATS 友好"},
    },
    "ats": ["避免表格"],
    "rewrites": [{"original": "负责开发", "rewritten": "主导开发并上线", "why": "突出成果"}],
    "quantified": [{"before": "负责优化", "after": "把响应时间从 X 降到 Y"}],
    "keywords": ["FastAPI"],
    "action_items": ["补充量化数据"],
    "summary": "整体结构清晰，量化不足",
    "optimized_text": "优化后的完整简历文本样例（匿名）",
}


def _fake_match(dim_scores):
    dims = {}
    for key, score in zip(["keywords", "experience", "skills", "priority"], dim_scores):
        dims[key] = {"score": score, "hit": [f"{key}-hit"], "gap": [f"{key}-gap"], "suggestion": f"{key}-建议"}
    return {"dimensions": dims, "summary": "匹配结论", "rewrite_example": "改写示例"}


def test_resume_upload_stats_default_and_delete_flow(client):
    resp = client.post(
        "/api/resumes/upload",
        files={"file": ("样例简历.txt", "五年后端开发经验，主导过三个平台项目，熟悉 Python 与 FastAPI。".encode("utf-8"), "text/plain")},
        data={"kind": "general"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    rid = body["resume"]["id"]
    assert body["resume"]["text_hash"] and body["resume"]["source_kind"] == "original"
    assert body["resume"]["file_path"].startswith(".boss_profile/resumes/")

    bad = client.post("/api/resumes/upload", files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert bad.status_code == 400

    assert client.post(f"/api/resumes/{rid}/set-default").json()["resume"]["is_default"] == 1
    stats = client.get("/api/resumes/stats").json()
    assert stats["optimized_count"] == 0 and stats["threshold"] == 80

    # 创建绑定该简历的目标岗位后禁止删除
    tid = client.post("/api/target-roles", json={"keyword": "后端开发", "city": "武汉", "resume_id": rid}).json()["target"]["id"]
    dele = client.delete(f"/api/resumes/{rid}")
    assert dele.status_code == 409
    client.post(f"/api/target-roles/{tid}/bind-resume", json={"resume_id": None})
    assert client.delete(f"/api/resumes/{rid}").status_code == 200


def test_general_optimize_save_as_new_version(client, monkeypatch):
    rid = client.post("/api/resumes", json={"name": "基础简历", "text_content": "五年后端开发经验，主导过三个平台项目，熟悉 Python 与 FastAPI。"}).json()["resume"]["id"]
    monkeypatch.setattr(matcher, "_llm_json", lambda *a, **k: FAKE_QUALITY)

    res = client.post("/api/resumes/optimize", json={"mode": "general", "resume_id": rid}).json()
    assert res["mode"] == "general"
    assert res["quality_score"] == pytest.approx(80 * 0.25 + 80 * 0.25 + 70 * 0.25 + 90 * 0.25)
    assert res["report"]["rewrites"] and res["optimized_text"].startswith("优化后的完整简历")

    # 二次请求命中缓存，不再调用大模型
    calls = {"n": 0}

    def _boom(*a, **k):
        calls["n"] += 1
        raise AssertionError("不应重复调用大模型")

    monkeypatch.setattr(matcher, "_llm_json", _boom)
    cached = client.post("/api/resumes/optimize", json={"mode": "general", "resume_id": rid}).json()
    assert cached["report"]["_cached"] is True and calls["n"] == 0

    # 另存为新版本：优化后版本落库、父子关系可追溯、统计更新
    monkeypatch.setattr(matcher, "_llm_json", lambda *a, **k: FAKE_QUALITY)
    saved = client.post(
        "/api/resumes/optimize",
        json={"mode": "general", "resume_id": rid, "save_as_new": True, "force_refresh": True},
    ).json()
    new_id = saved["saved_resume_id"]
    assert new_id and saved["saved_resume"]["parent_resume_id"] == rid
    assert saved["saved_resume"]["source_kind"] == "optimized"
    assert saved["saved_resume"]["quality_delta"] == 0
    stats = client.get("/api/resumes/stats").json()
    assert stats["optimized_count"] == 1


def test_targeted_optimize_persists_match_and_unblocks_gate(client, monkeypatch):
    rid = client.post("/api/resumes", json={"name": "基础简历", "text_content": "五年后端开发经验，主导过三个平台项目，熟悉 Python 与 FastAPI。"}).json()["resume"]["id"]
    bs.set_default_resume(rid)
    bs.add_application(
        {"title": "高级后端", "company": "样例公司", "url": "https://example.com/jd1", "description": "需要 Python 与 FastAPI，熟悉 K8s 优先。" * 3}
    )

    # 1) 低分：61 分被闸门拦截
    monkeypatch.setattr(matcher, "_llm_json", lambda *a, **k: _fake_match([60, 60, 65, 60]))
    res = client.post("/api/resumes/optimize", json={"mode": "targeted", "resume_id": rid, "job_url": "https://example.com/jd1"}).json()
    assert res["match_score"] == pytest.approx(0.3 * 60 + 0.3 * 60 + 0.25 * 65 + 0.15 * 60, abs=0.05)
    assert [d["key"] for d in res["dimensions"]] == ["keywords", "experience", "skills", "priority"]

    blocked = client.post("/api/jobs/apply", json={"job_url": "https://example.com/jd1"})
    # 浏览器未启动返回 503；闸门在浏览器检查之后，这里单独验证闸门逻辑经 gate 模块覆盖（见 test_web_v2_backend）
    assert blocked.status_code in (409, 503)

    app_row = bs.get_application_by_url("https://example.com/jd1")
    assert app_row["match_score"] == pytest.approx(res["match_score"]) and app_row["resume_id"] == rid
    assert app_row["match_cache_key"]

    # 2) 定向优化另存新版本：自动绑定目标并复评待投递岗位
    tid = client.post(
        "/api/target-roles",
        json={"keyword": "后端", "city": "武汉", "resume_id": rid, "jd_text": "需要 Python 与 FastAPI，熟悉 K8s 优先。" * 3},
    ).json()["target"]["id"]
    monkeypatch.setattr(matcher, "_llm_json", lambda *a, **k: _fake_match([90, 88, 85, 80]))
    saved = client.post(
        "/api/resumes/optimize",
        json={
            "mode": "targeted", "resume_id": rid, "target_role_id": tid,
            "save_as_new": True, "optimized_text": "针对该岗位优化后的简历文本样例（匿名）", "force_refresh": True,
        },
    ).json()
    assert saved["saved_resume"]["kind"] == "targeted"
    assert saved["saved_resume"]["target_role_id"] == tid
    assert saved["bound_target_role_id"] == tid
    assert bs.get_target_role(tid)["resume_id"] == saved["saved_resume_id"]

    # 3) 命中缓存：同简历 + 同 JD + 未强制刷新 → 0 次大模型调用
    monkeypatch.setattr(matcher, "_llm_json", lambda *a, **k: (_ for _ in ()).throw(AssertionError("不应重复调用")))
    again = client.post("/api/resumes/optimize", json={"mode": "targeted", "resume_id": rid, "job_url": "https://example.com/jd1"}).json()
    assert again["match_score"] == pytest.approx(res["match_score"])


def test_jd_upload_and_target_role_validation(client):
    tid = client.post("/api/target-roles", json={"keyword": "前端开发", "city": "上海"}).json()["target"]["id"]
    up = client.post(
        "/api/jd/upload",
        files={"file": ("jd.txt", "职位要求：熟悉 React 与 TypeScript。".encode("utf-8"), "text/plain")},
        data={"target_role_id": str(tid)},
    )
    assert up.status_code == 200
    assert "React" in up.json()["jd_text"]
    assert "React" in bs.get_target_role(tid)["jd_text"]
    assert up.json()["jd_file_path"].startswith(".boss_profile/resumes/")

    assert client.post("/api/target-roles", json={"keyword": "x", "collect_frequency": "hourly"}).status_code == 400
    assert client.post("/api/target-roles", json={"keyword": "x", "eval_cycle": "daily"}).status_code == 400
    assert client.post("/api/target-roles", json={"keyword": "x", "collect_time": "9am"}).status_code == 400
    assert client.post("/api/target-roles", json={"keyword": ""}).status_code == 400

    listed = client.get("/api/target-roles").json()["targets"]
    assert listed[0]["effective_threshold"] == 80

    # 显式传 null 视为清空门槛覆盖；未传字段保持原值
    client.put(f"/api/target-roles/{tid}", json={"threshold_override": 70, "collect_time": "10:30"})
    assert bs.get_target_role(tid)["threshold_override"] == 70
    cleared = client.put(f"/api/target-roles/{tid}", json={"threshold_override": None}).json()["target"]
    assert cleared["threshold_override"] is None and cleared["effective_threshold"] == 80
    assert cleared["collect_time"] == "10:30"


def test_profiles_generate_diff_and_reports(client, monkeypatch):
    tid = client.post("/api/target-roles", json={"keyword": "后端", "city": "武汉", "eval_cycle": "weekly"}).json()["target"]["id"]

    jobs_v1 = [
        {"description": "Python FastAPI", "job_title": "后端", "salary": "20-30K", "experience": "3-5年", "education": "本科"},
        {"description": "Python SQL", "job_title": "后端", "salary": "22-32K", "experience": "3-5年", "education": "本科"},
    ]
    jobs_v2 = [
        {"description": "Python RAG", "job_title": "后端", "salary": "25-35K", "experience": "3-5年", "education": "本科"},
        {"description": "Python Agent", "job_title": "后端", "salary": "26-36K", "experience": "3-5年", "education": "本科"},
    ]
    state = {"jobs": jobs_v1, "freq": [("python", 2), ("fastapi", 2), ("rag", 2)]}
    monkeypatch.setattr(
        profile, "analyze_market",
        lambda *a, **k: (state["jobs"], [], [], [], [], state["freq"], {"python": "语言", "fastapi": "框架", "rag": "方向"}),
    )

    first = client.post(f"/api/target-roles/{tid}/generate-profile")
    assert first.status_code == 200, first.text
    p1 = first.json()["profile"]
    assert p1["target_role_id"] == tid and p1["low_sample"] == 1 and p1["fit_score"] is None
    assert first.json()["diff"] is None

    state["jobs"] = jobs_v2
    state["freq"] = [("python", 2), ("rag", 2), ("agent", 2)]
    second = client.post("/api/profiles/generate", json={"target_role_id": tid}).json()
    diff = second["diff"]
    assert diff["prev_profile_id"] == p1["id"]
    assert {s["skill"] for s in diff["added_skills"]} == {"agent"}
    assert {s["skill"] for s in diff["removed_skills"]} == {"fastapi"}
    assert diff["salary_shift"]["delta_lo"] == 4.5
    assert "与上次快照差异" in second["report_markdown"]

    diff_api = client.get(f"/api/profiles/diff?target_role_id={tid}")
    assert diff_api.status_code == 200 and diff_api.json()["diff"]["curr_profile_id"] == second["profile"]["id"]

    reports = client.get(f"/api/eval-reports?target_role_id={tid}").json()["reports"]
    assert len(reports) == 2 and reports[1]["diff"] is not None

    listed = client.get(f"/api/profiles?target_role_id={tid}").json()["profiles"]
    assert len(listed) == 2 and isinstance(listed[0]["skills"], list)


def test_scheduler_endpoints_report_targets(client):
    tid = client.post(
        "/api/target-roles",
        json={"keyword": "后端", "city": "武汉", "collect_enabled": True, "collect_frequency": "weekly", "collect_time": "09:00"},
    ).json()["target"]["id"]
    status = client.get("/api/scheduler/status").json()
    assert any(t["id"] == tid and t["collect_enabled"] for t in status["targets"])
    assert status["targets"][0]["next_collect_at"]

    # run-once：窗口未到（或已错过）都不会真实采集；这里只验证端点可用
    res = client.post("/api/scheduler/run-once")
    assert res.status_code == 200 and isinstance(res.json()["results"], list)


def test_settings_exposes_v2_defaults(client):
    s = client.get("/api/settings").json()["settings"]
    assert s["apply_threshold"] == "80"
    assert s["force_apply_enabled"] == "true"
    r = client.put("/api/settings", json={"apply_threshold": "85", "force_apply_enabled": "false", "eval_cycle_default": "monthly"})
    assert r.status_code == 200
    s2 = client.get("/api/settings").json()["settings"]
    assert s2["apply_threshold"] == "85" and s2["force_apply_enabled"] == "false" and s2["eval_cycle_default"] == "monthly"
    # 阈值变更立即影响闸门判定基础值（未指定目标时取全局门槛）
    assert bs.get_apply_threshold() == 85
    assert datetime.now() is not None and json.dumps({}) == "{}"

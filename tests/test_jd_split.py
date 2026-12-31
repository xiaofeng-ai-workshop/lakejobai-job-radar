"""JD 拆分入库回归：正文清洗/停词、技能标签归一、fetch_detail 选择器与兜底、库迁移往返、消费层。

全部使用临时库与假页面，不触网、不启动浏览器、不触发真实采集。
"""

import json

import pytest

import boss_state as bs
from core import analyze as analyze_mod
from core import jd_text, matcher
from web import target_jobs


@pytest.fixture
def db(tmp_path, monkeypatch):
    bs._local.conn = None
    old_path = bs.DB_PATH
    bs.DB_PATH = tmp_path / "jd_split.db"
    bs.init_db()
    yield tmp_path
    try:
        if getattr(bs._local, "conn", None) is not None:
            bs._local.conn.close()
    except Exception:
        pass
    bs._local.conn = None
    bs.DB_PATH = old_path


# ── 纯函数：正文清洗与停词 ──


def test_clean_jd_text_cuts_tail_and_headings():
    raw = "\n".join(
        [
            "职位描述",
            "岗位职责：",
            "1. 负责 Python 后端服务开发；",
            "2. 熟悉 FastAPI、K8s；需要配合公司介绍类内容策划",
            "任职要求：",
            "3. 三年以上经验。",
            "公司介绍",
            "某某科技有限公司成立于 2010 年……",
            "工作地址",
            "北京市朝阳区某某大厦",
            "相似职位",
            "推荐岗位：Java 开发",
        ]
    )
    out = jd_text.clean_jd_text(raw)
    assert "负责 Python 后端服务开发" in out
    assert "需要配合公司介绍类内容策划" in out  # 正文中间提到停词不截断
    assert "三年以上经验" in out
    assert "职位描述" not in out  # 页面区块标题丢弃
    assert "岗位职责：" in out and "任职要求：" in out  # 正文小节标题保留
    for tail in ("某某科技", "北京市朝阳区", "推荐岗位", "相似职位"):
        assert tail not in out


def test_clean_jd_text_block_without_heading_keeps_body():
    out = jd_text.clean_jd_text("负责服务端开发与部署。\n熟悉 Python。\n招聘者\n张先生")
    assert out == "负责服务端开发与部署。\n熟悉 Python。"


def test_extract_jd_from_lines_fallback():
    lines = [
        "高级后端工程师 20-30K",
        "职位描述",
        "负责订单系统后端开发，熟悉 Python 与 FastAPI。",
        "任职要求",
        "三年以上服务端经验。",
        "BOSS 安全提示",
        "请勿向招聘者支付任何费用",
    ]
    out = jd_text.extract_jd_from_lines(lines)
    assert "订单系统后端开发" in out
    assert "三年以上服务端经验" in out
    assert "BOSS 安全提示" not in out


# ── 纯函数：技能标签 ──


def test_normalize_keywords_filters_and_dedupes():
    kws = jd_text.normalize_keywords(
        ["Python", " python ", "", "FastAPI", "x" * 30, "公司介绍", "K8s", "• Docker"]
    )
    assert kws == ["Python", "FastAPI", "K8s", "Docker"]


def test_keywords_json_roundtrip():
    raw = jd_text.keywords_json(["Python", "FastAPI", "Python"])
    assert raw == json.dumps(["Python", "FastAPI"], ensure_ascii=False)
    assert jd_text.parse_keywords(raw) == ["Python", "FastAPI"]
    assert jd_text.parse_keywords("") == []
    assert jd_text.parse_keywords("not-json") == ["not-json"]


def test_finalize_keywords_tags_first_then_dictionary_fallback():
    jd = "要求熟悉 Python 与 FastAPI，了解 Kubernetes 与 Docker，有 Agent 经验优先。"
    assert jd_text.finalize_keywords(["Go", "Python"], jd) == ["Go", "Python"]
    fallback = jd_text.finalize_keywords([], jd)
    assert "Python" in fallback and "FastAPI" in fallback
    assert "Go" not in fallback


# ── fetch_detail：选择器优先、行规则兜底 ──


class _FakePage:
    def __init__(self, jd_info, body_text):
        self._jd_info = jd_info
        self._body_text = body_text

    def goto(self, url, wait_until=None, timeout=None):
        return None

    def evaluate(self, script):
        if "jdText" in script:
            return self._jd_info
        return {"hrName": "王女士", "hrTitle": "HR", "hrActive": "今日活跃"}

    def inner_text(self, selector):
        return self._body_text


def _fake_scraper(page):
    import boss_firefox

    sc = object.__new__(boss_firefox.BossScraper)
    sc.page = page
    return sc, boss_firefox


def test_fetch_detail_prefers_block_and_tags(monkeypatch):
    page = _FakePage(
        {
            "jdText": "岗位职责：\n负责后端服务开发，熟悉 Python。\n公司介绍\n不该出现的公司简介",
            "tags": ["Python", " FastAPI ", "Python"],
        },
        "职位描述\n页面兜底正文不应被采用\n公司介绍\n不该出现的公司简介",
    )
    sc, mod = _fake_scraper(page)
    monkeypatch.setattr(mod, "pause", lambda *a, **k: None)

    res = sc.fetch_detail("https://www.zhipin.com/job_detail/demo.html")

    assert res["jd_text"] == "岗位职责：\n负责后端服务开发，熟悉 Python。"
    assert res["description"] == res["jd_text"]
    assert res["jd_keywords"] == ["Python", "FastAPI"]
    assert "不该出现" not in res["jd_text"]
    assert res["hr_name"] == "王女士"


def test_fetch_detail_falls_back_to_lines_and_dictionary(monkeypatch):
    body = "\n".join(
        [
            "高级后端工程师",
            "职位描述",
            "负责订单系统后端开发，熟悉 Python 与 FastAPI。",
            "公司介绍",
            "某某公司简介，不该出现",
            "招聘者",
            "王女士",
        ]
    )
    page = _FakePage({"jdText": "", "tags": []}, body)
    sc, mod = _fake_scraper(page)
    monkeypatch.setattr(mod, "pause", lambda *a, **k: None)

    res = sc.fetch_detail("https://www.zhipin.com/job_detail/demo2.html")

    assert "订单系统后端开发" in res["jd_text"]
    assert "某某公司简介" not in res["jd_text"]
    assert "Python" in res["jd_keywords"] and "FastAPI" in res["jd_keywords"]


# ── boss_state：迁移 + 写入/刷新 ──


def test_application_jd_keywords_roundtrip_and_no_empty_overwrite(db):
    aid = bs.add_application(
        {
            "title": "后端开发",
            "company": "示例公司",
            "url": "https://example.com/j1",
            "description": "负责后端开发与部署。",
            "jd_keywords": ["Python", "FastAPI"],
        }
    )
    app = bs.get_application(aid)
    assert app["jd_keywords"] == json.dumps(["Python", "FastAPI"], ensure_ascii=False)

    # 空关键词不覆盖旧值
    bs.update_application_from_job(aid, {"description": "负责后端开发与部署。", "jd_keywords": []})
    assert bs.get_application(aid)["jd_keywords"] == json.dumps(["Python", "FastAPI"], ensure_ascii=False)

    # 新关键词覆盖
    bs.update_application_from_job(aid, {"jd_keywords": ["Go"]})
    assert bs.get_application(aid)["jd_keywords"] == json.dumps(["Go"], ensure_ascii=False)


# ── 消费层：L2 提示词 + 缓存键 ──


def test_score_application_passes_keywords_and_hashes_them(db, monkeypatch):
    rid = bs.create_resume(
        {
            "name": "通用简历",
            "kind": "general",
            "text_content": "五年 Python 后端开发经验，熟悉 FastAPI 与 Kubernetes 平台建设。",
            "text_hash": "h-resume",
            "source_kind": "original",
        }
    )
    aid = bs.add_application(
        {
            "title": "后端开发工程师",
            "company": "示例公司",
            "url": "https://example.com/j2",
            "description": "岗位职责：负责 Python 与 FastAPI 服务开发，熟悉 K8s 优先。",
            "jd_keywords": ["Python", "FastAPI"],
        }
    )
    prompts = []

    def fake_llm(prompt, system_prompt, temperature=0.4):
        prompts.append(prompt)
        dims = {
            k: {"score": s, "hit": ["h"], "gap": ["g"], "suggestion": "建议"}
            for k, s in zip(["keywords", "experience", "skills", "priority"], [90, 80, 70, 60])
        }
        return {"dimensions": dims, "summary": "匹配结论", "rewrite_example": "改写示例"}

    monkeypatch.setattr(matcher, "_llm_json", fake_llm)

    res = target_jobs.score_application(bs.get_application(aid), bs.get_resume(rid))
    assert not res.get("skipped")
    assert "技能标签: Python、FastAPI" in prompts[0]

    app = bs.get_application(aid)
    expect_key = matcher.match_cache_key(
        "https://example.com/j2", rid, "h-resume", matcher.jd_hash(app["description"], ["Python", "FastAPI"])
    )
    assert app["match_cache_key"] == expect_key
    # 关键词变化 → 指纹变化（缓存失效）
    assert matcher.jd_hash(app["description"], ["Go"]) != matcher.jd_hash(app["description"], ["Python", "FastAPI"])


# ── 消费层：画像词频合并 jd_keywords ──


def test_analyze_market_merges_jd_keywords(monkeypatch):
    jobs = [
        {
            "job_title": "后端开发工程师",
            "company": "甲公司",
            "description": "负责后端服务开发，要求三年以上经验，熟悉常见框架与数据库设计，能独立排查线上问题。",
            "search_kw": "后端开发",
            "jd_keywords": json.dumps(["Rust", "企业内部技术项目管理"], ensure_ascii=False),
            "salary": "20-30K",
            "experience": "3-5年",
            "education": "本科",
        },
        {
            "job_title": "后端开发工程师",
            "company": "乙公司",
            "description": "负责服务端接口开发，熟悉 Python 开发与部署，具备良好的工程化与协作意识，能承担模块设计。",
            "search_kw": "后端开发",
            "jd_keywords": json.dumps(["Python", "Rust"], ensure_ascii=False),
            "salary": "25-35K",
            "experience": "3-5年",
            "education": "本科",
        },
    ]
    monkeypatch.setattr(analyze_mod, "fetch_jobs_with_jd", lambda *a, **k: list(jobs))

    _, _, _, _, non_tech, skills, cats = analyze_mod.analyze_market(50, kws=["后端开发"], tech_only=True)
    assert non_tech == []
    freq = dict(skills)
    assert freq.get("Rust") == 2  # 标签补进词频，跨岗位累计（规范写法）
    assert freq.get("Python") == 1  # 正文与标签重复时只计一次
    assert freq.get("企业内部技术项目管理") == 1  # 词典外的真实需求标签保留
    assert cats.get("Rust") == "技术-开发"  # 扩词典后 Rust 归「技术-开发」
    assert cats.get("企业内部技术项目管理") == "招聘标签"
    assert cats.get("Python") == "技术-开发"


def test_fetch_detail_line_fallback_drops_tag_lines_from_body(monkeypatch):
    # 实机详情页顺序：职位描述 → 技能标签行 → 岗位职责正文（行兜底时标签行会夹在正文里）
    body = "\n".join(
        [
            "项目经理（AI项目） 8-12K",
            "职位描述",
            "番剧",
            "游戏CG",
            "AIGC",
            "岗位职责：",
            "1. 负责 AI 动漫项目整体规划。",
            "任职要求：",
            "2. 熟悉 AIGC 工具。",
            "竞争力分析",
            "BOSS 安全提示",
        ]
    )
    page = _FakePage({"jdText": "", "tags": ["番剧", "游戏CG", "AIGC"]}, body)
    sc, mod = _fake_scraper(page)
    monkeypatch.setattr(mod, "pause", lambda *a, **k: None)

    res = sc.fetch_detail("https://www.zhipin.com/job_detail/demo3.html")

    assert res["jd_keywords"] == ["番剧", "游戏CG", "AIGC"]
    assert "番剧" not in res["jd_text"] and "游戏CG" not in res["jd_text"]
    assert "负责 AI 动漫项目整体规划" in res["jd_text"]
    assert "任职要求：" in res["jd_text"]
    assert "竞争力分析" not in res["jd_text"]


def test_detail_selectors_match_verified_dom():
    # 2026-12-31 实机核对过的真实 DOM 类名，选择器被改掉时靠这条兜底报警
    import boss_firefox

    jd_js = boss_firefox.BossScraper._JD_BLOCK_JS
    assert ".job-organize" not in jd_js
    for token in (".job-sec-text", "fold-text", ".job-keyword-list li", "job-detail-company"):
        assert token in jd_js
    hr_js = boss_firefox.BossScraper._HR_INFO_JS
    for token in (".job-boss-info", ".boss-info-attr", ".boss-active-time"):
        assert token in hr_js
    # 岗位在线状态节点（招聘中 / 职位已关闭）2026-12-31 实机核对
    status_js = boss_firefox.BossScraper._JOB_STATUS_JS
    for token in (".job-banner", ".job-status"):
        assert token in status_js

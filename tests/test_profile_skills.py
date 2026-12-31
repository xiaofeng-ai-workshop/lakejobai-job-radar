# -*- coding: utf-8 -*-
"""画像技能词典：扩词典、别名归一、平台标签去噪、覆盖率分档与样本提示。"""

import json

import core.analyze as analyze
import core.profile as profile

# ── 词典与别名 ──────────────────────────────────────


def test_skill_dictionary_expanded_and_aliases_resolvable():
    total = sum(len(v) for v in analyze.SKILL_MAP_V2.values())
    assert len(analyze.SKILL_MAP_V2) == 9
    assert total >= 300  # 195 词扩到 300+，否则词典饱和、新技能进不来
    for alias, canon in analyze.SKILL_ALIASES.items():
        assert analyze._DICT_BY_LOWER.get(canon.lower()), f"别名 {alias} 指向的词不在词典里: {canon}"


def test_parse_skills_normalizes_aliases():
    res = analyze.parse_skills2("要求熟悉 K8s、Golang、大语言模型与智能体，了解 SpringCloud。")
    assert "Kubernetes" in res["技术-部署/架构"]
    assert "Go" in res["技术-开发"]
    assert "大模型" in res["AI/大模型"]
    assert "Agent" in res["AI/大模型"]
    assert "Spring Cloud" in res["技术-开发"]
    flat = {s for skills in res.values() for s in skills}
    for alias in ("K8s", "Golang", "LLM", "智能体", "SpringCloud"):
        assert alias not in flat


def test_parse_skills_same_concept_counted_once():
    res = analyze.parse_skills2("熟悉 K8s 与 Kubernetes 集群，以及 Python 和 python3、Python3 开发。")
    assert res["技术-部署/架构"].count("Kubernetes") == 1
    assert res["技术-开发"].count("Python") == 1


# ── 平台标签去噪 ────────────────────────────────────


def test_is_skill_tag_drops_welfare_and_conditions():
    noise = ["五险一金", "双休", "接受居家办公", "驾驶证", "无销售性质", "直播不多于4小时", "计算机相关专业", "期"]
    for tag in noise:
        assert analyze.is_skill_tag(tag) is False, tag
    keep = ["实施交付经验", "团队管理经验", "企业内部技术项目管理", "ERP项目管理经验", "AIGC"]
    for tag in keep:
        assert analyze.is_skill_tag(tag) is True, tag


def test_keyword_category_handles_alias_and_unknown():
    assert analyze._keyword_category("k8s") == "技术-部署/架构"
    assert analyze._keyword_category("pmp") == "项目管理"
    assert analyze._keyword_category("实施交付经验") == "招聘标签"


# ── 词频：噪声标签不进、别名标签归一合并 ──────────────


def test_analyze_market_skips_noise_tags_and_merges_alias(monkeypatch):
    jobs = [
        {
            "job_title": "后端开发工程师",
            "company": "甲公司",
            "description": "负责后端服务开发，熟悉常见框架与数据库设计，能独立排查线上问题。",
            "search_kw": "后端开发",
            "jd_keywords": json.dumps(["五险一金", "实施交付经验", "K8s"], ensure_ascii=False),
            "salary": "20-30K",
            "experience": "3-5年",
            "education": "本科",
        },
        {
            "job_title": "后端开发工程师",
            "company": "乙公司",
            "description": "负责服务端接口开发，熟悉 Kubernetes 部署与 Python，具备工程化与协作意识。",
            "search_kw": "后端开发",
            "jd_keywords": json.dumps(["接受居家办公", "k8s"], ensure_ascii=False),
            "salary": "25-35K",
            "experience": "3-5年",
            "education": "本科",
        },
    ]
    monkeypatch.setattr(analyze, "fetch_jobs_with_jd", lambda *a, **k: list(jobs))

    _, _, _, _, _, skills, cats = analyze.analyze_market(50, kws=["后端开发"], tech_only=True)
    freq = dict(skills)
    # 福利/办公方式标签不进词频
    assert "五险一金" not in freq and "接受居家办公" not in freq
    # 两家的 K8s 标签与第二家正文里的 Kubernetes 归并成一个词，按岗位去重：2 条岗位
    assert freq.get("Kubernetes") == 2
    assert "K8s" not in freq
    assert cats.get("Kubernetes") == "技术-部署/架构"
    # 词典外的真实需求标签照常进词频
    assert freq.get("实施交付经验") == 1
    assert cats.get("实施交付经验") == "招聘标签"


# ── 快照：分档、分组、样本提示 ────────────────────────


def _fake_market(jobs, freq, cats):
    return lambda *a, **k: (jobs, [], [], [], [], freq, cats)


def test_build_snapshot_adds_tier_and_category(monkeypatch):
    jobs = [{"description": "x" * 60, "job_title": "后端", "salary": "20-30K", "experience": "3-5年", "education": "本科"} for _ in range(10)]
    freq = [("Python", 9), ("PMP", 4), ("Rust", 1), ("实施交付经验", 2)]
    cats = {"Python": "技术-开发", "PMP": "项目管理", "Rust": "技术-开发", "实施交付经验": "招聘标签"}
    monkeypatch.setattr(profile, "analyze_market", _fake_market(jobs, freq, cats))

    snap = profile.build_snapshot({"keyword": "后端", "city": "武汉", "eval_cycle": "weekly"})
    skills = json.loads(snap["skills_json"])
    assert [s["skill"] for s in skills] == ["Python", "PMP", "实施交付经验"]  # Rust 只出现 1 次被去噪
    assert skills[0]["tier"] == "必备"      # 90%
    assert skills[1]["tier"] == "常见"      # 40%
    assert skills[2]["tier"] == "加分"      # 20%
    assert skills[0]["category"] == "技术-开发"


def test_group_skills_orders_categories_and_puts_tags_last():
    skills = [
        {"skill": "实施交付经验", "category": "招聘标签"},
        {"skill": "出差", "category": "软技能/领导力"},
        {"skill": "PMP", "category": "项目管理"},
        {"skill": "x", "category": ""},
    ]
    order = [c for c, _ in profile.group_skills(skills)]
    assert order == ["项目管理", "软技能/领导力", "招聘标签", "其他"]


def test_report_markdown_grouped_with_sample_hint():
    base = {"keyword": "项目经理", "city": "武汉", "cycle_tag": "weekly", "snapshot_at": "2026-12-31 10:00:00"}
    skills = [
        {"skill": "项目管理", "count": 35, "prevalence": 0.7, "category": "项目管理", "tier": "必备"},
        {"skill": "PMP", "count": 17, "prevalence": 0.34, "category": "项目管理", "tier": "常见"},
        {"skill": "出差", "count": 6, "prevalence": 0.12, "category": "软技能/领导力", "tier": "加分"},
    ]
    md50 = profile.render_report_markdown(
        {**base, "sample_size": 50, "low_sample": False, "skills_json": json.dumps(skills, ensure_ascii=False)}, None
    )
    assert "### 项目管理" in md50 and "### 软技能/领导力" in md50
    assert "PMP：17 条（覆盖率 34.0%，常见）" in md50
    assert "建议达到 200 条以上" in md50

    md10 = profile.render_report_markdown(
        {**base, "sample_size": 10, "low_sample": True, "skills_json": json.dumps(skills, ensure_ascii=False)}, None
    )
    assert "样本偏少" in md10
    assert "不构成结论" in md10

    md250 = profile.render_report_markdown(
        {**base, "sample_size": 250, "low_sample": False, "skills_json": json.dumps(skills, ensure_ascii=False)}, None
    )
    assert "建议达到 200 条以上" not in md250 and "不构成结论" not in md250

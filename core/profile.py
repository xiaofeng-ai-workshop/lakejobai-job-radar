"""岗位画像快照与周期差异评估（复用 core.analyze.analyze_market）。"""

import json
from typing import Optional

from core.analyze import SKILL_MAP_V2, _dist_table, _salary_stats, analyze_market

LOW_SAMPLE_THRESHOLD = 20      # 样本偏少标注阈值（低于此值不做结论）
RECOMMENDED_SAMPLE = 200       # 建议样本量（达到后覆盖率排序才稳）
MIN_SKILL_COUNT = 2            # 技能去噪：至少出现 2 次
TOP_SKILLS = 24
TIER_MUST = 0.5                # 覆盖率 ≥50%：必备（几乎人人都要，区分度低）
TIER_COMMON = 0.25             # 覆盖率 ≥25%：常见；更低为加分（区分度高）
SKILL_CATEGORY_ORDER = list(SKILL_MAP_V2) + ["招聘标签"]
PREVALENCE_SHIFT = 0.10        # 覆盖率变化显著阈值
SALARY_SHIFT_K = 2.0           # 薪资中位数迁移显著阈值（千元）


def skill_tier(prevalence: float) -> str:
    """覆盖率分档：必备 / 常见 / 加分，用来区分「人人都要」和「有区分度」。"""
    if prevalence >= TIER_MUST:
        return "必备"
    if prevalence >= TIER_COMMON:
        return "常见"
    return "加分"


def sample_hint(n: int, low_sample: bool = False) -> str:
    """样本量提示：少于 20 条不做结论；少于 200 条提示继续补样本。"""
    if low_sample or n < LOW_SAMPLE_THRESHOLD:
        return f"样本不足（{n} 条，少于 {LOW_SAMPLE_THRESHOLD} 条），仅作趋势参考，不构成结论"
    if n < RECOMMENDED_SAMPLE:
        return f"样本 {n} 条，建议达到 {RECOMMENDED_SAMPLE} 条以上时再下结论"
    return ""


def group_skills(skills: list) -> list:
    """按类别分组：词典类别顺序 → 招聘标签 → 其他；组内保持原顺序（覆盖率降序）。"""
    buckets = {}
    for item in skills or []:
        cat = (item.get("category") or "").strip() or "其他"
        buckets.setdefault(cat, []).append(item)
    order = SKILL_CATEGORY_ORDER
    return [(cat, buckets[cat]) for cat in sorted(buckets, key=lambda c: order.index(c) if c in order else len(order))]


def _kws_of(keyword: str) -> list:
    raw = (keyword or "").replace("，", ",").replace("、", ",")
    return [k.strip() for k in raw.split(",") if k.strip()] or [keyword or "AI"]


def build_snapshot(target_role: dict, limit: int = 300) -> dict:
    """生成一次画像快照（不落库，由调用方保存）。"""
    keyword = target_role.get("keyword") or ""
    kws = _kws_of(keyword)
    try:
        jobs, weak, noise, dir_weak, non_tech, skills, cats = analyze_market(
            limit, kws=kws, tech_only=True, search_kws=None, city=target_role.get("city")
        )
    except RuntimeError as exc:
        raise ValueError(str(exc)) from exc

    n = len(jobs)
    skills_top = []
    for s, c in skills:
        if c < MIN_SKILL_COUNT:
            continue
        prevalence = round(c / n, 3) if n else 0.0
        skills_top.append(
            {
                "skill": s,
                "count": c,
                "prevalence": prevalence,
                "category": cats.get(s, ""),
                "tier": skill_tier(prevalence),
            }
        )
    skills_top = skills_top[:TOP_SKILLS]

    salary = _salary_stats(jobs) or {}
    exp = [
        {"label": k, "count": v, "ratio": round(v / n, 3) if n else 0.0}
        for k, v in _dist_table(jobs, "experience")[:8]
    ]
    edu = [
        {"label": k, "count": v, "ratio": round(v / n, 3) if n else 0.0}
        for k, v in _dist_table(jobs, "education")[:8]
    ]
    return {
        "keyword": keyword,
        "city": target_role.get("city") or "",
        "cycle_tag": target_role.get("eval_cycle") or "",
        "sample_size": n,
        "low_sample": n < LOW_SAMPLE_THRESHOLD,
        "skills_json": json.dumps(skills_top, ensure_ascii=False),
        "salary_band_json": json.dumps(salary, ensure_ascii=False),
        "exp_dist_json": json.dumps(exp, ensure_ascii=False),
        "edu_dist_json": json.dumps(edu, ensure_ascii=False),
    }


def _loads(raw, default):
    if isinstance(raw, (list, dict)):
        return raw
    try:
        return json.loads(raw) if raw else default
    except (TypeError, ValueError):
        return default


def _skill_map(profile: dict) -> dict:
    items = _loads(profile.get("skills_json"), [])
    return {i.get("skill"): i for i in items if i.get("skill")}


def _dist_map(items) -> dict:
    return {i.get("label"): i.get("ratio", 0.0) for i in items if i.get("label")}


def diff_profiles(prev: dict, curr: dict) -> dict:
    """同目标相邻两份快照的结构化差异对比。"""
    prev_skills, curr_skills = _skill_map(prev), _skill_map(curr)
    added = [curr_skills[k] for k in curr_skills if k not in prev_skills]
    added.sort(key=lambda x: -x.get("prevalence", 0))
    removed = [prev_skills[k] for k in prev_skills if k not in curr_skills]
    removed.sort(key=lambda x: -x.get("prevalence", 0))

    prevalence_changes = []
    for skill in set(prev_skills) & set(curr_skills):
        delta = round(curr_skills[skill].get("prevalence", 0) - prev_skills[skill].get("prevalence", 0), 3)
        if abs(delta) >= PREVALENCE_SHIFT:
            prevalence_changes.append(
                {"skill": skill, "from": prev_skills[skill].get("prevalence", 0),
                 "to": curr_skills[skill].get("prevalence", 0), "delta": delta}
            )
    prevalence_changes.sort(key=lambda x: -abs(x["delta"]))

    salary_prev = _loads(prev.get("salary_band_json"), {})
    salary_curr = _loads(curr.get("salary_band_json"), {})
    salary_shift = {
        "from": {"lo_med": salary_prev.get("lo_med"), "hi_med": salary_prev.get("hi_med")},
        "to": {"lo_med": salary_curr.get("lo_med"), "hi_med": salary_curr.get("hi_med")},
        "delta_lo": round((salary_curr.get("lo_med") or 0) - (salary_prev.get("lo_med") or 0), 1),
        "delta_hi": round((salary_curr.get("hi_med") or 0) - (salary_prev.get("hi_med") or 0), 1),
    }

    def _dist_delta(key: str) -> list:
        old = _dist_map(_loads(prev.get(key), []))
        new = _dist_map(_loads(curr.get(key), []))
        out = []
        for label in set(old) | set(new):
            delta = round(new.get(label, 0.0) - old.get(label, 0.0), 3)
            if abs(delta) >= PREVALENCE_SHIFT:
                out.append({"label": label, "from": old.get(label, 0.0), "to": new.get(label, 0.0), "delta": delta})
        out.sort(key=lambda x: -abs(x["delta"]))
        return out

    exp_changes = _dist_delta("exp_dist_json")
    edu_changes = _dist_delta("edu_dist_json")

    significant = bool(
        len(added) >= 2
        or len(prevalence_changes) >= 2
        or abs(salary_shift["delta_lo"]) >= SALARY_SHIFT_K
        or abs(salary_shift["delta_hi"]) >= SALARY_SHIFT_K
    )
    return {
        "prev_profile_id": prev.get("id"),
        "curr_profile_id": curr.get("id"),
        "prev_sample_size": prev.get("sample_size", 0),
        "curr_sample_size": curr.get("sample_size", 0),
        "added_skills": added,
        "removed_skills": removed,
        "prevalence_changes": prevalence_changes,
        "salary_shift": salary_shift,
        "exp_changes": exp_changes,
        "edu_changes": edu_changes,
        "significant": significant,
        "advice": "市场要求出现显著变化，建议重新做定向简历优化" if significant else "变化在正常波动范围内",
    }


def render_report_markdown(profile: dict, diff: Optional[dict] = None) -> str:
    """把快照（含差异）渲染为 Markdown 周期报告。"""
    skills = _loads(profile.get("skills_json"), [])
    salary = _loads(profile.get("salary_band_json"), {})
    sample_n = profile.get("sample_size", 0) or 0
    hint = sample_hint(sample_n, bool(profile.get("low_sample")))
    lines = [
        f"# 岗位画像周期报告 — {profile.get('keyword', '')}（{profile.get('city', '') or '全国'}）",
        "",
        f"- 快照时间：{profile.get('snapshot_at') or ''}",
        f"- 评估周期：{profile.get('cycle_tag') or ''}",
        f"- 样本数：{sample_n}" + ("（样本偏少，覆盖率仅供参考）" if profile.get("low_sample") else ""),
    ]
    if hint:
        lines.append(f"- 样本提示：{hint}")
    if salary:
        lines.append(
            f"- 薪资带中位数：{salary.get('lo_med')}-{salary.get('hi_med')}K（可解析 {salary.get('n', 0)} 条）"
        )
    lines += ["", "## TOP 技能覆盖率", ""]
    if hint:
        lines += [f"> {hint}", ""]
    if not skills:
        lines += ["（暂无技能数据）", ""]
    for cat, items in group_skills(skills):
        lines.append(f"### {cat}")
        for item in items:
            tier = item.get("tier") or ""
            tail = f"，{tier}" if tier else ""
            lines.append(
                f"- {item.get('skill')}：{item.get('count')} 条（覆盖率 {round(item.get('prevalence', 0) * 100, 1)}%{tail}）"
            )
        lines.append("")
    if diff:
        lines += ["", "## 与上次快照差异", ""]
        lines.append(f"- 结论：{diff.get('advice')}")
        if diff.get("added_skills"):
            lines.append("- 新增技能：" + "、".join(s.get("skill", "") for s in diff["added_skills"]))
        if diff.get("removed_skills"):
            lines.append("- 消失技能：" + "、".join(s.get("skill", "") for s in diff["removed_skills"]))
        for ch in diff.get("prevalence_changes", []):
            lines.append(f"- 覆盖率变化：{ch['skill']} {round(ch['from'] * 100, 1)}% → {round(ch['to'] * 100, 1)}%")
        shift = diff.get("salary_shift") or {}
        if shift.get("delta_lo") or shift.get("delta_hi"):
            lines.append(f"- 薪资带迁移：下限 {shift['delta_lo']:+.1f}K，上限 {shift['delta_hi']:+.1f}K")
        if diff.get("exp_changes"):
            lines.append("- 经验要求变化：" + "、".join(f"{c['label']} {c['delta']:+.0%}" for c in diff["exp_changes"]))
        if diff.get("edu_changes"):
            lines.append("- 学历要求变化：" + "、".join(f"{c['label']} {c['delta']:+.0%}" for c in diff["edu_changes"]))
    lines.append("")
    return "\n".join(lines)

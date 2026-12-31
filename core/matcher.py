"""三层评分引擎：L1 简历质量分、L2 单 JD 匹配分（四维加权）、L3 方向画像契合分。

- L2 总分由服务端按固定权重合成（关键词 30% / 相关经历 30% / 必备技能 25% / 优先条件 15%），
  不直接采信大模型输出的总分，保证复评可解释、可复现；
- 所有大模型调用走 `_llm_json`，测试可 monkeypatch 替换，不触网；
- 缓存 key 一律由入参内容哈希派生，简历/样本变化即自动失效。
"""

import hashlib
import json
import sys
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
_INTERVIEW_DIR = ROOT / "interview"
if str(_INTERVIEW_DIR) not in sys.path:
    sys.path.insert(0, str(_INTERVIEW_DIR))


# (key, 标签, 权重) —— 方案 §3.1 固定权重
MATCH_DIMENSIONS = (
    ("keywords", "岗位关键词匹配", 0.30),
    ("experience", "相关工作经历匹配", 0.30),
    ("skills", "必备技能覆盖", 0.25),
    ("priority", "优先条件覆盖", 0.15),
)

_WEIGHTS = {k: w for k, _, w in MATCH_DIMENSIONS}
_LABELS = {k: label for k, label, _ in MATCH_DIMENSIONS}


def _sha256(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def match_cache_key(job_url: str, resume_id: Optional[int], resume_hash: str, jd_hash: str) -> str:
    raw = f"{(job_url or '').strip()}|{resume_id or 0}|{resume_hash or ''}|{jd_hash or ''}"
    return _sha256(raw)


def jd_hash(jd_text: str, jd_keywords=None) -> str:
    """JD 内容指纹：正文 + 技能标签一起参与，任一变化即缓存失效。"""
    kws = [str(k).strip() for k in (jd_keywords or []) if str(k).strip()]
    return _sha256((jd_text or "").strip() + "|" + ",".join(kws))


def fit_cache_key(target_role_id: Optional[int], resume_hash: str, sample_hash: str) -> str:
    raw = f"{target_role_id or 0}|{resume_hash or ''}|{sample_hash or ''}"
    return _sha256(raw)


def sample_hash(skills_json: str, salary_band_json: str, sample_size: int) -> str:
    return _sha256(f"{skills_json}|{salary_band_json}|{sample_size}")


def _llm_json(prompt: str, system_prompt: str, temperature: float = 0.4) -> dict:
    """调用大模型并解析 JSON；独立函数便于测试替换。"""
    from llm_client import llm_chat_deepseek

    raw = llm_chat_deepseek(
        [{"role": "user", "content": prompt}],
        system_prompt=system_prompt,
        temperature=temperature,
    )
    return json.loads(raw.strip().strip("`").strip("json").strip())


def _clamp_score(value, default: float = 0.0) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    return max(0.0, min(100.0, num))


def _as_str_list(value) -> list:
    if not value:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    return [str(v).strip() for v in value if str(v).strip()]


# ── L1 简历质量分（通用优化） ──

QUALITY_WEIGHTS = {"structure": 0.25, "clarity": 0.25, "quantification": 0.25, "ats": 0.25}


def score_resume_quality(resume_text: str) -> dict:
    """通用优化：输出 L1 质量评分报告（结构 / 表达 / 成果量化 / ATS 兼容）。"""
    text = (resume_text or "").strip()
    if len(text) < 20:
        raise ValueError("简历文本过短，无法评分")
    prompt = f"""你是资深简历审计官。请按通用维度为以下简历打分并给出优化报告。

## 简历正文
{text[:6000]}

## 输出格式（严格JSON）
{{
  "quality_score": 82,
  "dimensions": {{
    "structure": {{"score": 80, "comment": "结构完整度评价"}},
    "clarity": {{"score": 82, "comment": "表达清晰度评价"}},
    "quantification": {{"score": 75, "comment": "成果量化评价"}},
    "ats": {{"score": 88, "comment": "简历筛查系统兼容性评价"}}
  }},
  "ats": ["ATS 兼容性要点1", "要点2"],
  "rewrites": [{{"original": "原句", "rewritten": "改写后", "why": "改写理由"}}],
  "quantified": [{{"before": "负责了什么", "after": "做成了什么（含数字占位，不编造真实数据）"}}],
  "keywords": ["建议显化的关键词"],
  "action_items": ["立刻修改的最高优先级事项"],
  "summary": "一句话结论",
  "optimized_text": "按上述建议改写后的完整简历文本（不编造经历与数据，缺失数字用占位符）"
}}

原则：不编造经历与数据；量化示例用占位符提示用户补真实数字；用简体中文。"""
    data = _llm_json(
        prompt,
        system_prompt="你是求职简历优化专家，只输出严格JSON，用简体中文。",
        temperature=0.4,
    )
    dims_raw = data.get("dimensions") if isinstance(data.get("dimensions"), dict) else {}
    dims = {}
    for key in QUALITY_WEIGHTS:
        item = dims_raw.get(key) if isinstance(dims_raw.get(key), dict) else {}
        dims[key] = {
            "score": round(_clamp_score(item.get("score")), 1),
            "comment": str(item.get("comment") or ""),
        }
    # 服务端按固定权重加权，避免大模型总分漂移
    quality_score = round(sum(dims[k]["score"] * w for k, w in QUALITY_WEIGHTS.items()), 1)
    return {
        "quality_score": quality_score,
        "dimensions": dims,
        "ats": _as_str_list(data.get("ats")),
        "rewrites": data.get("rewrites") if isinstance(data.get("rewrites"), list) else [],
        "quantified": data.get("quantified") if isinstance(data.get("quantified"), list) else [],
        "keywords": _as_str_list(data.get("keywords")),
        "action_items": _as_str_list(data.get("action_items")),
        "summary": str(data.get("summary") or ""),
        "optimized_text": str(data.get("optimized_text") or ""),
    }


# ── L2 单 JD 匹配分（四维加权） ──


def _normalize_dimensions(raw_dims) -> list:
    dims = []
    raw_dims = raw_dims if isinstance(raw_dims, dict) else {}
    for key, label, weight in MATCH_DIMENSIONS:
        item = raw_dims.get(key) if isinstance(raw_dims.get(key), dict) else {}
        dims.append(
            {
                "key": key,
                "label": label,
                "weight": weight,
                "score": round(_clamp_score(item.get("score")), 1),
                "hit": _as_str_list(item.get("hit")),
                "gap": _as_str_list(item.get("gap")),
                "suggestion": str(item.get("suggestion") or ""),
            }
        )
    return dims


def synthesize_match_score(dimensions: list) -> float:
    """按固定权重合成 L2 总分（可独立复算，便于单测）。"""
    total = 0.0
    for dim in dimensions:
        total += float(dim.get("score") or 0) * _WEIGHTS.get(dim.get("key"), 0)
    return round(total, 1)


def compute_match_breakdown(
    resume_text: str,
    jd_text: str,
    job_title: str = "",
    company: str = "",
    jd_keywords=None,
) -> dict:
    """定向优化 / 单 JD 匹配：输出四维命中、缺口与建议，并合成 L2 总分。

    jd_keywords 非空时在 JD 正文后追加一行「技能标签：…」，让模型优先对照平台标签打分。
    """
    resume = (resume_text or "").strip()
    jd = (jd_text or "").strip()
    if len(resume) < 20:
        raise ValueError("简历文本过短，无法计算匹配分")
    if len(jd) < 20:
        raise ValueError("职位要求（JD）文本过短，无法计算匹配分")
    kw_list = [str(k).strip() for k in (jd_keywords or []) if str(k).strip()]
    kw_line = f"\n- 技能标签: {'、'.join(kw_list)}" if kw_list else ""
    prompt = f"""你是求职匹配分析专家。对照以下简历与岗位要求，按四个维度分别给出 0-100 分、命中点、缺口与优化建议。

## 岗位信息
- 公司: {company}
- 职位: {job_title}{kw_line}

## 职位要求（JD）
{jd[:4000]}

## 求职者简历
{resume[:6000]}

## 输出格式（严格JSON）
{{
  "dimensions": {{
    "keywords": {{"score": 80, "hit": ["命中词"], "gap": ["缺失词"], "suggestion": "优化建议"}},
    "experience": {{"score": 75, "hit": ["相关经历"], "gap": ["经历缺口"], "suggestion": "优化建议"}},
    "skills": {{"score": 85, "hit": ["已覆盖技能"], "gap": ["必备技能缺口"], "suggestion": "优化建议"}},
    "priority": {{"score": 70, "hit": ["覆盖的加分项"], "gap": ["未覆盖加分项"], "suggestion": "优化建议"}}
  }},
  "summary": "一句话匹配结论",
  "rewrite_example": "一段针对本岗位的改写示例"
}}

原则：不编造经历；分数与 hit/gap 必须相互一致；用简体中文。"""
    data = _llm_json(
        prompt,
        system_prompt="你是求职匹配分析专家，只输出严格JSON，用简体中文。",
        temperature=0.3,
    )
    dims = _normalize_dimensions(data.get("dimensions"))
    return {
        "match_score": synthesize_match_score(dims),
        "dimensions": dims,
        "summary": str(data.get("summary") or ""),
        "rewrite_example": str(data.get("rewrite_example") or ""),
    }


# ── L3 方向画像契合分 ──


def score_profile_fit(resume_text: str, profile: dict) -> dict:
    """方向画像契合度：绑定简历 vs 画像快照（TOP 技能覆盖率、薪资带、经验/学历）。"""
    resume = (resume_text or "").strip()
    if not resume:
        raise ValueError("缺少简历文本，无法计算画像契合度")
    skills = profile.get("skills_json") or "[]"
    prompt = f"""你是求职方向顾问。评估这份简历与目标方向画像的契合度。

## 目标方向
- 关键词: {profile.get('keyword', '')}
- 城市: {profile.get('city', '')}
- 样本数: {profile.get('sample_size', 0)}
- TOP 技能覆盖率: {skills}
- 薪资带: {profile.get('salary_band_json', '{}')}
- 经验分布: {profile.get('exp_dist_json', '[]')}
- 学历分布: {profile.get('edu_dist_json', '[]')}

## 简历
{resume[:5000]}

## 输出格式（严格JSON）
{{
  "fit_score": 78,
  "strengths": ["契合点"],
  "gaps": ["与市场主流要求的差距"],
  "suggestion": "是否建议重做定向优化的判断依据"
}}
用简体中文。"""
    data = _llm_json(
        prompt,
        system_prompt="你是求职方向顾问，只输出严格JSON，用简体中文。",
        temperature=0.3,
    )
    return {
        "fit_score": round(_clamp_score(data.get("fit_score")), 1),
        "strengths": _as_str_list(data.get("strengths")),
        "gaps": _as_str_list(data.get("gaps")),
        "suggestion": str(data.get("suggestion") or ""),
    }

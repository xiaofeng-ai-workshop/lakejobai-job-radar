"""analyze 域路由：JD 匹配度分析、简历优化（架构重组 §4.5 P5）。

全部端点：2 条。
"""

import json
import sys
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter
from pydantic import BaseModel

from boss_state import get_application_by_url, get_setting
from core.analyze import analyze_single_jd

router = APIRouter(tags=["analyze"])


class AnalyzeRequest(BaseModel):
    job_url: str
    job_title: Optional[str] = ""
    company: Optional[str] = ""
    description: Optional[str] = ""
    company_id: Optional[str] = None
    with_company_info: Optional[bool] = False



class OptimizeResumeRequest(BaseModel):
    job_url: str
    job_title: Optional[str] = ""
    company: Optional[str] = ""
    description: Optional[str] = ""
    force_refresh: Optional[bool] = False



@router.post("/api/jobs/analyze")
async def analyze_jd(req: AnalyzeRequest):
    """AI分析岗位JD，返回匹配度、关键技能、差距、建议。

    逻辑已统一到 core.analyze.analyze_single_jd（单一真相源），此处仅做适配。
    """
    resume = get_setting("resume_summary", "")
    return analyze_single_jd(req.description or "", req.job_title or "", req.company or "", resume)





@router.post("/api/jobs/optimize-resume")
async def optimize_resume(req: OptimizeResumeRequest):
    """根据岗位JD生成简历优化建议（24h DB 缓存）。"""
    import datetime

    from boss_state import get_db

    resume = get_setting("resume_summary", "")
    desc = req.description or ""
    title = req.job_title or ""
    company = req.company or ""

    if not desc and req.job_url:
        existing = get_application_by_url(req.job_url)
        if existing:
            desc = existing.get("description") or ""
            title = title or existing.get("job_title", "")
            company = company or existing.get("company", "")

    db = get_db()
    row = db.execute(
        "SELECT optimize_result, optimize_at FROM applications WHERE job_url=?",
        (req.job_url,),
    ).fetchone()
    if row and row["optimize_result"] and not req.force_refresh and row["optimize_at"]:
        try:
            t = datetime.datetime.fromisoformat(row["optimize_at"])
            if (datetime.datetime.now() - t).total_seconds() < 86400:
                cached = json.loads(row["optimize_result"])
                cached["_cached"] = True
                cached["_cached_at"] = row["optimize_at"]
                return cached
        except Exception:
            pass

    resume_block = (
        "## 求职者当前简历\n" + resume[:2000]
        if resume and len(resume.strip()) > 5
        else "（求职者未提供简历，请基于JD给出通用优化建议）"
    )

    prompt = f"""你是站在求职者一侧的简历审计官和优化专家。根据以下岗位JD，生成简历优化建议。

## 岗位信息
- 公司: {company}
- 职位: {title}
- JD: {desc[:3000]}

{resume_block}

## 输出格式（严格JSON）
{{{{
  "one_line": "一句话结论：这份简历最需要改什么",
  "key_requirements": ["JD最核心的3-5个要求"],
  "match_gaps": ["简历中缺少但JD强调的方向"],
  "optimize_tips": [
    {{{{"area": "需要优化的模块", "current": "当前写了什么", "suggestion": "建议改为什么", "why": "为什么这样改"}}}}
  ],
  "keywords_to_add": ["需要加入的关键词"],
  "action_items": ["立刻修改的最高优先级事项"],
  "rewrite_example": "一段改写后的项目经历示例"
}}}}

## 改写原则
1. 不编造数据、项目、经历
2. 把"负责了什么"改成"做成了什么"
3. 每条经历体现：动作 + 产物 + 结果
4. 关键词匹配JD优先于通用优化
5. 用简体中文"""

    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "interview"))
        from llm_client import llm_chat_deepseek

        raw = llm_chat_deepseek(
            [{"role": "user", "content": prompt}],
            system_prompt="你是求职简历优化专家，输出严格JSON，用简体中文。",
            temperature=0.4,
        )
        result = json.loads(raw.strip().strip("`").strip("json").strip())
        try:
            db.execute(
                "UPDATE applications SET optimize_result=?, optimize_at=CURRENT_TIMESTAMP WHERE job_url=?",
                (json.dumps(result, ensure_ascii=False), req.job_url),
            )
            db.commit()
        except Exception:
            pass
        return result
    except Exception as e:
        return {"error": f"AI优化失败: {e}", "one_line": "请检查AI配置", "optimize_tips": [], "action_items": []}


# ══════════════════════════════════════
#  V2 单 JD 匹配入库（L2）与批量评估
# ══════════════════════════════════════

_SKIP_MESSAGES = {
    "no_application": "岗位不存在",
    "no_resume": "请先在「简历管理」创建简历并设为默认",
    "no_jd": "该岗位缺少 JD 全文，请先补齐 JD 后再评估",
    "empty_resume_text": "所选简历内容为空，请先补充简历文本或上传附件",
}


class ScoreRequest(BaseModel):
    job_url: str
    resume_id: Optional[int] = None
    force_refresh: bool = False


class ScoreBatchRequest(BaseModel):
    job_urls: Optional[List[str]] = None
    resume_id: Optional[int] = None
    limit: int = 20
    force_refresh: bool = False


def _pick_resume(resume_id: Optional[int], app: Optional[dict] = None):
    import boss_state as bs

    if resume_id:
        return bs.get_resume(resume_id)
    if app and app.get("resume_id"):
        resume = bs.get_resume(int(app["resume_id"]))
        if resume:
            return resume
    if app and app.get("target_role_id"):
        role = bs.get_target_role(app["target_role_id"])
        if role and role.get("resume_id"):
            resume = bs.get_resume(int(role["resume_id"]))
            if resume:
                return resume
    return bs.get_default_resume()


@router.post("/api/jobs/score")
def score_job(req: ScoreRequest):
    """对单个岗位按简历算 L2 匹配分并落库（命中缓存 0 次大模型调用）。"""
    from fastapi import HTTPException

    from web import target_jobs

    app = get_application_by_url(req.job_url)
    if not app:
        raise HTTPException(status_code=404, detail="岗位不存在")
    resume = _pick_resume(req.resume_id, app)
    res = target_jobs.score_application(app, resume, force_refresh=req.force_refresh)
    if res.get("skipped"):
        raise HTTPException(status_code=400, detail=_SKIP_MESSAGES.get(res["skipped"], f"无法评估：{res['skipped']}"))
    updated = get_application_by_url(req.job_url) or app
    return {"job": updated, "result": res}


@router.post("/api/jobs/score-batch")
def score_jobs_batch(req: ScoreBatchRequest):
    """批量评估：给出 job_urls 时只评这些；否则评待投递且未评估/需复评的岗位。"""
    from fastapi import HTTPException

    from web import target_jobs

    resume = _pick_resume(req.resume_id)
    if not resume:
        raise HTTPException(status_code=400, detail=_SKIP_MESSAGES["no_resume"])

    if req.job_urls:
        apps = [get_application_by_url(u) for u in req.job_urls]
        apps = [a for a in apps if a]
    else:
        from boss_state import list_applications

        candidates = list_applications("pending", limit=max(req.limit * 4, 80))
        apps = [a for a in candidates if a.get("match_score") is None][: max(1, req.limit)]

    results, skipped, errors = [], [], []
    for app in apps:
        try:
            res = target_jobs.score_application(app, resume, force_refresh=req.force_refresh)
        except Exception as exc:
            errors.append({"job_url": app["job_url"], "error": str(exc)[:200]})
            continue
        if res.get("skipped"):
            skipped.append({"job_url": app["job_url"], "reason": res["skipped"]})
        else:
            results.append({"job_url": app["job_url"], "match_score": res["match_score"]})
    return {
        "scored": len(results),
        "results": results,
        "skipped": skipped,
        "errors": errors,
        "resume_id": resume["id"],
        "threshold": __import__("boss_state").get_apply_threshold(),
    }

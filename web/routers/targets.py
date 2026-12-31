"""targets 域路由：多目标岗位配置、绑定简历、单次采集、复评与调度器状态。

方案 §7 接口契约：
- GET/POST /api/target-roles、PUT/DELETE /api/target-roles/{id}
- POST /api/target-roles/{id}/bind-resume、POST /api/target-roles/{id}/collect-now
- POST /api/target-roles/{id}/rescore、POST /api/target-roles/{id}/generate-profile
- GET /api/scheduler/status、POST /api/scheduler/run-once
"""

import json
import re
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import boss_state as bs
from core.scheduler import next_collect_at, next_eval_at
from web import scheduler as scheduler_mod
from web import target_jobs

router = APIRouter(tags=["targets"])

_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class TargetRoleCreate(BaseModel):
    keyword: str
    city: str = "全国"
    filters: Optional[dict] = None
    resume_id: Optional[int] = None
    collect_enabled: bool = False
    collect_frequency: str = "daily"
    collect_time: str = "09:00"
    eval_cycle: str = "weekly"
    threshold_override: Optional[int] = None
    jd_text: Optional[str] = ""
    limit: int = 60


class TargetRoleUpdate(BaseModel):
    keyword: Optional[str] = None
    city: Optional[str] = None
    filters: Optional[dict] = None
    resume_id: Optional[int] = None
    collect_enabled: Optional[bool] = None
    collect_frequency: Optional[str] = None
    collect_time: Optional[str] = None
    eval_cycle: Optional[str] = None
    threshold_override: Optional[int] = None
    jd_text: Optional[str] = None
    status: Optional[str] = None
    limit: Optional[int] = None


class BindResumeRequest(BaseModel):
    resume_id: Optional[int] = None


def _validate(collect_frequency=None, eval_cycle=None, collect_time=None, threshold=None, keyword=None):
    if keyword is not None and not keyword.strip():
        raise HTTPException(status_code=400, detail="关键词不能为空")
    if collect_frequency is not None and collect_frequency not in bs.COLLECT_FREQUENCIES:
        raise HTTPException(status_code=400, detail="采集频率只能是 daily / weekly / biweekly / monthly")
    if eval_cycle is not None and eval_cycle not in bs.EVAL_CYCLES:
        raise HTTPException(status_code=400, detail="评估周期只能是 weekly / biweekly / monthly / quarterly / yearly")
    if collect_time is not None and not _HHMM_RE.match(collect_time or ""):
        raise HTTPException(status_code=400, detail="采集时刻格式须为 HH:MM")
    if threshold is not None and not (0 <= int(threshold) <= 100):
        raise HTTPException(status_code=400, detail="门槛覆盖须在 0-100 之间")


def _enrich(role: dict, now) -> dict:
    d = dict(role)
    try:
        d["filters"] = json.loads(d.get("filters_json") or "{}")
    except (TypeError, ValueError):
        d["filters"] = {}
    resume = bs.get_resume(int(role["resume_id"])) if role.get("resume_id") else None
    d["resume_name"] = resume.get("name") if resume else ""
    d["effective_threshold"] = bs.get_apply_threshold(role["id"])
    nc = next_collect_at(role, now)
    ne = next_eval_at(role, now)
    d["next_collect_at"] = nc.strftime("%Y-%m-%d %H:%M") if nc else None
    d["next_eval_at"] = ne.strftime("%Y-%m-%d %H:%M") if ne else None
    return d


@router.get("/api/target-roles")
def list_target_roles():
    from datetime import datetime

    now = datetime.now()
    return {"targets": [_enrich(r, now) for r in bs.list_target_roles()]}


@router.post("/api/target-roles")
def create_target_role(req: TargetRoleCreate):
    from datetime import datetime

    _validate(req.collect_frequency, req.eval_cycle, req.collect_time, req.threshold_override, req.keyword)
    if req.resume_id and not bs.get_resume(req.resume_id):
        raise HTTPException(status_code=404, detail="绑定简历不存在")
    filters = dict(req.filters or {})
    filters["limit"] = int(req.limit or 60)
    tid = bs.create_target_role(
        {
            "keyword": req.keyword.strip(),
            "city": req.city or "全国",
            "filters_json": json.dumps(filters, ensure_ascii=False),
            "resume_id": req.resume_id,
            "collect_enabled": 1 if req.collect_enabled else 0,
            "collect_frequency": req.collect_frequency,
            "collect_time": req.collect_time,
            "eval_cycle": req.eval_cycle,
            "threshold_override": req.threshold_override,
            "jd_text": req.jd_text or "",
        }
    )
    return {"target": _enrich(bs.get_target_role(tid), datetime.now())}


@router.put("/api/target-roles/{target_id}")
def update_target_role(target_id: int, req: TargetRoleUpdate):
    from datetime import datetime

    role = bs.get_target_role(target_id)
    if not role:
        raise HTTPException(status_code=404, detail="目标岗位不存在")
    _validate(req.collect_frequency, req.eval_cycle, req.collect_time, req.threshold_override)
    fields = {}
    if req.keyword is not None:
        if not req.keyword.strip():
            raise HTTPException(status_code=400, detail="关键词不能为空")
        fields["keyword"] = req.keyword.strip()
    if req.city is not None:
        fields["city"] = req.city or "全国"
    if req.filters is not None:
        filters = dict(req.filters)
        if req.limit is not None:
            filters["limit"] = int(req.limit)
        fields["filters_json"] = json.dumps(filters, ensure_ascii=False)
    elif req.limit is not None:
        try:
            filters = json.loads(role.get("filters_json") or "{}")
        except (TypeError, ValueError):
            filters = {}
        filters["limit"] = int(req.limit)
        fields["filters_json"] = json.dumps(filters, ensure_ascii=False)
    # 显式传 null 视为清空（解绑简历 / 取消门槛覆盖），未传字段保持原值
    provided = req.model_fields_set
    if "resume_id" in provided:
        if req.resume_id and not bs.get_resume(req.resume_id):
            raise HTTPException(status_code=404, detail="绑定简历不存在")
        fields["resume_id"] = req.resume_id
    if req.collect_enabled is not None:
        fields["collect_enabled"] = 1 if req.collect_enabled else 0
    for key in ("collect_frequency", "collect_time", "eval_cycle", "jd_text", "status"):
        val = getattr(req, key)
        if val is not None:
            fields[key] = val
    if "threshold_override" in provided:
        fields["threshold_override"] = req.threshold_override
    return {"target": _enrich(bs.update_target_role(target_id, fields), datetime.now())}


@router.delete("/api/target-roles/{target_id}")
def delete_target_role(target_id: int):
    if not bs.get_target_role(target_id):
        raise HTTPException(status_code=404, detail="目标岗位不存在")
    return {"deleted": bs.delete_target_role(target_id)}


@router.post("/api/target-roles/{target_id}/bind-resume")
def bind_resume(target_id: int, req: BindResumeRequest):
    from datetime import datetime

    role = bs.get_target_role(target_id)
    if not role:
        raise HTTPException(status_code=404, detail="目标岗位不存在")
    if req.resume_id is not None and not bs.get_resume(req.resume_id):
        raise HTTPException(status_code=404, detail="简历不存在")
    return {"target": _enrich(bs.set_target_resume(target_id, req.resume_id), datetime.now())}


@router.post("/api/target-roles/{target_id}/collect-now")
async def collect_now(target_id: int):
    """手动单次采集（仅用户点击触发，受采集红线约束；不自动投递）。"""
    role = bs.get_target_role(target_id)
    if not role:
        raise HTTPException(status_code=404, detail="目标岗位不存在")
    res = await target_jobs.collect_target(role)
    if res.get("skipped") == "browser_not_ready":
        raise HTTPException(status_code=503, detail="浏览器未启动，请先到设置Tab点击「启动浏览器」")
    if res.get("skipped") == "browser_busy":
        raise HTTPException(status_code=409, detail="浏览器正忙，本轮已跳过，请稍后重试")
    if res.get("skipped") == "login_required":
        raise HTTPException(
            status_code=400,
            detail=f"{res.get('message') or '登录态失效'}；已暂停该目标的周期采集，请重新扫码登录后在目标岗位页重新启用",
        )
    return {"result": res}


@router.post("/api/target-roles/{target_id}/rescore")
def rescore_target(target_id: int, force_refresh: bool = False, limit: int = 30):
    role = bs.get_target_role(target_id)
    if not role:
        raise HTTPException(status_code=404, detail="目标岗位不存在")
    return target_jobs.score_target_applications(role, limit=limit, force_refresh=force_refresh)


@router.post("/api/target-roles/{target_id}/generate-profile")
def generate_profile(target_id: int):
    role = bs.get_target_role(target_id)
    if not role:
        raise HTTPException(status_code=404, detail="目标岗位不存在")
    try:
        res = target_jobs.evaluate_target(role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return res


@router.get("/api/scheduler/status")
def scheduler_status():
    return scheduler_mod.get_status()


@router.post("/api/scheduler/run-once")
async def scheduler_run_once():
    """手动触发一轮到期检查（受采集红线约束：仅对显式启用的目标执行）。"""
    results = await scheduler_mod.scheduler_tick()
    return {"results": results}

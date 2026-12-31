"""apply 域路由：单岗位投递、批量投递、已投递公司列表（架构重组 §4.5 P5）。

全部端点：3 条。
"""

from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from boss_replier import generate_greeting
from boss_state import get_application_by_url, get_setting, get_today_application_count, mark_force_applied
from core.scrape import BrowserBusy, BrowserDailyLimit, browser_session
from web import deps
from web.deps import (
    _run_pw,
    broadcast_ws,
)
from web.gate import force_apply_enabled, verify_apply_gate

router = APIRouter(tags=["apply"])


class ApplyRequest(BaseModel):
    job_url: str
    greeting: Optional[str] = None
    company_name: Optional[str] = None
    company_id: Optional[str] = None
    dedup_company: Optional[bool] = None
    hr_active_days: Optional[int] = None
    hr_active_label: Optional[str] = None
    filter_inactive_hr: Optional[bool] = None
    force: Optional[bool] = False
    force_reason: Optional[str] = ""



class ApplyBatchRequest(BaseModel):
    job_urls: List[str]
    greeting: Optional[str] = None
    jobs: Optional[List[dict]] = None  # [{url, company, company_id, hr_active_days, ...}]
    force: Optional[bool] = False
    force_reason: Optional[str] = ""



@router.post("/api/jobs/apply")
async def apply_to_job(req: ApplyRequest):
    if not deps.automation:
        raise HTTPException(status_code=503, detail="浏览器未启动")

    daily_limit = int(get_setting("daily_apply_limit", "15"))
    if get_today_application_count() >= daily_limit:
        raise HTTPException(status_code=429, detail="已达到今日投递上限")

    # 服务端投递闸门：未评估 / 低于门槛拦截；force=true 需原因且受开关约束
    gate = verify_apply_gate(req.job_url, bool(req.force), req.force_reason or "")

    greeting = req.greeting
    if not greeting:
        job = get_application_by_url(req.job_url)
        title = job["job_title"] if job else "相关岗位"
        company = job["company"] if job else "贵公司"
        jd_text = job["description"] if job and job.get("description") else ""
        style = get_setting("ai_reply_style", "professional")
        smart = get_setting("greeting_mode", "template") == "smart"
        greeting = generate_greeting(
            title, company, style=style, jd_text=jd_text, smart=smart
        )
        if smart:
            print(f"  🤖 智能招呼语已生成 ({len(greeting)}字): {greeting[:50]}...")

    try:
        async with browser_session("apply"):
            # 在后台线程运行（Playwright 是同步的）
            result = await _run_pw(deps.automation.apply_to_job, req.job_url, greeting)
    except BrowserBusy:
        raise HTTPException(status_code=409, detail="浏览器正忙，请稍后重试")
    except BrowserDailyLimit:
        raise HTTPException(status_code=429, detail="今日浏览器操作已达上限")

    # 投递前校验（方案 3）：详情页显示岗位已关闭 / 链接失效 → 明确拦截，前端据此标灰卡片
    if result.get("closed"):
        raise HTTPException(
            status_code=409,
            detail={
                "code": "job_closed",
                "message": result.get("message") or "该岗位已关闭，已跳过",
                "job_status": result.get("job_status") or "closed",
            },
        )

    if result.get("success"):
        if gate.get("forced") and gate.get("app"):
            mark_force_applied(gate["app"]["id"], gate.get("force_reason", ""))
            result["force_applied"] = True
        await broadcast_ws(
            {
                "type": "apply_complete",
                "job_url": req.job_url,
                "job_id": result.get("application_id"),
            }
        )
    return result





@router.post("/api/jobs/apply-batch")
async def apply_batch(req: ApplyBatchRequest):
    if not deps.automation:
        raise HTTPException(status_code=503, detail="浏览器未启动")

    force = bool(req.force)
    if force:
        if not force_apply_enabled():
            raise HTTPException(
                status_code=403,
                detail={"code": "force_disabled", "message": "强制投递开关已关闭，无法强制投递"},
            )
        if not (req.force_reason or "").strip():
            raise HTTPException(
                status_code=400,
                detail={"code": "force_reason_required", "message": "强制投递必须填写原因"},
            )

    # 逐条过闸门：通过的进入批量投递，被拦截的带原因回传（不调用浏览器）
    passed, skipped = [], []
    for url in req.job_urls:
        try:
            gate = verify_apply_gate(url, force, req.force_reason or "")
            passed.append((url, gate))
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
            skipped.append({"job_url": url, **detail})

    daily_limit = int(get_setting("daily_apply_limit", "15"))
    remaining = daily_limit - get_today_application_count()
    if not passed or remaining <= 0:
        return {
            "results": [],
            "skipped": skipped,
            "passed_count": len(passed),
            "forced": force,
            "message": "没有可投递的岗位（未达标/未评估已被拦截）" if not passed else "今日投递额度已用完",
        }

    selected = passed[: max(1, remaining)]
    urls = [u for u, _ in selected]

    try:
        async with browser_session("apply-batch"):
            results = await _run_pw(deps.automation.apply_batch, urls, req.greeting)
    except BrowserBusy:
        raise HTTPException(status_code=409, detail="浏览器正忙，请稍后重试")
    except BrowserDailyLimit:
        raise HTTPException(status_code=429, detail="今日浏览器操作已达上限")

    if force:
        for (_, gate), res in zip(selected, results or []):
            if res.get("success") and gate.get("app"):
                mark_force_applied(gate["app"]["id"], gate.get("force_reason", ""))

    await broadcast_ws(
        {
            "type": "batch_complete",
            "total": len(results),
            "success": sum(1 for r in results if r.get("success")),
        }
    )
    return {
        "results": results,
        "skipped": skipped,
        "passed_count": len(passed),
        "forced": force,
    }





@router.get("/api/companies/applied")
async def companies_applied_list(limit: int = 200):
    """列出所有已发过的公司."""
    from boss_state import list_applied_companies
    return {"companies": list_applied_companies(limit)}


# ══════════════════════════════════════
#  WebSocket
# ══════════════════════════════════════

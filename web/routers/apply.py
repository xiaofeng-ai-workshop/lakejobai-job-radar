"""apply 域路由：单岗位投递、批量投递、已投递公司列表（架构重组 §4.5 P5）。

全部端点：3 条。
"""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from typing import Optional, List
from web import deps
from boss_state import (add_application, get_application_by_url, get_application,
    update_application_from_job, get_today_application_count, list_applications)
from boss_replier import generate_greeting
from core.scrape import browser_session, BrowserBusy, BrowserDailyLimit


from web.deps import (
    automation, monitor_task, ws_clients, monitor_paused,
    _run_pw, broadcast_ws, _playwright_executor,
    CITY_MAP, DISTRICTS,
    get_automation, set_automation,
    is_monitor_paused, set_monitor_paused,
    set_monitor_task, get_ws_clients,
)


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



class ApplyBatchRequest(BaseModel):
    job_urls: List[str]
    greeting: Optional[str] = None
    jobs: Optional[List[dict]] = None  # [{url, company, company_id, hr_active_days, ...}]



@router.post("/api/jobs/apply")
async def apply_to_job(req: ApplyRequest):
    if not automation:
        raise HTTPException(status_code=503, detail="浏览器未启动")

    daily_limit = int(get_setting("daily_apply_limit", "15"))
    if get_today_application_count() >= daily_limit:
        raise HTTPException(status_code=429, detail="已达到今日投递上限")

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
            result = await _run_pw(automation.apply_to_job, req.job_url, greeting)
    except BrowserBusy:
        raise HTTPException(status_code=409, detail="浏览器正忙，请稍后重试")
    except BrowserDailyLimit:
        raise HTTPException(status_code=429, detail="今日浏览器操作已达上限")

    if result.get("success"):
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
    if not automation:
        raise HTTPException(status_code=503, detail="浏览器未启动")

    daily_limit = int(get_setting("daily_apply_limit", "15"))
    remaining = daily_limit - get_today_application_count()
    urls = req.job_urls[: max(1, remaining)]

    try:
        async with browser_session("apply-batch"):
            results = await _run_pw(automation.apply_batch, urls, req.greeting)
    except BrowserBusy:
        raise HTTPException(status_code=409, detail="浏览器正忙，请稍后重试")
    except BrowserDailyLimit:
        raise HTTPException(status_code=429, detail="今日浏览器操作已达上限")

    await broadcast_ws(
        {
            "type": "batch_complete",
            "total": len(results),
            "success": sum(1 for r in results if r.get("success")),
        }
    )
    return {"results": results}





@router.get("/api/companies/applied")
async def companies_applied_list(limit: int = 200):
    """列出所有已发过的公司."""
    from boss_state import list_applied_companies
    return {"companies": list_applied_companies(limit)}


# ══════════════════════════════════════
#  WebSocket
# ══════════════════════════════════════

"""jobs 域路由：搜索/扫描/详情补齐/岗位列表/候选池/微信交换等（架构重组 §4.5 P5）。

全部端点：13 条。
"""

import json
import sys
from pathlib import Path
from typing import List, Optional
from urllib.parse import urljoin

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from boss_state import (
    add_application,
    add_to_shortlist,
    clear_all_applications,
    get_application,
    get_application_by_url,
    get_setting,
    get_today_application_count,
    get_wechat_exchanges,
    is_in_shortlist,
    list_applications,
    list_shortlists,
    remove_from_shortlist,
    set_job_status,
    update_application_from_job,
    update_application_status,
)
from core.scrape import BrowserBusy, BrowserDailyLimit, browser_session
from core.text_filter import DEFAULT_TITLE_BLACKLIST, is_garbled_text
from web import deps
from web.deps import (
    CITY_MAP,
    _run_pw,
    broadcast_ws,
)

router = APIRouter(tags=["jobs"])


class SearchRequest(BaseModel):
    keyword: str = "AI Agent"
    city: str = ""
    welfare: Optional[str] = None
    limit: int = 60
    # ── 前端筛选字段 (直接接收前端实际发送的字段名和code值) ──
    # 薪资: 前端发 BOSS 薪资 code (402=3K以下, 403=3-5K, 404=5-10K, 405=10-20K, 406=20-50K, 407=50K以上)
    salary: Optional[str] = None              # BOSS 薪资 code, 如 "405"
    # 经验: 前端发 code (108=在校, 102=应届, 103=1年内, 104=1-3年, 105=3-5年, 106=5-10年, 107=10年以上)
    experience: Optional[int] = None
    # 学历: 前端发 code (209=初中及以下, 208=中专, 206=高中, 202=大专, 203=本科, 204=硕士, 205=博士)
    degree: Optional[int] = None              # 前端字段名 degree, 映射到 BOSS URL 的 edu 参数
    # 岗位类型: 前端发 "1"=全职, "2"=兼职, "3"=实习
    job_type: Optional[str] = None
    # 公司规模: code 301-306
    scale: Optional[int] = None
    # 融资阶段: 前端发 code 801-808, 映射到 BOSS URL 的 stage 参数
    stage: Optional[int] = None
    # 区县筛选: areaBusiness code
    area_business: Optional[str] = None
    # 入库前过滤: dedup_company / filter_inactive_hr 在搜索阶段就过滤掉低质岗位
    dedup_company: Optional[bool] = None
    filter_inactive_hr: Optional[bool] = None
    max_hr_inactive_days: Optional[int] = None



class ScanAndApplyRequest(BaseModel):
    greeting: Optional[str] = None
    max_pages: Optional[int] = 5
    dedup_company: Optional[bool] = True
    filter_inactive_hr: Optional[bool] = True
    max_hr_inactive_days: Optional[int] = None



class FetchDetailsRequest(BaseModel):
    """补齐岗位 JD 全文（迁移自废弃的 match_report.py 详情采集）。

    - urls 非空 → 只采指定的岗位 URL 列表（mode 被忽略）
    - urls 为空且 mode=empty（默认）→ 扫库里 description 为空的岗位补齐
    """
    urls: Optional[List[str]] = None
    mode: Optional[str] = "empty"
    limit: int = 200


class RecheckStatusRequest(BaseModel):
    """回访岗位详情页核实是否还在招（方案 2）。"""

    limit: Optional[int] = 10



class ChatSuggestionRequest(BaseModel):
    job_url: str
    job_title: Optional[str] = ""
    company: Optional[str] = ""
    description: Optional[str] = ""
    hr_name: Optional[str] = ""
    hr_title: Optional[str] = ""
    is_boss: Optional[bool] = False



def _normalize_job_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    return urljoin("https://www.zhipin.com", url)





def _search_job_payload(job: dict, application: Optional[dict] = None) -> dict:
    """统一搜索结果和数据库记录的字段名，方便前端直接渲染。"""
    application = application or {}
    breakdown = None
    raw_breakdown = application.get("match_breakdown_json")
    if raw_breakdown:
        try:
            breakdown = json.loads(raw_breakdown)
        except (TypeError, ValueError):
            breakdown = None
    return {
        "id": application.get("id"),
        "job_title": application.get("job_title") or job.get("title", ""),
        "company": application.get("company") or job.get("company", ""),
        "salary": application.get("salary") or job.get("salary", ""),
        "job_url": application.get("job_url") or _normalize_job_url(job.get("url", "")),
        "city": application.get("city") or job.get("city", ""),
        "experience": application.get("experience") or job.get("experience", ""),
        "education": application.get("education") or job.get("education", ""),
        "hr_name": application.get("hr_name") or job.get("hr_name", ""),
        "hr_title": application.get("hr_title") or job.get("hr_title", ""),
        "description": application.get("description") or job.get("description", ""),
        "status": application.get("status") or ("pending" if job.get("url") else "missing_url"),
        # V2 匹配与采集字段
        "match_score": application.get("match_score"),
        "match_breakdown": breakdown,
        "match_at": application.get("match_at"),
        "resume_id": application.get("resume_id"),
        "target_role_id": application.get("target_role_id"),
        "force_applied": application.get("force_applied") or 0,
        "force_reason": application.get("force_reason") or "",
        "collected_at": application.get("collected_at"),
        # 岗位在线状态：active 在招 / closed 已关闭 / gone 链接失效 / '' 未检测
        "job_status": application.get("job_status") or "",
        "status_checked_at": application.get("status_checked_at"),
        "closed_at": application.get("closed_at"),
    }





def _title_hit_blacklist(title: str, description: str, blacklist) -> bool:
    """检查岗位 title 或 description 是否命中黑名单关键词.

    只检查 title 即可, 不查 description (description 太长会误杀).
    """
    if not title:
        return False
    t = title.lower()
    for kw in blacklist:
        if kw and kw.lower() in t:
            return True
    return False





def _save_filtered_job(job: dict):
    """将被关键词过滤的岗位以 status='filtered' 入库，方便用户在投递记录页查看。"""
    url = job.get("url", "")
    if not url:
        return
    existing = get_application_by_url(url)
    if existing:
        # 已存在则不重复入库，但确保状态为 filtered
        if existing.get("status") != "filtered":
            update_application_status(existing["id"], "filtered")
        return
    aid = add_application(job)
    if aid:
        update_application_status(aid, "filtered")





def _load_title_blacklist() -> tuple:
    """读 settings.title_filter_keywords (逗号分隔), 合并默认黑名单.

    用户的自定义黑名单**追加**在默认之后, 不覆盖. 这样默认安全网一直生效.
    """
    custom = (get_setting("title_filter_keywords", "") or "").strip()
    custom_kws = tuple(k.strip() for k in custom.split(",") if k.strip())
    return DEFAULT_TITLE_BLACKLIST + custom_kws


# ══════════════════════════════════════
#  Pydantic Models
# ══════════════════════════════════════





@router.get("/api/jobs")
def list_jobs(status: Optional[str] = None, limit: int = 100):
    jobs = list_applications(status, limit)
    return {"jobs": jobs, "total": len(jobs)}





@router.post("/api/jobs/search")
async def search_jobs(req: SearchRequest):
    if not deps.automation or deps.automation.page is None:
        raise HTTPException(status_code=503, detail="浏览器未启动，请先到设置Tab点击「启动浏览器」")
    was_paused = deps.monitor_paused
    deps.monitor_paused = True
    try:
        city_code = CITY_MAP.get(req.city or get_setting("default_city", "全国"), "100010000")

        # ── 前端 code → boss_firefox.search() 参数映射 ──

        # job_type: 前端发 "1"=全职, "2"=兼职, "3"=实习
        # BOSS URL 的 jobType 参数用数字 code, 不是 full/part/practice
        # 直接透传数字 code, search() 内部会处理兼容
        job_type_code = req.job_type or ""

        # salary: 前端发 BOSS 薪资 code (402-407), 直接透传
        salary_code = req.salary or ""

        # degree → edu: 前端发 degree code, 映射到 search() 的 edu 参数
        # search() 内部会将 edu 映射到 BOSS URL 的 degree 参数名
        # 前端: 209=初中及以下, 208=中专, 206=高中, 202=大专, 203=本科, 204=硕士, 205=博士
        edu_code = req.degree

        # stage: 前端发 801-808, BOSS URL 的 stage 参数也是这个 code 体系
        stage_code = req.stage

        try:
            async with browser_session("search"):
                jobs = await _run_pw(
                    deps.automation.search,
                    req.keyword, city_code,
                    job_type=job_type_code,
                    salary=salary_code,
                    experience=req.experience,
                    edu=edu_code,
                    scale=req.scale,
                    stage=stage_code,
                    area_business=req.area_business or "",
                    limit=req.limit or 0,
                )
        except BrowserBusy:
            raise HTTPException(status_code=409, detail="浏览器正忙，请稍后重试（其他操作进行中）")
        except BrowserDailyLimit:
            raise HTTPException(status_code=429, detail="今日浏览器操作已达上限")
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"搜索失败: {e}")

        # 福利筛选
        if req.welfare:
            welfare_kw = [w.strip() for w in req.welfare.split(",") if w.strip()]
            jobs = deps.automation._filter_by_welfare(jobs, welfare_kw)

        # BUG-027 修复: 在入库前, 用去重 + HR 活跃度过滤低质岗位
        dedup = req.dedup_company if req.dedup_company is not None else (
            get_setting("dedup_company_by_default", "true") == "true"
        )
        filter_inactive = req.filter_inactive_hr if req.filter_inactive_hr is not None else (
            get_setting("filter_inactive_hr", "true") == "true"
        )
        max_inactive = req.max_hr_inactive_days or int(get_setting("max_hr_inactive_days", "7"))

        if dedup or filter_inactive:
            from boss_state import has_company_been_applied
            filtered = []
            skipped_company = 0
            skipped_inactive = 0
            for j in jobs:
                if dedup and (j.get("company") or j.get("company_id")):
                    chk = has_company_been_applied(j.get("company", ""), j.get("company_id", ""))
                    if chk["applied"]:
                        skipped_company += 1
                        continue
                if filter_inactive:
                    days = j.get("hr_active_days", -1)
                    if isinstance(days, int) and days >= 0 and days > max_inactive:
                        skipped_inactive += 1
                        continue
                filtered.append(j)
            jobs = filtered
        else:
            skipped_company = 0
            skipped_inactive = 0

        # BUG-028 修复: 入库前 title 关键词黑名单 + 名称乱码兜底
        # 命中黑名单的岗位以 status='filtered' 入库，可在投递记录页查看
        blacklist = _load_title_blacklist()
        filtered2 = []
        skipped_keyword = 0
        skipped_garbled = 0
        for j in jobs:
            t = j.get("title", "") or ""
            if is_garbled_text(t):
                skipped_garbled += 1
                # 乱码岗位不入库，直接丢弃
                continue
            if _title_hit_blacklist(t, j.get("description", ""), blacklist):
                skipped_keyword += 1
                # 关键词命中 → 入库为 filtered，方便用户查看
                j["url"] = _normalize_job_url(j.get("url", ""))
                if j.get("url"):
                    _save_filtered_job(j)
                continue
            filtered2.append(j)
        jobs = filtered2

        saved_ids = []
        result_jobs = []
        restored_count = 0
        for j in jobs:
            j["url"] = _normalize_job_url(j.get("url", ""))
            if j.get("url"):
                # 记录"该岗位用哪个 kw 搜出来的", 报告层按 kw 隔离分析
                j["search_kw"] = (req.keyword or "").strip()
                existing = get_application_by_url(j["url"])
                if existing:
                    # 若之前被关键词过滤为 filtered，现在不再匹配过滤条件 → 恢复为 pending
                    if existing.get("status") == "filtered":
                        update_application_status(existing["id"], "pending")
                        existing["status"] = "pending"
                        restored_count += 1
                    updated = update_application_from_job(existing["id"], j) or existing
                    saved_ids.append(updated["id"])
                    result_jobs.append(_search_job_payload(j, updated))
                else:
                    aid = add_application(j)
                    if aid:
                        saved_ids.append(aid)
                        result_jobs.append(_search_job_payload(j, get_application(aid)))
                    else:
                        result_jobs.append(_search_job_payload(j))
            else:
                result_jobs.append(_search_job_payload(j))

        await broadcast_ws(
            {
                "type": "search_complete",
                "keyword": req.keyword,
                "city": req.city,
                "found": len(jobs),
            }
        )
        return {
            "jobs_found": len(jobs),
            "saved": len(saved_ids),
            "restored_from_filtered": restored_count,
            "skipped_company": skipped_company,
            "skipped_inactive_hr": skipped_inactive,
            "skipped_keyword": skipped_keyword,
            "skipped_garbled": skipped_garbled,
            "empty_reason": (getattr(deps.automation, "last_search_issue", "") if not jobs else ""),
            "jobs": result_jobs,
        }
    finally:
        deps.monitor_paused = was_paused





@router.get("/api/jobs/{job_id}")
def get_job(job_id: int):
    job = get_application(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="岗位不存在")
    return {"job": job}





@router.post("/api/jobs/{job_id}/skip")
async def skip_job(job_id: int):
    update_application_status(job_id, "skipped")
    await broadcast_ws({"type": "job_updated", "job_id": job_id, "status": "skipped"})
    return {"status": "ok"}


# ══════════════════════════════════════
#  投递
# ══════════════════════════════════════





@router.post("/api/jobs/scan")
async def scan_current_page():
    """扫描当前BOSS搜索结果页面，提取所有可见岗位，保存到数据库并返回。"""
    if not deps.automation or deps.automation.page is None:
        raise HTTPException(status_code=503, detail="浏览器未启动，请先到设置Tab点击「启动浏览器」")

    try:
        async with browser_session("scan"):
            jobs = await _run_pw(deps.automation.scan_current_page)
    except BrowserBusy:
        raise HTTPException(status_code=409, detail="浏览器正忙，请稍后重试")
    except BrowserDailyLimit:
        raise HTTPException(status_code=429, detail="今日浏览器操作已达上限")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"扫描失败: {e}")

    # 扫描当前BOSS搜索结果页面，URL 通常带 ?query=xxx, 把它当成 search_kw
    # 抽不到(比如手动打开某个公司页)就空着, 后面报告层走反推兜底
    page_kw = ""
    try:
        from urllib.parse import parse_qs, urlparse
        qs = parse_qs(urlparse(deps.automation.page.url or "").query)
        page_kw = (qs.get("query") or [""])[0].strip()
    except Exception:
        pass

    saved_ids = []
    result_jobs = []
    for j in jobs:
        j["url"] = _normalize_job_url(j.get("url", ""))
        if j.get("url"):
            j["search_kw"] = page_kw
            existing = get_application_by_url(j["url"])
            if existing:
                updated = update_application_from_job(existing["id"], j) or existing
                saved_ids.append(updated["id"])
                result_jobs.append(_search_job_payload(j, updated))
            else:
                aid = add_application(j)
                if aid:
                    saved_ids.append(aid)
                    result_jobs.append(_search_job_payload(j, get_application(aid)))
                else:
                    result_jobs.append(_search_job_payload(j))
        else:
            result_jobs.append(_search_job_payload(j))

    await broadcast_ws(
        {
            "type": "scan_complete",
            "found": len(jobs),
            "saved": len(saved_ids),
        }
    )
    return {"jobs_found": len(jobs), "saved": len(saved_ids), "jobs": result_jobs}





@router.post("/api/jobs/scan-and-apply")
async def scan_and_apply(req: ScanAndApplyRequest = ScanAndApplyRequest()):
    """扫描当前页面 N 页全部岗位 → 一键批量投递 (BUG-005 修复).

    - max_pages: 最多翻几页 (含当前页), 默认 5
    - dedup_company: 跳过已发公司
    - filter_inactive_hr: 跳过 HR 长时间不活跃
    - 服务端闸门：每页卡片先入库，再逐条过 verify_apply_gate（未评估/低于门槛不投递），
      被拦截计入 total_blocked 并在 blocked 里回传原因（与单投/apply-batch 同一套规则）
    """
    if not deps.automation:
        raise HTTPException(status_code=503, detail="浏览器未启动")

    from web.gate import verify_apply_gate

    daily_limit = int(get_setting("daily_apply_limit", "15"))
    if get_today_application_count() >= daily_limit:
        raise HTTPException(status_code=429, detail="已达到今日投递上限")

    max_pages = max(1, min(int(req.max_pages or 5), 20))  # 1-20 页封顶
    blocked: List[dict] = []

    def _ensure_in_db(cards):
        # 卡片默认不入库；先入库闸门才能按 job_url 查到匹配分与绑定目标
        for j in cards:
            url = _normalize_job_url(j.get("url", ""))
            if not url:
                continue
            j["url"] = url
            if not get_application_by_url(url):
                add_application(j)

    def _gate(url, card=None):
        if not url:
            return False
        try:
            verify_apply_gate(url)
            return True
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
            blocked.append({"job_url": url, **detail})
            return False

    try:
        async with browser_session("scan-and-apply"):
            result = await _run_pw(
                deps.automation.scan_and_apply_all_pages,
                max_pages=max_pages,
                greeting=req.greeting,
                dedup_company=req.dedup_company if req.dedup_company is not None else True,
                filter_inactive_hr=req.filter_inactive_hr if req.filter_inactive_hr is not None else True,
                gate=_gate,
                on_scanned=_ensure_in_db,
            )
    except BrowserBusy:
        raise HTTPException(status_code=409, detail="浏览器正忙，请稍后重试")
    except BrowserDailyLimit:
        raise HTTPException(status_code=429, detail="今日浏览器操作已达上限")
    result = dict(result or {})
    # 以闸门实际拦截明细为准（自动化层若未计数或计数偏差，明细数量更可信）
    result["total_blocked"] = max(int(result.get("total_blocked") or 0), len(blocked))
    result["blocked"] = blocked
    await broadcast_ws(
        {
            "type": "scan_apply_complete",
            "scanned": result.get("total_scanned", 0),
            "applied": result.get("total_applied", 0),
            "pages_processed": result.get("pages_processed", 0),
            "skipped_company": result.get("total_skipped_company", 0),
            "skipped_inactive_hr": result.get("total_skipped_inactive_hr", 0),
            "blocked": result.get("total_blocked", 0),
        }
    )
    return result





@router.post("/api/jobs/fetch-details")
async def fetch_job_details(req: FetchDetailsRequest):
    """补齐岗位 JD 全文（迁移自废弃的 match_report.py 详情采集）。

    全程占用浏览器锁（browser_session），与其他浏览器操作互斥；
    每个 URL 经 automation.fetch_detail 打开详情页补 JD + HR 信息，内部已做拟人化停顿。
    - urls 非空：只采指定 URL；
    - 否则 mode=empty（默认）：扫库里 description 为空的岗位补齐（上限 limit）。
    """
    if not deps.automation or deps.automation.page is None:
        raise HTTPException(status_code=503, detail="浏览器未启动，请先到设置Tab点击「启动浏览器」")

    urls: List[str] = []
    if req.urls:
        urls = [u.strip() for u in req.urls if u and u.strip()]
    elif (req.mode or "empty") == "empty":
        # 取较多样本再过滤空 JD，避免 LIMIT 太小漏采
        rows = list_applications(limit=(req.limit or 200) * 4 or 800)
        urls = [
            j["job_url"] for j in rows
            if j.get("job_url") and not (j.get("description") or "").strip()
        ][: req.limit or 200]
    if not urls:
        return {"fetched": 0, "updated": 0, "failed": [], "message": "无待补齐 JD 的岗位"}

    updated = 0
    failed: List[dict] = []
    try:
        async with browser_session("fetch-details"):
            for url in urls:
                try:
                    d = await _run_pw(deps.automation.fetch_detail, url)
                    d = d or {}
                    existing = get_application_by_url(url)
                    if existing and d.get("login_required"):
                        failed.append({"url": url, "error": "登录态已失效，请重新扫码登录"})
                        continue
                    # 无论是否取到正文都回写岗位在线状态（已关闭 / 404 岗位也要标记）
                    status = (d.get("job_status") or "").strip()
                    if existing and status in ("active", "closed", "gone"):
                        set_job_status(existing["id"], status)
                    desc = (d.get("jd_text") or d.get("description") or "").strip()
                    if desc and existing:
                        update_application_from_job(
                            existing["id"],
                            {
                                "description": desc,
                                "jd_keywords": d.get("jd_keywords") or [],
                                "hr_name": d.get("hr_name", ""),
                                "hr_title": d.get("hr_title", ""),
                                "hr_active_label": d.get("hr_active_label", ""),
                                "hr_active_days": d.get("hr_active_days", -1),
                            },
                        )
                        updated += 1
                except Exception as e:
                    failed.append({"url": url, "error": str(e)[:200]})
    except BrowserBusy:
        raise HTTPException(status_code=409, detail="浏览器正忙，请稍后重试（其他操作进行中）")
    except BrowserDailyLimit:
        raise HTTPException(status_code=429, detail="今日浏览器操作已达上限")
    return {
        "fetched": len(urls),
        "updated": updated,
        "failed": failed,
        "message": (
            f"已补齐 {updated}/{len(urls)} 个岗位 JD"
            + (f"，{len(failed)} 个失败" if failed else "")
        ),
    }


@router.post("/api/jobs/recheck-status")
async def recheck_job_status_route(req: Optional[RecheckStatusRequest] = None):
    """回访岗位详情页核实是否还在招（方案 2）。

    默认一批 10 条；人工触发只跳过 1 小时最小间隔，每日上限 30 条仍生效；
    状态写回 job_status / status_checked_at / closed_at。
    """
    if not deps.automation or deps.automation.page is None:
        raise HTTPException(status_code=503, detail="浏览器未启动，请先到设置Tab点击「启动浏览器」")
    limit = max(1, min(int((req.limit if req else 10) or 10), 30))
    from web import target_jobs

    res = await target_jobs.recheck_job_status(limit=limit, force=True)
    if res.get("skipped") == "browser_busy":
        raise HTTPException(status_code=409, detail="浏览器正忙，请稍后重试（其他操作进行中）")
    if res.get("skipped") == "daily_limit":
        raise HTTPException(status_code=429, detail="今日浏览器操作已达上限")
    return res





@router.post("/api/jobs/chat-suggestion")
async def chat_suggestion(req: ChatSuggestionRequest):
    """根据岗位JD + HR信息生成沟通建议（24h DB 缓存）。"""
    import datetime

    from boss_state import get_db

    desc = req.description or ""
    title = req.job_title or ""
    company = req.company or ""
    hr_name = req.hr_name or ""
    hr_title = req.hr_title or ""
    is_boss = req.is_boss or False

    if not desc and req.job_url:
        existing = get_application_by_url(req.job_url)
        if existing:
            desc = existing.get("description") or desc
            title = title or existing.get("job_title", "")
            company = company or existing.get("company", "")
            hr_name = hr_name or existing.get("hr_name", "")
            hr_title = hr_title or existing.get("hr_title", "")

    db = get_db()
    row = db.execute(
        "SELECT chat_suggestion_result, chat_suggestion_at FROM applications WHERE job_url=?",
        (req.job_url,),
    ).fetchone()
    if row and row["chat_suggestion_result"] and row["chat_suggestion_at"]:
        try:
            t = datetime.datetime.fromisoformat(row["chat_suggestion_at"])
            if (datetime.datetime.now() - t).total_seconds() < 86400:
                cached = json.loads(row["chat_suggestion_result"])
                cached["_cached"] = True
                cached["_cached_at"] = row["chat_suggestion_at"]
                return cached
        except Exception:
            pass

    resume = get_setting("resume_summary", "")
    boss_hint = "对方很可能是公司老板/法人本人，语气要更诚意、更直接" if is_boss else ""
    hr_ctx = f"HR姓名: {hr_name}" + (f"，头衔: {hr_title}" if hr_title else "")
    if is_boss and hr_name:
        hr_ctx += f"（⚠ {hr_name}是公司法人/老板）"

    resume_block = (
        "## 求职者简历摘要\n" + resume[:1500]
        if resume and len(resume.strip()) > 5
        else ""
    )
    boss_line = ("- " + boss_hint) if boss_hint else ""

    prompt = f"""你是求职沟通教练，帮求职者生成和 HR 的沟通策略。

## 岗位信息
- 公司: {company}
- 职位: {title}
- JD: {desc[:2000]}

## HR 信息
- {hr_ctx}
{boss_line}

{resume_block}

## 输出格式（严格JSON）
{{{{
  "icebreaker": "一句自然的第一句话打招呼（10-25字）",
  "chat_topics": [
    {{{{"topic": "话题方向", "angle": "怎么说", "example": "具体话术示例"}}}}
  ],
  "avoid": ["千万别说的话/踩雷点"],
  "follow_up": "如果对方不回复，怎么优雅跟进的话术",
  "close_deal": "如何引导到面试/后续的话术",
  "tone_tip": "整体沟通风格建议（1-2句）"
}}}}

## 原则
1. 打招呼语必须紧扣JD内容
2. 不要列技能清单
3. 避免过于卑微或过于自信
4. 用简体中文"""

    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "interview"))
        from llm_client import llm_chat_deepseek

        raw = llm_chat_deepseek(
            [{"role": "user", "content": prompt}],
            system_prompt="你是求职沟通教练，输出严格JSON，用简体中文。",
            temperature=0.6,
        )
        result = json.loads(raw.strip().strip("`").strip("json").strip())
        try:
            db.execute(
                "UPDATE applications SET chat_suggestion_result=?, chat_suggestion_at=CURRENT_TIMESTAMP WHERE job_url=?",
                (json.dumps(result, ensure_ascii=False), req.job_url),
            )
            db.commit()
        except Exception:
            pass
        return result
    except Exception as e:
        return {"error": f"沟通建议生成失败: {e}", "icebreaker": "", "chat_topics": [], "avoid": []}



# ══════════════════════════════════════
#  候选池
# ══════════════════════════════════════





@router.get("/api/shortlists")
def get_shortlists():
    return {"shortlists": list_shortlists()}





@router.post("/api/shortlists")
def add_shortlist(req: dict = {}):
    url = req.get("job_url", "")
    if not url:
        raise HTTPException(status_code=400, detail="缺少 job_url")
    if is_in_shortlist(url):
        return {"status": "already_exists"}
    sid = add_to_shortlist(
        url,
        req.get("title", ""),
        req.get("company", ""),
        req.get("salary", ""),
        req.get("city", ""),
        req.get("note", ""),
    )
    if sid:
        return {"status": "ok", "id": sid}
    return {"status": "duplicate"}





@router.delete("/api/shortlists/{sid}")
def remove_shortlist(sid: int):
    remove_from_shortlist(sid)
    return {"status": "ok"}


# ══════════════════════════════════════
#  会话 & 聊天
# ══════════════════════════════════════





@router.get("/api/wechat-exchanges")
def list_wechat_exchanges():
    """返回所有已获取到 HR 微信号的会话。"""
    records = get_wechat_exchanges()
    return {"exchanges": records}





@router.post("/api/applications/clear")
async def api_clear_applications():
    """一键清空所有岗位列表（含收藏）。"""
    deleted = clear_all_applications()
    await broadcast_ws({"type": "applications_cleared"})
    return {"success": True, "deleted": deleted}

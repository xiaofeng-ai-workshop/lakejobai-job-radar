"""目标岗位业务服务：定时采集、单 JD 匹配算分、画像快照与周期评估。

被两类调用方复用：
- Web 路由（手动「立即采集一次」「生成画像快照」「复评」）；
- 进程内调度器（`web.scheduler` 到期触发）。
"""

import json
from datetime import datetime

import boss_state as bs
from core import matcher
from core.jd_text import parse_keywords
from core.profile import build_snapshot, diff_profiles, render_report_markdown
from core.scrape import BrowserBusy, BrowserDailyLimit, browser_session
from core.text_filter import DEFAULT_TITLE_BLACKLIST, is_garbled_text
from web import deps
from web.deps import CITY_MAP

INGEST_LIMIT_DEFAULT = 60
DETAIL_LIMIT_DEFAULT = 15
# 采集返回这些提示说明登录态/风控有问题：暂停该目标（不消耗后续窗口）并在结果里带出原因
_PAUSE_ISSUES = ("登录", "安全验证", "验证码", "频繁", "限流")


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def resolve_resume_for_role(role: dict):
    """目标绑定的简历版本；未绑定则回退默认通用简历。"""
    if role and role.get("resume_id"):
        resume = bs.get_resume(int(role["resume_id"]))
        if resume:
            return resume
    return bs.get_default_resume()


def _job_filters():
    custom = (bs.get_setting("title_filter_keywords", "") or "").strip()
    custom_kws = tuple(k.strip() for k in custom.split(",") if k.strip())
    return DEFAULT_TITLE_BLACKLIST + custom_kws


def score_application(app: dict, resume: dict, target_role_id=None, force_refresh: bool = False) -> dict:
    """对单条岗位按指定简历算 L2 匹配分并落库（命中缓存 0 次大模型调用）。"""
    if not app:
        return {"skipped": "no_application"}
    if not resume:
        return {"skipped": "no_resume"}
    jd = (app.get("description") or "").strip()
    if len(jd) < 20:
        return {"skipped": "no_jd"}
    resume_text = (resume.get("text_content") or "").strip()
    if len(resume_text) < 20:
        return {"skipped": "empty_resume_text"}

    key = matcher.match_cache_key(
        app.get("job_url") or "",
        resume["id"],
        resume.get("text_hash") or "",
        matcher.jd_hash(jd, parse_keywords(app.get("jd_keywords"))),
    )
    if (
        not force_refresh
        and app.get("match_score") is not None
        and app.get("match_cache_key") == key
        and app.get("resume_id") == resume["id"]
    ):
        try:
            cached = json.loads(app.get("match_breakdown_json") or "{}")
        except (TypeError, ValueError):
            cached = {}
        cached["_cached"] = True
        return cached

    breakdown = matcher.compute_match_breakdown(
        resume_text,
        jd,
        job_title=app.get("job_title") or "",
        company=app.get("company") or "",
        jd_keywords=parse_keywords(app.get("jd_keywords")),
    )
    bs.set_application_match(
        app["id"],
        breakdown["match_score"],
        json.dumps(breakdown, ensure_ascii=False),
        key,
        resume["id"],
        target_role_id=target_role_id if target_role_id is not None else app.get("target_role_id"),
    )
    breakdown["_cached"] = False
    return breakdown


def score_target_applications(role: dict, limit: int = 30, force_refresh: bool = False) -> dict:
    """对目标下待投递岗位按绑定简历复评（简历版本变化后分数自动刷新）。"""
    resume = resolve_resume_for_role(role)
    if not resume:
        return {"scored": 0, "skipped": 0, "errors": 0, "reason": "no_resume"}
    scored = skipped = errors = 0
    rows = bs.list_applications("pending", limit=limit)
    for app in rows:
        if role.get("id") and app.get("target_role_id") not in (None, role.get("id")):
            continue
        try:
            res = score_application(app, resume, target_role_id=role.get("id"), force_refresh=force_refresh)
        except Exception as exc:  # 单条失败不拖垮整批复评
            errors += 1
            print(f"[match] 复评失败 app={app.get('id')} err={exc}")
            continue
        if res.get("skipped"):
            skipped += 1
        else:
            scored += 1
    return {"scored": scored, "skipped": skipped, "errors": errors, "resume_id": resume["id"]}


def evaluate_target(role: dict) -> dict:
    """生成该目标的一份画像快照，并按绑定简历算 L3 契合度与相邻快照差异。"""
    snapshot = build_snapshot(role)
    prev = bs.get_latest_profile(role["id"])

    fit_fields = {}
    resume = resolve_resume_for_role(role)
    if resume and (resume.get("text_content") or "").strip():
        cache_key = matcher.fit_cache_key(
            role["id"],
            resume.get("text_hash") or "",
            matcher.sample_hash(snapshot["skills_json"], snapshot["salary_band_json"], snapshot["sample_size"]),
        )
        if prev and prev.get("fit_cache_key") == cache_key and prev.get("fit_score") is not None:
            fit_fields = {
                "fit_score": prev.get("fit_score"),
                "fit_resume_id": prev.get("fit_resume_id"),
                "fit_report_json": prev.get("fit_report_json") or "",
                "fit_cache_key": cache_key,
            }
        else:
            try:
                fit = matcher.score_profile_fit(resume.get("text_content") or "", snapshot)
                fit_fields = {
                    "fit_score": fit["fit_score"],
                    "fit_resume_id": resume["id"],
                    "fit_report_json": json.dumps(fit, ensure_ascii=False),
                    "fit_cache_key": cache_key,
                }
            except Exception as exc:
                print(f"[profile] 画像契合度计算失败 target={role.get('id')} err={exc}")

    data = dict(snapshot)
    data.update(fit_fields)
    data["target_role_id"] = role["id"]
    profile_id = bs.add_profile_snapshot(data)
    curr = bs.get_profile(profile_id)
    diff = diff_profiles(prev, curr) if prev else None
    bs.update_target_role(role["id"], {"last_eval_at": _now_str()})
    return {
        "profile": curr,
        "diff": diff,
        "report_markdown": render_report_markdown(curr, diff),
        "prev_profile_id": prev["id"] if prev else None,
    }


async def collect_target(role: dict, automation=None) -> dict:
    """按目标配置执行一次采集 + 入库 + 打分（不自动投递）。

    - 浏览器未就绪：跳过并记日志；
    - 浏览器正忙（其他操作占用会话锁）：跳过本轮，不排队堆积；
    - 采集后仅打分入队，不触发投递。
    """
    auto = automation if automation is not None else deps.automation
    if auto is None or getattr(auto, "page", None) is None:
        print(f"[scheduler] 跳过采集 target={role.get('id')}: 浏览器未启动")
        return {"skipped": "browser_not_ready", "saved": 0, "scored": 0}

    keyword = (role.get("keyword") or "").strip()
    city = role.get("city") or bs.get_setting("default_city", "全国")
    city_code = CITY_MAP.get(city, "100010000")
    try:
        filters = json.loads(role.get("filters_json") or "{}")
    except (TypeError, ValueError):
        filters = {}

    was_paused = deps.monitor_paused
    deps.monitor_paused = True
    try:
        try:
            async with browser_session("scheduler-collect"):
                jobs = await deps._run_pw(
                    auto.search,
                    keyword,
                    city_code,
                    job_type=filters.get("job_type") or "",
                    salary=filters.get("salary") or "",
                    experience=filters.get("experience"),
                    edu=filters.get("degree"),
                    scale=filters.get("scale"),
                    stage=filters.get("stage"),
                    area_business=filters.get("area_business") or "",
                    limit=int(role.get("limit") or INGEST_LIMIT_DEFAULT),
                )
        except BrowserBusy:
            print(f"[scheduler] 跳过采集 target={role.get('id')}: 浏览器正忙")
            return {"skipped": "browser_busy", "saved": 0, "scored": 0}
        except BrowserDailyLimit:
            print(f"[scheduler] 跳过采集 target={role.get('id')}: 今日浏览器操作已达上限")
            return {"skipped": "daily_limit", "saved": 0, "scored": 0}
    finally:
        deps.monitor_paused = was_paused

    # 登录失效 / 安全验证：暂停该目标并提示重登，避免空转消耗后续窗口
    issue = (getattr(auto, "last_search_issue", "") or "").strip()
    if issue and any(k in issue for k in _PAUSE_ISSUES):
        print(f"[scheduler] 暂停采集 target={role.get('id')}: {issue}")
        bs.update_target_role(role["id"], {"collect_enabled": 0})
        return {"skipped": "login_required", "message": issue, "saved": 0, "scored": 0, "jd_filled": 0}

    blacklist = _job_filters()
    dedup = filters.get("dedup_company")
    dedup = True if dedup is None else bool(dedup)
    filter_inactive = filters.get("filter_inactive_hr")
    filter_inactive = True if filter_inactive is None else bool(filter_inactive)
    max_inactive = int(filters.get("max_hr_inactive_days") or bs.get_setting("max_hr_inactive_days", "7"))

    from urllib.parse import urljoin

    saved_ids, filtered_cnt = [], 0
    for job in jobs:
        title = (job.get("title") or "").strip()
        if is_garbled_text(title):
            filtered_cnt += 1
            continue
        if any(kw and kw.lower() in title.lower() for kw in blacklist):
            filtered_cnt += 1
            continue
        if dedup and (job.get("company") or job.get("company_id")):
            if bs.has_company_been_applied(job.get("company", ""), job.get("company_id", ""))["applied"]:
                filtered_cnt += 1
                continue
        days = job.get("hr_active_days", -1)
        if filter_inactive and isinstance(days, int) and days >= 0 and days > max_inactive:
            filtered_cnt += 1
            continue
        url = urljoin("https://www.zhipin.com", (job.get("url") or "").strip())
        if not url:
            continue
        job["url"] = url
        job["search_kw"] = keyword
        existing = bs.get_application_by_url(url)
        if existing:
            bs.update_application_from_job(existing["id"], job)
            bs.mark_collected(existing["id"], role["id"])
            saved_ids.append(existing["id"])
        else:
            aid = bs.add_application(job)
            if aid:
                bs.mark_collected(aid, role["id"])
                saved_ids.append(aid)

    # 补 JD 正文：搜索/采集只给卡片信息，不补 JD 则 L2 打分与画像样本都拿不到输入
    jd_filled = 0
    pending_ids = [
        i for i in saved_ids if not ((bs.get_application(i) or {}).get("description") or "").strip()
    ][:DETAIL_LIMIT_DEFAULT]
    if pending_ids and hasattr(auto, "fetch_detail"):
        try:
            async with browser_session("scheduler-details"):
                for app_id in pending_ids:
                    app = bs.get_application(app_id)
                    url = (app or {}).get("job_url") or ""
                    if not url:
                        continue
                    try:
                        d = await deps._run_pw(auto.fetch_detail, url)
                    except (BrowserBusy, BrowserDailyLimit) as exc:
                        print(f"[scheduler] 补 JD 中断: {exc}")
                        break
                    except Exception as exc:
                        print(f"[scheduler] 补 JD 失败 app={app_id} err={exc}")
                        continue
                    d = d or {}
                    # 顺带回写岗位在线状态（active/closed/gone），关闭岗位后续不回访、不再投
                    status = (d.get("job_status") or "").strip()
                    if status in ("active", "closed", "gone"):
                        bs.set_job_status(app_id, status)
                    desc = (d.get("jd_text") or d.get("description") or "").strip()
                    if desc:
                        bs.update_application_from_job(
                            app_id,
                            {
                                "description": desc,
                                "jd_keywords": d.get("jd_keywords") or [],
                                "hr_name": d.get("hr_name", ""),
                                "hr_title": d.get("hr_title", ""),
                                "hr_active_label": d.get("hr_active_label", ""),
                                "hr_active_days": d.get("hr_active_days", -1),
                            },
                        )
                        jd_filled += 1
        except BrowserBusy:
            print("[scheduler] 补 JD 跳过：浏览器正忙")

    scored = 0
    resume = resolve_resume_for_role(role)
    if resume:
        for app_id in saved_ids[:30]:
            app = bs.get_application(app_id)
            if not app or (app.get("description") or "").strip() == "":
                continue
            try:
                res = score_application(app, resume, target_role_id=role["id"])
                if not res.get("skipped"):
                    scored += 1
            except Exception as exc:
                print(f"[scheduler] 打分失败 app={app_id} err={exc}")

    bs.update_target_role(role["id"], {"last_collect_at": _now_str()})
    print(f"[scheduler] 采集完成 target={role['id']} keyword={keyword} saved={len(saved_ids)} scored={scored}")
    return {
        "skipped": "",
        "saved": len(saved_ids),
        "jd_filled": jd_filled,
        "scored": scored,
        "filtered": filtered_cnt,
        "jobs": len(jobs),
    }


# ── 岗位关闭回访（方案 2）：每批最多 10 条、每日上限 30 条、非手动至少间隔 1 小时 ──
STATUS_RECHECK_BATCH = 10
STATUS_RECHECK_DAILY_CAP = 30
STATUS_RECHECK_MIN_INTERVAL_SEC = 3600
STATUS_RECHECK_STALE_DAYS = 3


async def recheck_job_status(limit: int = STATUS_RECHECK_BATCH, force: bool = False, automation=None) -> dict:
    """回访候选岗位详情页，核实是否还在招并写入 job_status / status_checked_at / closed_at。

    - 候选：未关闭 + pending/applied/replied/interview + 从未查或超 3 天未查（最久未查优先）
    - 调度器调用 force=False：受每日 30 条上限与 1 小时最小间隔约束；
    - 手动路由调用 force=True：只跳过最小间隔，每日上限依然生效。
    """
    auto = automation or deps.automation
    if not auto or getattr(auto, "page", None) is None:
        return {"checked": 0, "skipped": "browser_not_ready", "message": "浏览器未启动"}

    today = datetime.now().strftime("%Y-%m-%d")
    used = int(bs.get_setting("status_recheck_count", "0") or 0) if bs.get_setting("status_recheck_day", "") == today else 0
    if used >= STATUS_RECHECK_DAILY_CAP:
        return {
            "checked": 0,
            "skipped": "daily_cap",
            "daily_used": used,
            "daily_cap": STATUS_RECHECK_DAILY_CAP,
            "message": f"今日已回访 {used}/{STATUS_RECHECK_DAILY_CAP} 条，达上限",
        }
    if not force:
        last_raw = bs.get_setting("status_recheck_at", "")
        if last_raw:
            try:
                elapsed = (datetime.now() - datetime.strptime(last_raw, "%Y-%m-%d %H:%M:%S")).total_seconds()
                if elapsed < STATUS_RECHECK_MIN_INTERVAL_SEC:
                    return {
                        "checked": 0,
                        "skipped": "too_soon",
                        "next_in_sec": int(STATUS_RECHECK_MIN_INTERVAL_SEC - elapsed),
                    }
            except ValueError:
                pass

    take = max(0, min(int(limit or STATUS_RECHECK_BATCH), STATUS_RECHECK_DAILY_CAP - used))
    rows = bs.list_jobs_for_status_recheck(stale_days=STATUS_RECHECK_STALE_DAYS, limit=take)
    if not rows:
        return {
            "checked": 0,
            "active": 0,
            "closed": 0,
            "gone": 0,
            "failed": 0,
            "remaining": STATUS_RECHECK_DAILY_CAP - used,
            "daily_cap": STATUS_RECHECK_DAILY_CAP,
            "message": "没有待回访的岗位",
        }

    stats = {"checked": 0, "active": 0, "closed": 0, "gone": 0, "failed": 0, "login_required": False}
    try:
        async with browser_session("recheck-status"):
            for app in rows:
                url = (app.get("job_url") or "").strip()
                if not url:
                    continue
                try:
                    d = await deps._run_pw(auto.fetch_detail, url)
                except (BrowserBusy, BrowserDailyLimit):
                    raise
                except Exception as exc:
                    stats["failed"] += 1
                    print(f"[recheck-status] 回访失败 app={app.get('id')} err={exc}")
                    continue
                d = d or {}
                if d.get("login_required"):
                    stats["login_required"] = True
                    break
                status = (d.get("job_status") or "").strip()
                if status in ("active", "closed", "gone"):
                    bs.set_job_status(app["id"], status)
                    stats[status] += 1
                else:
                    stats["failed"] += 1
                stats["checked"] += 1
    except BrowserBusy:
        return {"checked": 0, "skipped": "browser_busy", "message": "浏览器正忙，请稍后重试"}
    except BrowserDailyLimit:
        return {"checked": 0, "skipped": "daily_limit", "message": "今日浏览器操作已达上限"}

    used += stats["checked"]
    bs.set_setting("status_recheck_day", today)
    bs.set_setting("status_recheck_count", str(used))
    bs.set_setting("status_recheck_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    stats["remaining"] = max(0, STATUS_RECHECK_DAILY_CAP - used)
    stats["daily_cap"] = STATUS_RECHECK_DAILY_CAP
    if stats["login_required"]:
        stats["message"] = "登录态已失效，已停止回访，请重新扫码登录"
    else:
        stats["message"] = (
            f"回访 {stats['checked']} 条：在招 {stats['active']}、已关闭 {stats['closed']}、链接失效 {stats['gone']}"
            + (f"、无法判断 {stats['failed']}" if stats["failed"] else "")
            + f"（今日 {used}/{STATUS_RECHECK_DAILY_CAP}）"
        )
    return stats

"""进程内轻量调度器：定时采集 + 周期评估（方案 §2/§4 流程 B、C）。

- 与手动搜索/投递共用浏览器单例与会话锁，忙时跳过本轮并记日志，不排队堆积；
- 显式启用目标岗位 = 授予周期采集授权；停用即撤回；
- 采集后只打分入队，不自动投递；
- 停机不补跑：到期判定只认「当前时间之后的下一个窗口」（core.scheduler）。
"""

import asyncio
import traceback
from datetime import datetime

import boss_state as bs
from core.scheduler import collect_state, eval_state
from web import target_jobs

_state = {
    "loop_running": False,
    "last_tick_at": None,
    "last_results": [],
}

TICK_INTERVAL_SEC = 60


def get_status() -> dict:
    now = datetime.now()
    targets = []
    for role in bs.list_target_roles():
        from core.scheduler import next_collect_at, next_eval_at

        targets.append(
            {
                "id": role["id"],
                "keyword": role.get("keyword"),
                "collect_enabled": bool(role.get("collect_enabled")),
                "next_collect_at": (next_collect_at(role, now) or None),
                "next_eval_at": (next_eval_at(role, now) or None),
                "last_collect_at": role.get("last_collect_at"),
                "last_eval_at": role.get("last_eval_at"),
            }
        )
    for t in targets:
        for k in ("next_collect_at", "next_eval_at"):
            if t[k] is not None:
                t[k] = t[k].strftime("%Y-%m-%d %H:%M")
    return {
        "running": _state["loop_running"],
        "last_tick_at": _state["last_tick_at"],
        "last_results": _state["last_results"],
        "targets": targets,
    }


async def scheduler_tick(
    now: datetime = None, collect_fn=None, eval_fn=None, automation=None, recheck_fn=None
) -> list:
    """执行一轮到期检查；返回本轮处理结果（供路由手动触发与单测注入 mock）。"""
    now = now or datetime.now()
    collect_fn = collect_fn or (lambda role: target_jobs.collect_target(role, automation=automation))
    eval_fn = eval_fn or target_jobs.evaluate_target

    results = []
    for role in bs.list_target_roles():
        if (role.get("status") or "active") != "active":
            continue
        c_state, _ = collect_state(role, now)
        if c_state == "missed":
            # 停机期间错过的窗口不补跑：只推进时间戳并记日志，按下一个窗口执行
            print(f"[scheduler] 跳过采集 target={role['id']}: 停机错过窗口，不补跑")
            bs.update_target_role(role["id"], {"last_collect_at": now.strftime("%Y-%m-%d %H:%M:%S")})
            results.append({"type": "collect", "target_role_id": role["id"], "skipped": "missed_window"})
        elif c_state == "due":
            entry = {"type": "collect", "target_role_id": role["id"], "keyword": role.get("keyword")}
            try:
                res = collect_fn(role)
                if asyncio.iscoroutine(res):
                    res = await res
                entry["result"] = res
            except Exception as exc:
                traceback.print_exc()
                entry["error"] = str(exc)[:200]
            # 无论成功、跳过还是失败都推进 last_collect_at：忙时跳过本轮，不立即重试堆积
            bs.update_target_role(role["id"], {"last_collect_at": now.strftime("%Y-%m-%d %H:%M:%S")})
            results.append(entry)

        e_state, _ = eval_state(role, now)
        if e_state == "missed":
            print(f"[scheduler] 跳过评估 target={role['id']}: 停机错过窗口，不补跑")
            bs.update_target_role(role["id"], {"last_eval_at": now.strftime("%Y-%m-%d %H:%M:%S")})
            results.append({"type": "eval", "target_role_id": role["id"], "skipped": "missed_window"})
        elif e_state == "due":
            entry = {"type": "eval", "target_role_id": role["id"], "keyword": role.get("keyword")}
            try:
                res = eval_fn(role)
                if asyncio.iscoroutine(res):
                    res = await res
                entry["result"] = {"profile_id": (res.get("profile") or {}).get("id")} if isinstance(res, dict) else res
            except Exception as exc:
                entry["error"] = str(exc)[:200]
            bs.update_target_role(role["id"], {"last_eval_at": now.strftime("%Y-%m-%d %H:%M:%S")})
            results.append(entry)

    # 岗位关闭回访（方案 2）：无待回访岗位时零开销；每日上限与最小间隔在 recheck_job_status 内约束
    recheck_fn = recheck_fn or target_jobs.recheck_job_status
    try:
        rres = recheck_fn()
        if asyncio.iscoroutine(rres):
            rres = await rres
        if isinstance(rres, dict) and (rres.get("checked") or rres.get("login_required")):
            results.append({"type": "recheck_status", "result": rres})
    except Exception as exc:
        results.append({"type": "recheck_status", "error": str(exc)[:200]})

    _state["last_tick_at"] = now.strftime("%Y-%m-%d %H:%M:%S")
    _state["last_results"] = results[-20:]
    return results


async def scheduler_loop(interval: int = TICK_INTERVAL_SEC):
    _state["loop_running"] = True
    try:
        while True:
            try:
                await scheduler_tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                traceback.print_exc()
            await asyncio.sleep(interval)
    finally:
        _state["loop_running"] = False

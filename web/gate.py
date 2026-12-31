"""服务端投递闸门：L2 匹配分 vs 门槛（全局默认 80，目标级可覆盖）。

- 自动 / 批量 / 手动单投一律先过闸门，不可绕过；
- 未评估（match_score 为空）拦截并提示先评估；
- 低于门槛返回差距摘要与定向优化入口信息；
- `force=true` 需填原因且受 `force_apply_enabled` 开关约束，成功后写 `force_applied=1` 留痕。
"""

import json

from fastapi import HTTPException

import boss_state as bs


def _top_gaps(app: dict, limit: int = 3) -> list:
    try:
        breakdown = json.loads((app or {}).get("match_breakdown_json") or "{}")
    except (TypeError, ValueError):
        return []
    gaps = []
    for dim in breakdown.get("dimensions") or []:
        for gap in (dim.get("gap") or [])[:1]:
            gaps.append(f"{dim.get('label', '')}：{gap}")
    return gaps[:limit]


def force_apply_enabled() -> bool:
    return (bs.get_setting("force_apply_enabled", "true") or "true").strip().lower() == "true"


def verify_apply_gate(job_url: str, force: bool = False, force_reason: str = "") -> dict:
    """校验单条岗位能否投递；不通过时抛 HTTPException（detail 为结构化 dict）。"""
    app = bs.get_application_by_url(job_url)
    threshold = bs.get_apply_threshold(app.get("target_role_id") if app else None)
    score = app.get("match_score") if app else None

    if force:
        if not force_apply_enabled():
            raise HTTPException(
                status_code=403,
                detail={"code": "force_disabled", "message": "强制投递开关已关闭，无法强制投递", "job_url": job_url},
            )
        reason = (force_reason or "").strip()
        if not reason:
            raise HTTPException(
                status_code=400,
                detail={"code": "force_reason_required", "message": "强制投递必须填写原因", "job_url": job_url},
            )
        return {
            "app": app,
            "score": score,
            "threshold": threshold,
            "forced": True,
            "force_reason": reason[:200],
        }

    if score is None:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "not_evaluated",
                "message": "该岗位尚未评估匹配分，请先评估匹配分后再投递",
                "score": None,
                "threshold": threshold,
                "job_url": job_url,
            },
        )
    if score < threshold:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "below_threshold",
                "message": f"匹配分 {score} 低于门槛 {threshold}，已拦截；建议先做定向优化简历",
                "score": score,
                "threshold": threshold,
                "gaps": _top_gaps(app),
                "job_url": job_url,
            },
        )
    return {"app": app, "score": score, "threshold": threshold, "forced": False}

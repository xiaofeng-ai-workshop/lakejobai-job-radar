"""profiles 域路由：岗位画像快照、差异对比与周期报告。

方案 §7 接口契约：
- GET /api/profiles、GET /api/profiles/{id}、POST /api/profiles/generate
- GET /api/profiles/diff?target_role_id=...、GET /api/eval-reports
"""

import json
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import boss_state as bs
from core.profile import diff_profiles, render_report_markdown
from web import target_jobs

router = APIRouter(tags=["profiles"])


class GenerateProfileRequest(BaseModel):
    target_role_id: int


def _decode(profile: Optional[dict]) -> Optional[dict]:
    if not profile:
        return None
    d = dict(profile)
    for key in ("skills_json", "salary_band_json", "exp_dist_json", "edu_dist_json", "fit_report_json"):
        raw = d.get(key)
        if not raw:
            continue
        try:
            d[key[:-5]] = json.loads(raw)
        except (TypeError, ValueError):
            d[key[:-5]] = None
    return d


@router.get("/api/profiles/diff")
def profiles_diff(target_role_id: int, prev_id: Optional[int] = None, curr_id: Optional[int] = None):
    if prev_id and curr_id:
        prev, curr = bs.get_profile(prev_id), bs.get_profile(curr_id)
    else:
        history = bs.list_profiles(target_role_id=target_role_id, limit=2)
        if len(history) < 2:
            raise HTTPException(status_code=404, detail="该目标暂无两份快照可对比，请先生成画像快照")
        curr, prev = history[0], history[1]
    if not prev or not curr:
        raise HTTPException(status_code=404, detail="快照不存在")
    diff = diff_profiles(prev, curr)
    return {"diff": diff, "report_markdown": render_report_markdown(curr, diff)}


@router.get("/api/profiles")
def list_profiles(target_role_id: Optional[int] = None, limit: int = 50):
    rows = bs.list_profiles(target_role_id=target_role_id, limit=limit)
    return {"profiles": [_decode(r) for r in rows]}


@router.get("/api/profiles/{profile_id}")
def get_profile(profile_id: int):
    row = bs.get_profile(profile_id)
    if not row:
        raise HTTPException(status_code=404, detail="快照不存在")
    prev = bs.get_latest_profile(row["target_role_id"], exclude_id=row["id"]) if row.get("target_role_id") else None
    diff = None
    if prev and (prev.get("snapshot_at") or "") <= (row.get("snapshot_at") or ""):
        diff = diff_profiles(prev, row)
    return {"profile": _decode(row), "diff": diff, "report_markdown": render_report_markdown(row, diff)}


@router.post("/api/profiles/generate")
def generate_profile(req: GenerateProfileRequest):
    role = bs.get_target_role(req.target_role_id)
    if not role:
        raise HTTPException(status_code=404, detail="目标岗位不存在")
    try:
        res = target_jobs.evaluate_target(role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"profile": _decode(res["profile"]), "diff": res["diff"], "report_markdown": res["report_markdown"]}


@router.get("/api/eval-reports")
def list_eval_reports(target_role_id: Optional[int] = None, limit: int = 20):
    rows = bs.list_profiles(target_role_id=target_role_id, limit=limit)
    reports = []
    for idx, row in enumerate(rows):
        later = rows[idx - 1] if idx > 0 else None
        diff = None
        if later and later.get("target_role_id") == row.get("target_role_id"):
            diff = diff_profiles(row, later)
        reports.append(
            {
                "profile": _decode(row),
                "diff": diff,
                "report_markdown": render_report_markdown(row, diff),
            }
        )
    return {"reports": reports}

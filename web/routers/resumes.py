"""resumes 域路由：多简历版本、附件上传解析、通用/定向优化、我的简历统计。

方案 §7 接口契约：
- GET/POST /api/resumes、PUT/DELETE /api/resumes/{id}、GET /api/resumes/stats
- POST /api/resumes/upload、POST /api/resumes/optimize、POST /api/resumes/{id}/set-default
- POST /api/jd/upload（定向优化右栏职位要求附件）
"""

import json
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

import boss_state as bs
from core import matcher
from core.jd_text import parse_keywords
from core.resume_files import AttachmentError, resolve_attachment, save_attachment, text_hash
from web import target_jobs

router = APIRouter(tags=["resumes"])


class ResumeCreate(BaseModel):
    name: str = "未命名简历"
    kind: str = "general"
    target_role_id: Optional[int] = None
    text_content: str = ""
    source_kind: str = "original"
    parent_resume_id: Optional[int] = None


class ResumeUpdate(BaseModel):
    name: Optional[str] = None
    kind: Optional[str] = None
    target_role_id: Optional[int] = None
    text_content: Optional[str] = None


class OptimizeRequest(BaseModel):
    mode: str = "general"  # general | targeted
    resume_id: Optional[int] = None
    resume_text: Optional[str] = None
    jd_text: Optional[str] = None
    target_role_id: Optional[int] = None
    job_url: Optional[str] = None
    job_title: Optional[str] = ""
    company: Optional[str] = ""
    force_refresh: bool = False
    save_as_new: bool = False
    optimized_text: Optional[str] = None


def _public_resume(row: Optional[dict]) -> Optional[dict]:
    if not row:
        return None
    d = dict(row)
    d["quality_delta"] = None
    if d.get("parent_resume_id"):
        parent = bs.get_resume(int(d["parent_resume_id"]))
        if parent and parent.get("quality_score") is not None and d.get("quality_score") is not None:
            d["quality_delta"] = round(d["quality_score"] - parent["quality_score"], 1)
    return d


@router.get("/api/resumes/stats")
def resume_stats():
    return bs.resume_stats()


@router.get("/api/resumes")
def list_resumes(kind: Optional[str] = None, target_role_id: Optional[int] = None):
    rows = bs.list_resumes(kind=kind, target_role_id=target_role_id)
    # 「我的简历」匹配分列：该简历版本评估过的岗位里最高 L2 分（跨岗取最高，口径见页面 title）
    best = {}
    try:
        for r in bs.get_db().execute(
            "SELECT resume_id, MAX(match_score) AS best FROM applications "
            "WHERE resume_id IS NOT NULL AND match_score IS NOT NULL GROUP BY resume_id"
        ).fetchall():
            best[r["resume_id"]] = r["best"]
    except Exception:
        best = {}
    out = []
    for r in rows:
        item = _public_resume(r)
        item["best_match_score"] = best.get(r["id"])
        out.append(item)
    return {"resumes": out}


@router.get("/api/resumes/{resume_id}")
def get_resume(resume_id: int):
    row = bs.get_resume(resume_id)
    if not row:
        raise HTTPException(status_code=404, detail="简历不存在")
    return {"resume": _public_resume(row), "text": row.get("text_content") or ""}


@router.get("/api/resumes/{resume_id}/download")
def download_resume(resume_id: int):
    """下载原件；无附件时退回解析后的文本（.txt）。"""
    row = bs.get_resume(resume_id)
    if not row:
        raise HTTPException(status_code=404, detail="简历不存在")
    rel = (row.get("file_path") or "").strip()
    if rel:
        try:
            path = resolve_attachment(rel)
            if path.exists() and path.is_file():
                fname = row.get("original_name") or path.name
                return FileResponse(str(path), filename=fname)
        except AttachmentError:
            pass
    text = row.get("text_content") or ""
    if not text.strip():
        raise HTTPException(status_code=404, detail="该简历没有可下载的附件或文本")
    fname = (row.get("name") or "resume") + ".txt"
    return Response(
        content=text.encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(fname)},
    )


@router.post("/api/resumes")
def create_resume(req: ResumeCreate):
    text = (req.text_content or "").strip()
    if req.kind not in bs.RESUME_KINDS:
        raise HTTPException(status_code=400, detail="kind 只能是 general 或 targeted")
    rid = bs.create_resume(
        {
            "name": req.name,
            "kind": req.kind,
            "target_role_id": req.target_role_id,
            "text_content": text,
            "text_hash": text_hash(text) if text else "",
            "source_kind": req.source_kind,
            "parent_resume_id": req.parent_resume_id,
        }
    )
    return {"resume": _public_resume(bs.get_resume(rid))}


@router.put("/api/resumes/{resume_id}")
def update_resume(resume_id: int, req: ResumeUpdate):
    row = bs.get_resume(resume_id)
    if not row:
        raise HTTPException(status_code=404, detail="简历不存在")
    fields = {}
    if req.name is not None:
        fields["name"] = req.name.strip() or row["name"]
    if req.kind is not None:
        if req.kind not in bs.RESUME_KINDS:
            raise HTTPException(status_code=400, detail="kind 只能是 general 或 targeted")
        fields["kind"] = req.kind
    if req.target_role_id is not None:
        fields["target_role_id"] = req.target_role_id
    if req.text_content is not None:
        text = req.text_content.strip()
        fields["text_content"] = text
        # 文本变化 → text_hash 变化 → 匹配缓存 key 自动失效，复评得到新分数
        fields["text_hash"] = text_hash(text) if text else ""
    return {"resume": _public_resume(bs.update_resume(resume_id, fields))}


@router.delete("/api/resumes/{resume_id}")
def delete_resume(resume_id: int):
    if not bs.get_resume(resume_id):
        raise HTTPException(status_code=404, detail="简历不存在")
    try:
        ok = bs.delete_resume(resume_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"deleted": ok}


@router.post("/api/resumes/{resume_id}/set-default")
def set_default(resume_id: int):
    row = bs.get_resume(resume_id)
    if not row:
        raise HTTPException(status_code=404, detail="简历不存在")
    if row.get("kind") != "general":
        raise HTTPException(status_code=400, detail="只有通用简历可设为默认")
    return {"resume": _public_resume(bs.set_default_resume(resume_id))}


@router.post("/api/resumes/upload")
async def upload_resume(
    file: UploadFile = File(...),
    name: str = Form(""),
    kind: str = Form("general"),
    target_role_id: Optional[int] = Form(None),
):
    data = await file.read()
    try:
        saved = save_attachment("resume", file.filename or "", data)
    except AttachmentError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if kind not in bs.RESUME_KINDS:
        kind = "general"
    rid = bs.create_resume(
        {
            "name": (name or "").strip() or saved["original_name"],
            "kind": kind,
            "target_role_id": target_role_id,
            "file_path": saved["file_path"],
            "file_type": saved["file_type"],
            "text_content": saved["text"],
            "text_hash": saved["text_hash"],
            "source_kind": "original",
        }
    )
    return {
        "resume": _public_resume(bs.get_resume(rid)),
        "text": saved["text"],
        "text_hash": saved["text_hash"],
        "file_type": saved["file_type"],
    }


@router.post("/api/jd/upload")
async def upload_jd(file: UploadFile = File(...), target_role_id: Optional[int] = Form(None)):
    data = await file.read()
    try:
        saved = save_attachment("jd", file.filename or "", data)
    except AttachmentError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if target_role_id:
        bs.update_target_role(target_role_id, {"jd_text": saved["text"], "jd_file_path": saved["file_path"]})
    return {
        "jd_text": saved["text"],
        "jd_file_path": saved["file_path"],
        "text_hash": saved["text_hash"],
        "file_type": saved["file_type"],
    }


def _resolve_resume_and_text(req: OptimizeRequest):
    resume = None
    if req.resume_id:
        resume = bs.get_resume(req.resume_id)
        if not resume:
            raise HTTPException(status_code=404, detail="简历不存在")
    text = (req.resume_text or "").strip() or ((resume.get("text_content") or "").strip() if resume else "")
    return resume, text


def _create_optimized_version(resume, text: str, kind: str, target_role_id, quality_score, report: dict) -> int:
    base_name = (resume.get("name") if resume else "") or "简历"
    return bs.create_resume(
        {
            "name": f"{base_name} · 优化版",
            "kind": kind,
            "target_role_id": target_role_id,
            "text_content": text,
            "text_hash": text_hash(text),
            "quality_score": quality_score,
            "quality_report_json": json.dumps(report, ensure_ascii=False),
            "parent_resume_id": resume["id"] if resume else None,
            "source_kind": "optimized",
        }
    )


def _optimize_general(req: OptimizeRequest, resume, text: str) -> dict:
    if not text:
        raise HTTPException(status_code=400, detail="请先粘贴简历内容或上传附件")
    cached = bool(resume and resume.get("quality_report_json") and resume.get("quality_score") is not None and not req.force_refresh)
    if cached:
        report = json.loads(resume["quality_report_json"])
        report["_cached"] = True
    else:
        try:
            report = matcher.score_resume_quality(text)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"AI 优化失败: {exc}")
        if resume:
            bs.update_resume(
                resume["id"],
                {"quality_score": report["quality_score"], "quality_report_json": json.dumps(report, ensure_ascii=False)},
            )

    optimized_text = (req.optimized_text or "").strip() or report.get("optimized_text") or text
    result = {
        "mode": "general",
        "quality_score": report["quality_score"],
        "report": report,
        "optimized_text": optimized_text,
        "resume_id": resume["id"] if resume else None,
        "saved_resume_id": None,
    }
    if req.save_as_new:
        new_id = _create_optimized_version(
            resume, optimized_text, "general", None, report["quality_score"], report
        )
        result["saved_resume_id"] = new_id
        result["saved_resume"] = _public_resume(bs.get_resume(new_id))
    return result


def _optimize_targeted(req: OptimizeRequest, resume, text: str) -> dict:
    if not text:
        raise HTTPException(status_code=400, detail="请先粘贴简历内容或上传附件")
    target = bs.get_target_role(req.target_role_id) if req.target_role_id else None
    if req.target_role_id and not target:
        raise HTTPException(status_code=404, detail="目标岗位不存在")

    job_title = req.job_title or ""
    company = req.company or ""
    jd_text = (req.jd_text or "").strip()
    if not jd_text and target:
        jd_text = (target.get("jd_text") or "").strip()
    app = bs.get_application_by_url(req.job_url) if req.job_url else None
    jd_keywords = parse_keywords(app.get("jd_keywords")) if app else []
    if app:
        job_title = job_title or (app.get("job_title") or "")
        company = company or (app.get("company") or "")
        if not jd_text:
            jd_text = (app.get("description") or "").strip()
    if len(jd_text) < 20:
        raise HTTPException(status_code=400, detail="请提供职位要求（粘贴 JD、上传附件，或选择已采集的目标岗位 / 岗位）")
    if target and (req.jd_text or "").strip():
        bs.update_target_role(target["id"], {"jd_text": jd_text})

    resume_hash = resume.get("text_hash") or "" if resume else ""
    key = matcher.match_cache_key(
        req.job_url or "", resume["id"] if resume else 0, resume_hash, matcher.jd_hash(jd_text, jd_keywords)
    )
    cached = bool(
        not req.force_refresh
        and resume
        and app
        and app.get("match_score") is not None
        and app.get("match_cache_key") == key
        and app.get("resume_id") == resume["id"]
    )
    if cached:
        breakdown = json.loads(app.get("match_breakdown_json") or "{}")
        breakdown["_cached"] = True
    else:
        try:
            breakdown = matcher.compute_match_breakdown(
                text, jd_text, job_title, company, jd_keywords=jd_keywords
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"AI 匹配分析失败: {exc}")
        if resume and app:
            bs.set_application_match(
                app["id"],
                breakdown["match_score"],
                json.dumps(breakdown, ensure_ascii=False),
                key,
                resume["id"],
                target_role_id=target["id"] if target else None,
            )
        breakdown["_cached"] = False

    result = {
        "mode": "targeted",
        "match_score": breakdown.get("match_score"),
        "dimensions": breakdown.get("dimensions", []),
        "summary": breakdown.get("summary", ""),
        "rewrite_example": breakdown.get("rewrite_example", ""),
        "resume_id": resume["id"] if resume else None,
        "saved_resume_id": None,
    }
    if req.save_as_new:
        new_text = (req.optimized_text or "").strip() or text
        parent_quality = resume.get("quality_score") if resume else None
        new_id = _create_optimized_version(
            resume, new_text, "targeted", target["id"] if target else None,
            parent_quality, breakdown,
        )
        result["saved_resume_id"] = new_id
        result["saved_resume"] = _public_resume(bs.get_resume(new_id))
        if target:
            bs.set_target_resume(target["id"], new_id)
            rescore = target_jobs.score_target_applications(bs.get_target_role(target["id"]), limit=10)
            result["bound_target_role_id"] = target["id"]
            result["rescore"] = rescore
    return result


@router.post("/api/resumes/optimize")
def optimize_resume(req: OptimizeRequest):
    resume, text = _resolve_resume_and_text(req)
    if req.mode == "general":
        return _optimize_general(req, resume, text)
    if req.mode == "targeted":
        return _optimize_targeted(req, resume, text)
    raise HTTPException(status_code=400, detail="mode 只能是 general 或 targeted")

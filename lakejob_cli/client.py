"""HTTP client for lakejob FastAPI backend."""

import os
from typing import Optional
import httpx

# 配置统一（ADR-0002）：运行时基址优先级 env(启动注入) > settings 表 > 默认。
# 不再直接读 env，避免「CLI 读 env、Web 读表」两边不一致。
from core.config import get_runtime_base_url  # noqa: E402

BASE_URL = get_runtime_base_url()


def _post(path: str, json=None, timeout=120):
    try:
        resp = httpx.post(f"{BASE_URL}{path}", json=json, timeout=timeout)
    except httpx.ConnectError:
        resp = httpx.Response(503, text="Cannot connect to lakejob server. Run `lakejob server --start` first.")
    return resp


def _get(path: str, timeout=30):
    try:
        resp = httpx.get(f"{BASE_URL}{path}", timeout=timeout)
    except httpx.ConnectError:
        resp = httpx.Response(503, text="Cannot connect to lakejob server. Run `lakejob server --start` first.")
    return resp


def search(keyword: str, city: str = "", limit: int = 60):
    return _post("/api/jobs/search", {"keyword": keyword, "city": city or "", "limit": limit})


def status():
    return _get("/api/status")


def stats():
    return _get("/api/stats")


def jobs(status_filter=None, limit=50):
    q = f"?limit={limit}"
    if status_filter:
        q += f"&status={status_filter}"
    return _get(f"/api/jobs{q}")


def apply_one(job_url: str):
    return _post("/api/jobs/apply", {"job_url": job_url})


def apply_batch(job_urls: list):
    return _post("/api/jobs/apply-batch", {"job_urls": job_urls})


def scan():
    return _post("/api/jobs/scan", timeout=120)


def scan_and_apply():
    return _post("/api/jobs/scan-and-apply", timeout=300)


def fetch_details(job_urls=None, mode: str = "empty", limit: int = 200):
    """补齐岗位 JD 全文。job_urls 非空只采指定 URL；否则 mode=empty 补齐库中 JD 为空的岗位。"""
    return _post(
        "/api/jobs/fetch-details",
        {"urls": list(job_urls or []), "mode": mode, "limit": limit},
        timeout=600,
    )


def conversations():
    return _get("/api/conversations")


def chat_messages(conv_id: int):
    return _get(f"/api/conversations/{conv_id}/messages")


def send_message(conv_id: int, content: str):
    return _post(f"/api/conversations/{conv_id}/send", {"content": content})


def doctor():
    return _get("/api/doctor")


def relogin():
    return _post("/api/system/relogin")


def analyze(job_url: str, title: str = "", company: str = "", desc: str = ""):
    return _post("/api/jobs/analyze", {"job_url": job_url, "job_title": title, "company": company, "description": desc})


def get_shortlists():
    return _get("/api/shortlists")


def add_shortlist(job_url: str, title: str = "", company: str = "", salary: str = "", city: str = ""):
    return _post(
        "/api/shortlists", {"job_url": job_url, "title": title, "company": company, "salary": salary, "city": city}
    )


def remove_shortlist(sid: int):
    resp = httpx.delete(f"{BASE_URL}/api/shortlists/{sid}", timeout=30)
    return resp

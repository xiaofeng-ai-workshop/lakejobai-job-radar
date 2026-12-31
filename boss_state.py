#!/usr/bin/env python3
"""
SQLite 数据层 —— 投递记录、聊天消息、设置、每日统计。
"""

import sqlite3
import threading
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Optional, List, Dict, Any

DB_PATH = Path(__file__).parent / ".boss_profile" / "boss_state.db"

_local = threading.local()


def get_db() -> sqlite3.Connection:
    current_path = str(DB_PATH)
    # 线程内连接与当前 DB_PATH 不一致（如测试切换临时库）时自动重建，避免串库
    if getattr(_local, "conn", None) is not None and getattr(_local, "db_path", None) != current_path:
        try:
            _local.conn.close()
        except Exception:
            pass
        _local.conn = None
    if not hasattr(_local, "conn") or _local.conn is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _local.conn = sqlite3.connect(current_path, check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
        _local.db_path = current_path
        # WAL: 允许一个写者 + 多个并发读者互不阻塞(Web 常驻写、CLI/脚本读报告不互锁)
        _local.conn.execute("PRAGMA journal_mode=WAL")
        # busy_timeout: 写冲突时短暂等待而非立即报 database is locked(P1 并发强化)
        _local.conn.execute("PRAGMA busy_timeout=5000")
        _local.conn.execute("PRAGMA foreign_keys=ON")
    return _local.conn


def init_db():
    db = get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_title TEXT NOT NULL,
            company TEXT,
            salary TEXT,
            job_url TEXT UNIQUE NOT NULL,
            city TEXT,
            experience TEXT,
            education TEXT,
            hr_name TEXT,
            hr_title TEXT,
            description TEXT,
            status TEXT DEFAULT 'pending',
            greeting_text TEXT,
            greeting_sent_at TIMESTAMP,
            search_kw TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            application_id INTEGER REFERENCES applications(id),
            hr_name TEXT NOT NULL,
            hr_company TEXT,
            hr_title TEXT,
            job_title TEXT,
            last_message_text TEXT,
            last_message_from TEXT,
            last_message_at TIMESTAMP,
            unread_count INTEGER DEFAULT 0,
            status TEXT DEFAULT 'active',
            auto_reply_enabled INTEGER DEFAULT 1,
            interest_level TEXT,
            hr_wechat TEXT,
            wechat_shared_at TIMESTAMP,
            online_status TEXT DEFAULT '',
            resume_sent INTEGER DEFAULT 0,
            phone_shared INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL REFERENCES conversations(id),
            sender TEXT NOT NULL,
            content TEXT NOT NULL,
            delivery_status TEXT,
            ai_generated INTEGER DEFAULT 0,
            platform_time TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS daily_stats (
            date TEXT PRIMARY KEY,
            applications_sent INTEGER DEFAULT 0,
            messages_sent INTEGER DEFAULT 0,
            messages_received INTEGER DEFAULT 0,
            auto_replies_sent INTEGER DEFAULT 0
        );
    """)
    try:
        db.execute("ALTER TABLE messages ADD COLUMN delivery_status TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE messages ADD COLUMN platform_time TIMESTAMP")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE conversations ADD COLUMN interest_level TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE conversations ADD COLUMN hr_wechat TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE conversations ADD COLUMN wechat_shared_at TIMESTAMP")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE conversations ADD COLUMN resume_sent INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE conversations ADD COLUMN phone_shared INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE conversations ADD COLUMN online_status TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE conversations ADD COLUMN hr_title TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE conversations ADD COLUMN salary TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE conversations ADD COLUMN city TEXT")
    except sqlite3.OperationalError:
        pass
    # CHANGES.md §1 §4: 公司去重 + HR 活跃度列
    try:
        db.execute("ALTER TABLE applications ADD COLUMN company_id TEXT")
    except sqlite3.OperationalError:
        pass
    # 采集阶段记录"该岗位用哪个搜索词召回", 供报告层按 kw 隔离分析
    try:
        db.execute("ALTER TABLE applications ADD COLUMN search_kw TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE applications ADD COLUMN brand_name TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE applications ADD COLUMN hr_active_label TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE applications ADD COLUMN hr_active_days INTEGER DEFAULT -1")
    except sqlite3.OperationalError:
        pass
    # AI 24h 缓存列 (PR #3 合并后补回)
    try:
        db.execute("ALTER TABLE applications ADD COLUMN optimize_result TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE applications ADD COLUMN optimize_at TIMESTAMP")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE applications ADD COLUMN chat_suggestion_result TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE applications ADD COLUMN chat_suggestion_at TIMESTAMP")
    except sqlite3.OperationalError:
        pass
    # 候选池表
    db.executescript("""
        CREATE TABLE IF NOT EXISTS shortlists (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_url TEXT UNIQUE NOT NULL,
            job_title TEXT NOT NULL,
            company TEXT,
            salary TEXT,
            city TEXT,
            note TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    # CHANGES.md §3: 公司信息缓存表 (24h TTL, UNIQUE(name, company_id))
    db.executescript("""
        CREATE TABLE IF NOT EXISTS companies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            company_id TEXT,
            industry TEXT,
            scale TEXT,
            stage TEXT,
            employee_count TEXT,
            founded TEXT,
            open_positions TEXT,
            description TEXT,
            source_url TEXT,
            fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(name COLLATE NOCASE, company_id)
        );
    """)
    db.execute("CREATE INDEX IF NOT EXISTS idx_companies_name ON companies(name COLLATE NOCASE)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_companies_fetched_at ON companies(fetched_at)")

    # ── V2 资产层：简历版本 / 目标岗位 / 岗位画像快照 ──
    db.executescript("""
        CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            kind TEXT DEFAULT 'general',
            target_role_id INTEGER,
            file_path TEXT DEFAULT '',
            file_type TEXT DEFAULT '',
            text_content TEXT DEFAULT '',
            text_hash TEXT DEFAULT '',
            quality_score REAL,
            quality_report_json TEXT DEFAULT '',
            parent_resume_id INTEGER,
            source_kind TEXT DEFAULT 'original',
            is_default INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS target_roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            keyword TEXT NOT NULL,
            city TEXT DEFAULT '全国',
            filters_json TEXT DEFAULT '{}',
            resume_id INTEGER,
            jd_text TEXT DEFAULT '',
            jd_file_path TEXT DEFAULT '',
            collect_enabled INTEGER DEFAULT 0,
            collect_frequency TEXT DEFAULT 'daily',
            collect_time TEXT DEFAULT '09:00',
            eval_cycle TEXT DEFAULT 'weekly',
            threshold_override INTEGER,
            last_collect_at TIMESTAMP,
            last_eval_at TIMESTAMP,
            status TEXT DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS role_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            target_role_id INTEGER,
            keyword TEXT,
            city TEXT,
            snapshot_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            cycle_tag TEXT DEFAULT '',
            sample_size INTEGER DEFAULT 0,
            low_sample INTEGER DEFAULT 0,
            skills_json TEXT DEFAULT '[]',
            salary_band_json TEXT DEFAULT '{}',
            exp_dist_json TEXT DEFAULT '[]',
            edu_dist_json TEXT DEFAULT '[]',
            fit_score REAL,
            fit_resume_id INTEGER,
            fit_report_json TEXT DEFAULT '',
            fit_cache_key TEXT DEFAULT ''
        );
    """)
    db.execute("CREATE INDEX IF NOT EXISTS idx_role_profiles_target ON role_profiles(target_role_id, snapshot_at)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_resumes_target ON resumes(target_role_id)")

    # 兼容旧库：applications 扩匹配/采集/强制投递列
    app_columns = [
        ("match_score", "REAL"),
        ("match_breakdown_json", "TEXT DEFAULT ''"),
        ("match_at", "TIMESTAMP"),
        ("match_cache_key", "TEXT DEFAULT ''"),
        ("resume_id", "INTEGER"),
        ("force_applied", "INTEGER DEFAULT 0"),
        ("force_reason", "TEXT DEFAULT ''"),
        ("target_role_id", "INTEGER"),
        ("collected_at", "TIMESTAMP"),
        ("jd_keywords", "TEXT DEFAULT ''"),
        # 岗位在线状态（方案 2/3）：active 在招 / closed 已关闭 / gone 链接失效 / '' 未检测
        ("job_status", "TEXT DEFAULT ''"),
        ("status_checked_at", "TIMESTAMP"),
        ("closed_at", "TIMESTAMP"),
    ]
    for col, col_def in app_columns:
        try:
            db.execute(f"ALTER TABLE applications ADD COLUMN {col} {col_def}")
        except sqlite3.OperationalError:
            pass

    # 默认设置
    defaults = {
        "greeting_template": "您好！看到贵司在招{job_title}，挺感兴趣的。PS：正在和你聊天的这个AI工具是我自己开发的——就当是我的技术名片了",
        "greeting_mode": "template",
        "smart_greeting_prompt": "",
        "greeting_enabled": "true",
        "ai_reply_style": "professional",
        "daily_apply_limit": "15",
        "auto_reply_enabled": "false",
        "min_reply_delay_sec": "15",
        "max_reply_delay_sec": "20",
        "batch_delay_min_sec": "30",
        "batch_delay_max_sec": "90",
        "resume_summary": "",
        "wechat_id": "",
        "search_keywords": "",
        "default_city": "全国",
        "max_hr_inactive_days": "7",
        "filter_inactive_hr": "true",
        "dedup_company_by_default": "true",
        # V2 匹配闸门与周期评估默认口径
        "apply_threshold": "80",
        "eval_cycle_default": "weekly",
        "collect_frequency_default": "daily",
        "collect_time_default": "09:00",
        "force_apply_enabled": "true",
    }
    for k, v in defaults.items():
        db.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
    db.commit()


def _row_to_dict(row) -> Optional[dict]:
    return dict(row) if row else None


def _rows_to_list(rows) -> List[dict]:
    return [dict(r) for r in rows]


# ══════════════════════════════════════
#  公司去重 (CHANGES §1)
# ══════════════════════════════════════

_COMPANY_SUFFIXES = (
    "有限公司",
    "有限责任公司",
    "股份有限公司",
    "集团",
    "集团有限",
    "(中国)",
    "（中国）",
    "股份",
)


def _normalize_company_name(name: str) -> str:
    """去除中英文公司后缀, 做模糊匹配.

    Examples:
        "字节跳动有限公司" -> "字节跳动"
        "阿里巴巴（中国）集团" -> "阿里巴巴"
        " 小米科技 " -> "小米科技"
    """
    if not name:
        return ""
    n = name.strip()
    for suf in _COMPANY_SUFFIXES:
        if n.endswith(suf):
            n = n[: -len(suf)].strip()
    return n


def has_company_been_applied(company: str, company_id: str = "") -> dict:
    """检查某公司是否已投递过.

    - status in ('applied', 'replied', 'interview') 视为已发
    - pending / skipped / failed / filtered 不算
    - 精确匹配 + 用 _normalize_company_name 模糊匹配
    - company_id 非空时, 也按 company_id 精确匹配

    Returns:
        {"applied": bool, "count": int, "matched_name": str}
    """
    if not company and not company_id:
        return {"applied": False, "count": 0, "matched_name": ""}

    db = get_db()
    applied_status = ("applied", "replied", "interview")
    placeholders = ",".join("?" * len(applied_status))
    name_norm = _normalize_company_name(company)

    # 1. company_id 精确
    if company_id:
        row = db.execute(
            f"SELECT COUNT(*) as cnt, MAX(company) as name FROM applications "
            f"WHERE company_id=? AND status IN ({placeholders})",
            (company_id, *applied_status),
        ).fetchone()
        if row and row["cnt"] > 0:
            return {"applied": True, "count": row["cnt"], "matched_name": row["name"] or ""}

    # 2. 精确
    if company:
        row = db.execute(
            f"SELECT COUNT(*) as cnt FROM applications WHERE company=? AND status IN ({placeholders})",
            (company, *applied_status),
        ).fetchone()
        if row and row["cnt"] > 0:
            return {"applied": True, "count": row["cnt"], "matched_name": company}

    # 3. 模糊 (按归一化名匹配, 排除前缀冲突: 字节跳动 不匹配 字节外包)
    if name_norm and len(name_norm) >= 2:
        rows = db.execute(
            f"SELECT company, COUNT(*) as cnt FROM applications WHERE status IN ({placeholders}) GROUP BY company",
            (*applied_status,),
        ).fetchall()
        for r in rows:
            if _normalize_company_name(r["company"]) == name_norm:
                return {"applied": True, "count": r["cnt"], "matched_name": r["company"]}

    return {"applied": False, "count": 0, "matched_name": ""}


def list_applied_companies(limit: int = 200) -> List[dict]:
    """列出所有已发过的公司及最近一次投递时间.

    排除: 经验字段 (3-5年/1-3年/应届 等) 错填到 company 列的脏数据.
    """
    return _rows_to_list(
        get_db()
        .execute(
            """SELECT company, COUNT(*) as applied_count, MAX(updated_at) as last_applied_at
               FROM applications
               WHERE company IS NOT NULL AND company != ''
                 AND length(company) >= 2 AND length(company) <= 40
                 AND company NOT GLOB '*[0-9]年*'
                 AND company NOT GLOB '*经验*'
                 AND company NOT GLOB '*学历*'
                 AND company NOT GLOB '*应届*'
                 AND company NOT IN ('中专/中技','高中','大专','本科','硕士','博士','学历不限')
                 AND status IN ('applied', 'replied', 'interview')
               GROUP BY company COLLATE NOCASE
               ORDER BY last_applied_at DESC
               LIMIT ?""",
            (limit,),
        )
        .fetchall()
    )


# ══════════════════════════════════════
#  公司信息缓存 (CHANGES §3, 24h TTL)
# ══════════════════════════════════════

COMPANY_CACHE_TTL_HOURS = 24


def _company_cache_row_to_dict(row) -> Optional[dict]:
    if not row:
        return None
    d = dict(row)
    raw_positions = d.get("open_positions") or "[]"
    try:
        d["open_positions"] = json.loads(raw_positions) if isinstance(raw_positions, str) else (raw_positions or [])
    except (json.JSONDecodeError, TypeError):
        d["open_positions"] = []
    return d


def get_cached_company(name: str, company_id: str = "", max_age_hours: int = COMPANY_CACHE_TTL_HOURS) -> Optional[dict]:
    """读缓存, 过期返回 None. 默认 24h 内复用."""
    db = get_db()
    if company_id:
        row = db.execute(
            """SELECT * FROM companies
               WHERE company_id=? AND fetched_at > datetime('now', ? || ' hours')
               ORDER BY fetched_at DESC LIMIT 1""",
            (company_id, f"-{max_age_hours}"),
        ).fetchone()
        if row:
            return _company_cache_row_to_dict(row)
    if name:
        row = db.execute(
            """SELECT * FROM companies
               WHERE name=? COLLATE NOCASE AND fetched_at > datetime('now', ? || ' hours')
               ORDER BY fetched_at DESC LIMIT 1""",
            (name, f"-{max_age_hours}"),
        ).fetchone()
        if row:
            return _company_cache_row_to_dict(row)
    return None


def save_company_cache(
    name: str,
    company_id: str = "",
    industry: str = "",
    scale: str = "",
    stage: str = "",
    employee_count: str = "",
    founded: str = "",
    open_positions: Optional[List[str]] = None,
    description: str = "",
    source_url: str = "",
) -> int:
    """写入/刷新公司信息缓存. ON CONFLICT 走 UPSERT 路径, 自动刷新 fetched_at."""
    db = get_db()
    positions_json = json.dumps(open_positions or [], ensure_ascii=False)
    cur = db.execute(
        """INSERT INTO companies
           (name, company_id, industry, scale, stage, employee_count, founded,
            open_positions, description, source_url, fetched_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
           ON CONFLICT(name COLLATE NOCASE, company_id) DO UPDATE SET
             industry=excluded.industry,
             scale=excluded.scale,
             stage=excluded.stage,
             employee_count=excluded.employee_count,
             founded=excluded.founded,
             open_positions=excluded.open_positions,
             description=excluded.description,
             source_url=excluded.source_url,
             fetched_at=CURRENT_TIMESTAMP""",
        (
            name,
            company_id or "",
            industry,
            scale,
            stage,
            employee_count,
            founded,
            positions_json,
            description,
            source_url,
        ),
    )
    db.commit()
    return cur.lastrowid


def list_companies_for_cleanup(older_than_hours: int = 168) -> int:
    """清 N 小时前的过期缓存, 返回清理条数. 默认清 7 天前."""
    db = get_db()
    cur = db.execute(
        "DELETE FROM companies WHERE fetched_at < datetime('now', ? || ' hours')",
        (f"-{older_than_hours}",),
    )
    db.commit()
    return cur.rowcount


# ══════════════════════════════════════
#  公司在招岗位清理 (辅助 _scrape_company_page 过滤脏数据)
# ══════════════════════════════════════

_NOISE_POSITIONS = {
    "更多",
    "查看更多",
    "全部",
    "收起",
    "展开",
    "加载更多",
    "职位搜索",
    "搜索",
    "热门",
    "推荐",
}

_SALARY_PAT = re.compile(r"(\d+\s*[-~到至]?\s*\d*\s*[Kk万])|(\d+\s*元/?月)")


def clean_open_positions(raw):
    """清洗 BOSS 公司详情页'在招岗位'字段, 过滤薪资文案和 UI 噪音.

    Returns:
        (cleaned_str, count)

    Examples:
        >>> clean_open_positions("5-7K、5-10K、3-5K、职位搜索、AI Agent开发工程师、电商运营、更多")
        ('AI Agent开发工程师、电商运营', 2)
    """
    if not raw:
        return ("", 0)
    parts = [p.strip() for p in re.split(r"、|,|;|/|\n", raw) if p and p.strip()]
    valid = []
    for p in parts:
        if p in _NOISE_POSITIONS:
            continue
        if _SALARY_PAT.search(p):
            continue
        if len(p) < 2 or len(p) > 40:
            continue
        if not re.search(r"[\u4e00-\u9fffA-Za-z]", p):
            continue
        valid.append(p)
    return ("、".join(valid), len(valid))


# ══════════════════════════════════════
#  Applications
# ══════════════════════════════════════


def _keywords_text(value) -> str:
    """jd_keywords 列写库格式：列表 → JSON 数组文本；已是文本则原样保留。"""
    if isinstance(value, (list, tuple)):
        items = [str(v).strip() for v in value if str(v).strip()]
        return json.dumps(items, ensure_ascii=False) if items else ""
    return (value or "").strip()


def add_application(job: dict) -> int:
    db = get_db()
    hr_active_days = job.get("hr_active_days")
    if hr_active_days is None or hr_active_days == "":
        hr_active_days = -1
    cur = db.execute(
        """INSERT OR IGNORE INTO applications
           (job_title, company, salary, job_url, city, experience, education,
            hr_name, hr_title, description,
            company_id, brand_name, hr_active_label, hr_active_days, search_kw, jd_keywords)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            job.get("title", ""),
            job.get("company", ""),
            job.get("salary", ""),
            job.get("url", ""),
            job.get("city", ""),
            job.get("experience", ""),
            job.get("education", ""),
            job.get("hr_name", ""),
            job.get("hr_title", ""),
            job.get("description", ""),
            job.get("company_id", ""),
            job.get("brand_name", ""),
            job.get("hr_active_label", ""),
            hr_active_days,
            (job.get("search_kw") or "").strip(),
            _keywords_text(job.get("jd_keywords")),
        ),
    )
    db.commit()
    # 岗位列表上限 2000 条：超出时删除最旧的 pending 记录（保留 applied 等已投递状态）
    _MAX_APPLICATIONS = 2000
    total = db.execute("SELECT COUNT(*) as cnt FROM applications").fetchone()["cnt"]
    if total > _MAX_APPLICATIONS:
        excess = total - _MAX_APPLICATIONS
        db.execute(
            """DELETE FROM applications WHERE id IN (
                SELECT id FROM applications
                WHERE status='pending'
                ORDER BY created_at ASC
                LIMIT ?
            )""",
            (excess,),
        )
        db.commit()
    return cur.lastrowid if cur.lastrowid else 0


def get_application(app_id: int) -> Optional[dict]:
    return _row_to_dict(get_db().execute("SELECT * FROM applications WHERE id=?", (app_id,)).fetchone())


def get_application_by_url(url: str) -> Optional[dict]:
    return _row_to_dict(get_db().execute("SELECT * FROM applications WHERE job_url=?", (url,)).fetchone())


def update_application_from_job(app_id: int, job: dict) -> Optional[dict]:
    """用本次搜索结果刷新已有岗位；空值不覆盖旧值。"""
    if isinstance(job.get("jd_keywords"), (list, tuple)):
        job = dict(job, jd_keywords=_keywords_text(job.get("jd_keywords")))
    fields = {
        "job_title": job.get("title", ""),
        "company": job.get("company", ""),
        "salary": job.get("salary", ""),
        "city": job.get("city", ""),
        "experience": job.get("experience", ""),
        "education": job.get("education", ""),
        "hr_name": job.get("hr_name", ""),
        "hr_title": job.get("hr_title", ""),
        "hr_active_label": job.get("hr_active_label", ""),
        "description": job.get("description", ""),
        "jd_keywords": job.get("jd_keywords", ""),
    }
    params = []
    assignments = []
    for column, value in fields.items():
        value = (value or "").strip()
        assignments.append(f"{column}=CASE WHEN ?!='' THEN ? ELSE {column} END")
        params.extend([value, value])
    # hr_active_days 为整数: >-1 才覆盖(空/未知不覆盖旧值)
    days = job.get("hr_active_days")
    try:
        days = int("" if days is None else days)
    except (TypeError, ValueError):
        days = -1
    assignments.append("hr_active_days=CASE WHEN ?>-1 THEN ? ELSE hr_active_days END")
    params.extend([days, days])
    # search_kw: 与其他字段一致, 空值不覆盖旧值(避免"已知→未知"回退)
    search_kw = (job.get("search_kw") or "").strip()
    assignments.append("search_kw=CASE WHEN ?!='' THEN ? ELSE search_kw END")
    params.extend([search_kw, search_kw])
    params.append(app_id)

    db = get_db()
    db.execute(
        f"""UPDATE applications SET {", ".join(assignments)},
            updated_at=CURRENT_TIMESTAMP WHERE id=?""",
        params,
    )
    db.commit()
    return get_application(app_id)


def set_job_status(app_id: int, status: str) -> Optional[dict]:
    """写岗位在线状态（active / closed / gone），刷新 status_checked_at。

    首次判为关闭/失效时记 closed_at；恢复在招时清空 closed_at。未知值忽略不写。
    """
    status = (status or "").strip()
    if status not in ("active", "closed", "gone"):
        return None
    db = get_db()
    if status == "active":
        db.execute(
            "UPDATE applications SET job_status=?, status_checked_at=CURRENT_TIMESTAMP, closed_at=NULL WHERE id=?",
            (status, app_id),
        )
    else:
        db.execute(
            "UPDATE applications SET job_status=?, status_checked_at=CURRENT_TIMESTAMP, "
            "closed_at=COALESCE(closed_at, CURRENT_TIMESTAMP) WHERE id=?",
            (status, app_id),
        )
    db.commit()
    return get_application(app_id)


def list_jobs_for_status_recheck(stale_days: int = 3, limit: int = 10) -> List[dict]:
    """待回访岗位（方案 2）：未关闭、投递相关状态、从未检查或超 stale_days 未检查；最久没查的优先。"""
    db = get_db()
    rows = db.execute(
        """SELECT * FROM applications
           WHERE job_url != ''
             AND status IN ('pending', 'applied', 'replied', 'interview')
             AND COALESCE(job_status, '') NOT IN ('closed', 'gone')
             AND (status_checked_at IS NULL OR status_checked_at = ''
                  OR status_checked_at < datetime('now', ?))
           ORDER BY CASE WHEN status_checked_at IS NULL OR status_checked_at = '' THEN 0 ELSE 1 END,
                    status_checked_at ASC, id DESC
           LIMIT ?""",
        (f"-{int(stale_days)} days", int(limit)),
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def list_applications(status: Optional[str] = None, limit: int = 50) -> List[dict]:
    db = get_db()
    if status:
        rows = db.execute(
            "SELECT * FROM applications WHERE status=? ORDER BY updated_at DESC LIMIT ?",
            (status, limit),
        ).fetchall()
    else:
        rows = db.execute("SELECT * FROM applications ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
    return _rows_to_list(rows)


def update_application_status(app_id: int, status: str, greeting_text: Optional[str] = None):
    db = get_db()
    if greeting_text:
        db.execute(
            """UPDATE applications SET status=?, greeting_text=?, greeting_sent_at=CURRENT_TIMESTAMP,
               updated_at=CURRENT_TIMESTAMP WHERE id=?""",
            (status, greeting_text, app_id),
        )
    else:
        db.execute(
            "UPDATE applications SET status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (status, app_id),
        )
    db.commit()


def get_today_application_count() -> int:
    row = (
        get_db()
        .execute("SELECT COUNT(*) as cnt FROM applications WHERE date(greeting_sent_at)=date('now','localtime')")
        .fetchone()
    )
    return row["cnt"] if row else 0


def get_today_pending_count() -> int:
    row = get_db().execute("SELECT COUNT(*) as cnt FROM applications WHERE status='pending'").fetchone()
    return row["cnt"] if row else 0


def count_filtered_applications() -> int:
    """全量统计 status='filtered' 的岗位（投递时被关键词过滤的）。"""
    row = get_db().execute("SELECT COUNT(*) as cnt FROM applications WHERE status='filtered'").fetchone()
    return row["cnt"] if row else 0


def get_total_application_count() -> int:
    """全量统计 applications 表总记录数（用于投递记录页「岗位列表」卡片）。"""
    row = get_db().execute("SELECT COUNT(*) as cnt FROM applications").fetchone()
    return row["cnt"] if row else 0


def count_applied_applications() -> int:
    """全量统计 status='applied' 的岗位（投递记录页「列表内投递」卡片）。"""
    row = get_db().execute("SELECT COUNT(*) as cnt FROM applications WHERE status='applied'").fetchone()
    return row["cnt"] if row else 0


def get_daily_limit() -> int:
    """每日投递上限，优先读 settings 表，否则取 daily_stats.daily_limit，否则兜底 15。"""
    try:
        v = get_setting("daily_apply_limit")
        if v:
            return int(v)
    except Exception:
        pass
    return 15


def count_hours_replied_in_range(hours: int) -> int:
    row = (
        get_db()
        .execute(
            """SELECT COUNT(*) as cnt FROM conversations 
               WHERE last_message_from='hr' 
               AND datetime(COALESCE(
                   (SELECT platform_time FROM messages WHERE conversation_id=conversations.id AND sender='hr' ORDER BY id DESC LIMIT 1),
                   last_message_at
               )) > datetime('now','localtime',? || ' hours')""",
            (f"-{hours}",),
        )
        .fetchone()
    )
    return row["cnt"] if row else 0


def count_interest_level(level: str) -> int:
    row = get_db().execute("SELECT COUNT(*) as cnt FROM conversations WHERE interest_level=?", (level,)).fetchone()
    return row["cnt"] if row else 0


def get_pending_applications(limit: int = 50) -> List[dict]:
    return _rows_to_list(
        get_db()
        .execute(
            "SELECT * FROM applications WHERE status='pending' AND job_url!='' ORDER BY id LIMIT ?",
            (limit,),
        )
        .fetchall()
    )


# ══════════════════════════════════════
#  Conversations
# ══════════════════════════════════════


def get_or_create_conversation(
    application_id: int, hr_name: str, hr_company: str, job_title: str, hr_title: str = ""
) -> int:
    db = get_db()
    if application_id:
        row = db.execute("SELECT id FROM conversations WHERE application_id=?", (application_id,)).fetchone()
        if row:
            # 更新 hr_title 如果为空
            if hr_title:
                db.execute("UPDATE conversations SET hr_title=? WHERE id=?", (hr_title, row["id"]))
                db.commit()
            return row["id"]
    # 按 HR 名字查重（精确匹配，去空白）
    name = hr_name.strip() if hr_name else ""
    if name:
        row = db.execute("SELECT id FROM conversations WHERE hr_name=? AND status!='closed'", (name,)).fetchone()
        if row:
            # 更新 hr_title 如果为空
            if hr_title:
                db.execute("UPDATE conversations SET hr_title=? WHERE id=?", (hr_title, row["id"]))
                db.commit()
            return row["id"]
    cur = db.execute(
        """INSERT INTO conversations (application_id, hr_name, hr_company, job_title, hr_title)
           VALUES (?, ?, ?, ?, ?)""",
        (application_id, name, hr_company, job_title, hr_title),
    )
    db.commit()
    return cur.lastrowid


def get_conversation(conv_id: int) -> Optional[dict]:
    return _row_to_dict(get_db().execute("SELECT * FROM conversations WHERE id=?", (conv_id,)).fetchone())


def list_active_conversations() -> List[dict]:
    return _rows_to_list(
        get_db().execute("SELECT * FROM conversations WHERE status!='closed' ORDER BY updated_at DESC").fetchall()
    )


def find_conversation_by_hr_name(hr_name: str) -> Optional[dict]:
    return _row_to_dict(
        get_db()
        .execute(
            "SELECT * FROM conversations WHERE hr_name=? ORDER BY updated_at DESC LIMIT 1",
            (hr_name,),
        )
        .fetchone()
    )


def update_conversation_last_message(conv_id: int, text: str, sender: str, unread_delta: int = 0):
    """更新会话的最后一条消息摘要。

    只在消息内容或发送者真的变化时才更新 last_message_at，
    避免监控循环打开旧会话时无意义地刷新时间戳导致"收到回复"虚增。
    """
    db = get_db()
    # 先检查是否真的有变化
    current = db.execute(
        "SELECT last_message_text, last_message_from FROM conversations WHERE id=?",
        (conv_id,),
    ).fetchone()
    if current and current["last_message_text"] == text[:200] and current["last_message_from"] == sender:
        # 内容和发送者都没变，只更新 unread_count（如果有 delta）
        if unread_delta:
            db.execute(
                "UPDATE conversations SET unread_count=MAX(0, unread_count+?) WHERE id=?",
                (unread_delta, conv_id),
            )
            db.commit()
        return
    # 有变化：更新全部字段包括 last_message_at
    db.execute(
        """UPDATE conversations SET last_message_text=?, last_message_from=?,
           last_message_at=CURRENT_TIMESTAMP, unread_count=MAX(0, unread_count+?),
           updated_at=CURRENT_TIMESTAMP WHERE id=?""",
        (text[:200], sender, unread_delta, conv_id),
    )
    db.commit()


def update_conversation_status(conv_id: int, status: str):
    get_db().execute(
        "UPDATE conversations SET status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (status, conv_id),
    )
    get_db().commit()


def update_conversation_interest(conv_id: int, level: str):
    get_db().execute(
        "UPDATE conversations SET interest_level=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (level, conv_id),
    )
    get_db().commit()


def update_conversation_wechat(conv_id: int, wechat_id: str):
    get_db().execute(
        "UPDATE conversations SET hr_wechat=?, wechat_shared_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (wechat_id, conv_id),
    )
    get_db().commit()


def mark_resume_sent(conv_id: int):
    get_db().execute("UPDATE conversations SET resume_sent=1, updated_at=CURRENT_TIMESTAMP WHERE id=?", (conv_id,))
    get_db().commit()


def mark_phone_shared(conv_id: int):
    get_db().execute("UPDATE conversations SET phone_shared=1, updated_at=CURRENT_TIMESTAMP WHERE id=?", (conv_id,))
    get_db().commit()


def get_wechat_exchanges() -> List[dict]:
    """返回所有已获取到微信号的会话，包含岗位详情。"""
    return _rows_to_list(
        get_db()
        .execute(
            """SELECT c.id, c.hr_name, c.hr_company, c.job_title, c.hr_wechat,
                      c.wechat_shared_at, c.interest_level,
                      a.city, a.salary, a.experience, a.education, a.description
               FROM conversations c
               LEFT JOIN applications a ON c.application_id = a.id
               WHERE c.hr_wechat IS NOT NULL AND c.hr_wechat != ''
               ORDER BY c.wechat_shared_at DESC"""
        )
        .fetchall()
    )


def set_auto_reply(conv_id: int, enabled: bool):
    get_db().execute(
        "UPDATE conversations SET auto_reply_enabled=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (1 if enabled else 0, conv_id),
    )
    get_db().commit()


# ══════════════════════════════════════
#  Messages
# ══════════════════════════════════════


def add_message(
    conversation_id: int, sender: str, content: str, ai_generated: bool = False, delivery_status: str = ""
) -> int:
    db = get_db()
    cur = db.execute(
        "INSERT INTO messages (conversation_id, sender, content, delivery_status, ai_generated) VALUES (?, ?, ?, ?, ?)",
        (conversation_id, sender, content, delivery_status, 1 if ai_generated else 0),
    )
    db.commit()
    return cur.lastrowid


def get_messages(conversation_id: int, limit: int = 50) -> List[dict]:
    return _rows_to_list(
        get_db()
        .execute(
            "SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at ASC, id ASC LIMIT ?",
            (conversation_id, limit),
        )
        .fetchall()
    )


def get_recent_messages(conversation_id: int, limit: int = 5) -> List[dict]:
    return _rows_to_list(
        get_db()
        .execute(
            "SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at DESC, id DESC LIMIT ?",
            (conversation_id, limit),
        )
        .fetchall()
    )


def replace_conversation_messages(conversation_id: int, messages: List[dict]):
    """用 BOSS 当前消息历史覆盖本地缓存，避免 Web 端展示过期或错会话内容。"""
    db = get_db()
    old_ai = {
        r["content"]
        for r in db.execute(
            "SELECT content FROM messages WHERE conversation_id=? AND ai_generated=1",
            (conversation_id,),
        ).fetchall()
    }
    db.execute("DELETE FROM messages WHERE conversation_id=?", (conversation_id,))
    for msg in messages:
        sender = msg.get("sender", "hr")
        content = (msg.get("content") or "").strip()
        delivery_status = (msg.get("status") or msg.get("delivery_status") or "").strip()
        platform_time = (msg.get("time") or "").strip() or None
        if not content:
            continue
        ai_generated = 1 if sender == "me" and content in old_ai else 0
        db.execute(
            "INSERT INTO messages (conversation_id, sender, content, delivery_status, ai_generated, platform_time) VALUES (?, ?, ?, ?, ?, ?)",
            (conversation_id, sender, content, delivery_status, ai_generated, platform_time),
        )
    db.commit()
    # 更新会话的 last_message_at 为最新的平台时间（如果有）
    if messages:
        last = messages[-1]
        last_time = (last.get("time") or "").strip()
        if last_time:
            try:
                db.execute(
                    "UPDATE conversations SET last_message_at=? WHERE id=?",
                    (last_time, conversation_id),
                )
                db.commit()
            except Exception:
                pass


def get_last_hr_message(conversation_id: int) -> Optional[dict]:
    return _row_to_dict(
        get_db()
        .execute(
            "SELECT * FROM messages WHERE conversation_id=? AND sender='hr' ORDER BY created_at DESC LIMIT 1",
            (conversation_id,),
        )
        .fetchone()
    )


def message_exists(conversation_id: int, content: str, sender: str) -> bool:
    row = (
        get_db()
        .execute(
            "SELECT id FROM messages WHERE conversation_id=? AND content=? AND sender=? ORDER BY created_at DESC LIMIT 1",
            (conversation_id, content, sender),
        )
        .fetchone()
    )
    return row is not None


# ══════════════════════════════════════
#  Settings
# ══════════════════════════════════════


def get_setting(key: str, default: str = "") -> str:
    row = get_db().execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str):
    get_db().execute(
        "INSERT OR REPLACE INTO settings (key, value, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP)",
        (key, value),
    )
    get_db().commit()


def get_all_settings() -> dict:
    rows = get_db().execute("SELECT key, value FROM settings").fetchall()
    return {r["key"]: r["value"] for r in rows}


# ══════════════════════════════════════
#  Daily Stats
# ══════════════════════════════════════


def _today() -> str:
    return date.today().isoformat()


def _ensure_today():
    get_db().execute("INSERT OR IGNORE INTO daily_stats (date) VALUES (?)", (_today(),))
    get_db().commit()


def increment_daily_stat(field: str):
    _ensure_today()
    get_db().execute(
        f"UPDATE daily_stats SET {field} = {field} + 1 WHERE date=?",
        (_today(),),
    )
    get_db().commit()


def get_daily_stats(date_str: Optional[str] = None) -> dict:
    d = date_str or _today()
    row = get_db().execute("SELECT * FROM daily_stats WHERE date=?", (d,)).fetchone()
    return dict(row) if row else {}


def get_today_auto_reply_count() -> int:
    row = (
        get_db()
        .execute(
            "SELECT COUNT(*) as cnt FROM messages WHERE ai_generated=1 AND date(created_at)=date('now','localtime')"
        )
        .fetchone()
    )
    return row["cnt"] if row else 0


# ═══════════════════════
#  候选池
# ═══════════════════════
def add_to_shortlist(
    job_url: str, title: str, company: str = "", salary: str = "", city: str = "", note: str = ""
) -> int:
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO shortlists (job_url, job_title, company, salary, city, note) VALUES (?,?,?,?,?,?)",
            (job_url, title, company, salary, city, note),
        )
        db.commit()
        return cur.lastrowid
    except sqlite3.IntegrityError:
        return 0


def remove_from_shortlist(shortlist_id: int):
    get_db().execute("DELETE FROM shortlists WHERE id=?", (shortlist_id,))
    get_db().commit()


def list_shortlists(limit: int = 100) -> list:
    rows = get_db().execute("SELECT * FROM shortlists ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return _rows_to_list(rows)


def is_in_shortlist(job_url: str) -> bool:
    row = get_db().execute("SELECT COUNT(*) as cnt FROM shortlists WHERE job_url=?", (job_url,)).fetchone()
    return row["cnt"] > 0 if row else False


def clear_all_applications() -> int:
    """清空所有岗位列表（applications + shortlists），返回删除行数。"""
    db = get_db()
    app_count = db.execute("SELECT COUNT(*) as cnt FROM applications").fetchone()["cnt"]
    short_count = db.execute("SELECT COUNT(*) as cnt FROM shortlists").fetchone()["cnt"]
    db.execute("DELETE FROM applications")
    db.execute("DELETE FROM shortlists")
    db.commit()
    return app_count + short_count


def clear_all_conversations() -> int:
    """清空所有聊天数据（conversations + messages），返回删除行数。"""
    db = get_db()
    conv_count = db.execute("SELECT COUNT(*) as cnt FROM conversations").fetchone()["cnt"]
    db.execute("DELETE FROM messages")
    db.execute("DELETE FROM conversations")
    db.commit()
    return conv_count


# ══════════════════════════════════════
#  V2 资产层：简历版本（resumes）
# ══════════════════════════════════════

RESUME_KINDS = ("general", "targeted")
RESUME_SOURCE_KINDS = ("original", "optimized")
COLLECT_FREQUENCIES = ("daily", "weekly", "biweekly", "monthly")
EVAL_CYCLES = ("weekly", "biweekly", "monthly", "quarterly", "yearly")


def create_resume(data: dict) -> int:
    db = get_db()
    cur = db.execute(
        """INSERT INTO resumes
           (name, kind, target_role_id, file_path, file_type, text_content, text_hash,
            quality_score, quality_report_json, parent_resume_id, source_kind, is_default)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            (data.get("name") or "未命名简历").strip(),
            data.get("kind") or "general",
            data.get("target_role_id"),
            data.get("file_path") or "",
            data.get("file_type") or "",
            data.get("text_content") or "",
            data.get("text_hash") or "",
            data.get("quality_score"),
            data.get("quality_report_json") or "",
            data.get("parent_resume_id"),
            data.get("source_kind") or "original",
            1 if data.get("is_default") else 0,
        ),
    )
    db.commit()
    return cur.lastrowid


def get_resume(resume_id: int) -> Optional[dict]:
    return _row_to_dict(get_db().execute("SELECT * FROM resumes WHERE id=?", (resume_id,)).fetchone())


def list_resumes(kind: Optional[str] = None, target_role_id: Optional[int] = None) -> List[dict]:
    sql = "SELECT * FROM resumes WHERE 1=1"
    params: List[Any] = []
    if kind:
        sql += " AND kind=?"
        params.append(kind)
    if target_role_id is not None:
        sql += " AND target_role_id=?"
        params.append(target_role_id)
    sql += " ORDER BY is_default DESC, id DESC"
    return _rows_to_list(get_db().execute(sql, params).fetchall())


def update_resume(resume_id: int, fields: dict) -> Optional[dict]:
    allowed = (
        "name", "kind", "target_role_id", "file_path", "file_type",
        "text_content", "text_hash", "quality_score", "quality_report_json",
        "parent_resume_id", "source_kind", "is_default",
    )
    sets, params = [], []
    for k in allowed:
        if k in fields and fields[k] is not None:
            sets.append(f"{k}=?")
            params.append(fields[k])
    if not sets:
        return get_resume(resume_id)
    sets.append("updated_at=CURRENT_TIMESTAMP")
    params.append(resume_id)
    db = get_db()
    db.execute(f"UPDATE resumes SET {', '.join(sets)} WHERE id=?", params)
    db.commit()
    return get_resume(resume_id)


def delete_resume(resume_id: int) -> bool:
    db = get_db()
    used = db.execute("SELECT COUNT(*) AS cnt FROM target_roles WHERE resume_id=?", (resume_id,)).fetchone()["cnt"]
    if used:
        raise ValueError("该简历已绑定目标岗位，请先解绑后再删除")
    cur = db.execute("DELETE FROM resumes WHERE id=?", (resume_id,))
    db.commit()
    return cur.rowcount > 0


def set_default_resume(resume_id: int) -> Optional[dict]:
    db = get_db()
    db.execute("UPDATE resumes SET is_default=0 WHERE kind='general'")
    db.execute("UPDATE resumes SET is_default=1, updated_at=CURRENT_TIMESTAMP WHERE id=?", (resume_id,))
    db.commit()
    return get_resume(resume_id)


def get_default_resume() -> Optional[dict]:
    db = get_db()
    row = db.execute("SELECT * FROM resumes WHERE is_default=1 ORDER BY id DESC LIMIT 1").fetchone()
    if row:
        return dict(row)
    row = db.execute("SELECT * FROM resumes ORDER BY id DESC LIMIT 1").fetchone()
    return dict(row) if row else None


def resume_stats() -> dict:
    """「我的简历」四项统计，口径见方案 §3.1。"""
    db = get_db()
    optimized_count = db.execute(
        "SELECT COUNT(*) AS cnt FROM resumes WHERE source_kind='optimized'"
    ).fetchone()["cnt"]

    rows = db.execute(
        """SELECT r.quality_score AS new_score, p.quality_score AS old_score
           FROM resumes r JOIN resumes p ON r.parent_resume_id = p.id
           WHERE r.quality_score IS NOT NULL"""
    ).fetchall()
    deltas = [r["new_score"] - r["old_score"] for r in rows if r["old_score"] is not None]
    new_scores = [r["new_score"] for r in rows]
    avg_delta = round(sum(deltas) / len(deltas), 1) if deltas else 0.0
    avg_optimized = round(sum(new_scores) / len(new_scores), 1) if new_scores else 0.0

    global_threshold = int(get_setting("apply_threshold", "80") or 80)
    scored = db.execute(
        """SELECT a.match_score AS score, t.threshold_override AS override
           FROM applications a LEFT JOIN target_roles t ON a.target_role_id = t.id
           WHERE a.match_score IS NOT NULL"""
    ).fetchall()
    high = sum(
        1 for r in scored
        if r["score"] >= (r["override"] if r["override"] is not None else global_threshold)
    )
    high_ratio = round(high / len(scored), 2) if scored else 0.0
    return {
        "optimized_count": optimized_count,
        "avg_quality_delta": avg_delta,
        "avg_optimized_score": avg_optimized,
        "high_match_ratio": high_ratio,
        "scored_count": len(scored),
        "threshold": global_threshold,
    }


# ══════════════════════════════════════
#  V2 资产层：目标岗位（target_roles）
# ══════════════════════════════════════


def create_target_role(data: dict) -> int:
    db = get_db()
    cur = db.execute(
        """INSERT INTO target_roles
           (keyword, city, filters_json, resume_id, jd_text, jd_file_path,
            collect_enabled, collect_frequency, collect_time, eval_cycle,
            threshold_override, status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            (data.get("keyword") or "").strip(),
            data.get("city") or "全国",
            data.get("filters_json") or "{}",
            data.get("resume_id"),
            data.get("jd_text") or "",
            data.get("jd_file_path") or "",
            1 if data.get("collect_enabled") else 0,
            data.get("collect_frequency") or get_setting("collect_frequency_default", "daily"),
            data.get("collect_time") or get_setting("collect_time_default", "09:00"),
            data.get("eval_cycle") or get_setting("eval_cycle_default", "weekly"),
            data.get("threshold_override"),
            data.get("status") or "active",
        ),
    )
    db.commit()
    return cur.lastrowid


def get_target_role(target_id: int) -> Optional[dict]:
    return _row_to_dict(get_db().execute("SELECT * FROM target_roles WHERE id=?", (target_id,)).fetchone())


def list_target_roles() -> List[dict]:
    return _rows_to_list(get_db().execute("SELECT * FROM target_roles ORDER BY id DESC").fetchall())


def update_target_role(target_id: int, fields: dict) -> Optional[dict]:
    allowed = (
        "keyword", "city", "filters_json", "resume_id", "jd_text", "jd_file_path",
        "collect_enabled", "collect_frequency", "collect_time", "eval_cycle",
        "threshold_override", "last_collect_at", "last_eval_at", "status",
    )
    sets, params = [], []
    for k in allowed:
        if k in fields:
            sets.append(f"{k}=?")
            params.append(fields[k])
    if not sets:
        return get_target_role(target_id)
    sets.append("updated_at=CURRENT_TIMESTAMP")
    params.append(target_id)
    db = get_db()
    db.execute(f"UPDATE target_roles SET {', '.join(sets)} WHERE id=?", params)
    db.commit()
    return get_target_role(target_id)


def delete_target_role(target_id: int) -> bool:
    db = get_db()
    cur = db.execute("DELETE FROM target_roles WHERE id=?", (target_id,))
    db.commit()
    return cur.rowcount > 0


def get_apply_threshold(target_role_id: Optional[int] = None) -> int:
    """全局门槛，目标级 threshold_override 优先。"""
    global_threshold = int(get_setting("apply_threshold", "80") or 80)
    if target_role_id:
        role = get_target_role(target_role_id)
        if role and role.get("threshold_override") is not None:
            return int(role["threshold_override"])
    return global_threshold


def set_target_resume(target_id: int, resume_id: Optional[int]) -> Optional[dict]:
    return update_target_role(target_id, {"resume_id": resume_id})


# ══════════════════════════════════════
#  V2 画像层：岗位画像快照（role_profiles）
# ══════════════════════════════════════


def add_profile_snapshot(data: dict) -> int:
    db = get_db()
    cur = db.execute(
        """INSERT INTO role_profiles
           (target_role_id, keyword, city, cycle_tag, sample_size, low_sample, skills_json,
            salary_band_json, exp_dist_json, edu_dist_json, fit_score, fit_resume_id,
            fit_report_json, fit_cache_key)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            data.get("target_role_id"),
            data.get("keyword") or "",
            data.get("city") or "",
            data.get("cycle_tag") or "",
            int(data.get("sample_size") or 0),
            1 if data.get("low_sample") else 0,
            data.get("skills_json") or "[]",
            data.get("salary_band_json") or "{}",
            data.get("exp_dist_json") or "[]",
            data.get("edu_dist_json") or "[]",
            data.get("fit_score"),
            data.get("fit_resume_id"),
            data.get("fit_report_json") or "",
            data.get("fit_cache_key") or "",
        ),
    )
    db.commit()
    return cur.lastrowid


def get_profile(profile_id: int) -> Optional[dict]:
    return _row_to_dict(get_db().execute("SELECT * FROM role_profiles WHERE id=?", (profile_id,)).fetchone())


def list_profiles(target_role_id: Optional[int] = None, limit: int = 50) -> List[dict]:
    if target_role_id is not None:
        rows = get_db().execute(
            "SELECT * FROM role_profiles WHERE target_role_id=? ORDER BY snapshot_at DESC, id DESC LIMIT ?",
            (target_role_id, limit),
        ).fetchall()
    else:
        rows = get_db().execute(
            "SELECT * FROM role_profiles ORDER BY snapshot_at DESC, id DESC LIMIT ?", (limit,)
        ).fetchall()
    return _rows_to_list(rows)


def update_profile_fit(profile_id: int, fit_score: float, fit_resume_id: int,
                       fit_report_json: str, fit_cache_key: str) -> Optional[dict]:
    db = get_db()
    db.execute(
        """UPDATE role_profiles SET fit_score=?, fit_resume_id=?, fit_report_json=?, fit_cache_key=?
           WHERE id=?""",
        (fit_score, fit_resume_id, fit_report_json, fit_cache_key, profile_id),
    )
    db.commit()
    return get_profile(profile_id)


def get_latest_profile(target_role_id: int, exclude_id: Optional[int] = None) -> Optional[dict]:
    sql = "SELECT * FROM role_profiles WHERE target_role_id=?"
    params: List[Any] = [target_role_id]
    if exclude_id is not None:
        sql += " AND id<>?"
        params.append(exclude_id)
    sql += " ORDER BY snapshot_at DESC, id DESC LIMIT 1"
    return _row_to_dict(get_db().execute(sql, params).fetchone())


# ══════════════════════════════════════
#  V2 决策层：岗位匹配分与投递留痕
# ══════════════════════════════════════


def set_application_match(app_id: int, score: float, breakdown_json: str, cache_key: str,
                          resume_id: Optional[int], target_role_id: Optional[int] = None) -> Optional[dict]:
    db = get_db()
    if target_role_id is not None:
        db.execute(
            """UPDATE applications SET match_score=?, match_breakdown_json=?, match_cache_key=?,
               resume_id=?, target_role_id=?, match_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (score, breakdown_json, cache_key, resume_id, target_role_id, app_id),
        )
    else:
        db.execute(
            """UPDATE applications SET match_score=?, match_breakdown_json=?, match_cache_key=?,
               resume_id=?, match_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP WHERE id=?""",
            (score, breakdown_json, cache_key, resume_id, app_id),
        )
    db.commit()
    return get_application(app_id)


def mark_force_applied(app_id: int, reason: str) -> Optional[dict]:
    db = get_db()
    db.execute(
        "UPDATE applications SET force_applied=1, force_reason=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        ((reason or "").strip()[:200], app_id),
    )
    db.commit()
    return get_application(app_id)


def mark_collected(app_id: int, target_role_id: Optional[int]) -> Optional[dict]:
    db = get_db()
    db.execute(
        """UPDATE applications SET target_role_id=COALESCE(?, target_role_id),
           collected_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP WHERE id=?""",
        (target_role_id, app_id),
    )
    db.commit()
    return get_application(app_id)


# 启动时初始化
init_db()

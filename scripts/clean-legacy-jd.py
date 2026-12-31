#!/usr/bin/env python3
"""一次性脚本: 回洗旧岗位的 description，并补 jd_keywords（JSON 数组文本）。

旧数据形态（改造前抓取）：`头部页面标签行 + JD 正文 + 尾部 HR/猎头残留`
（尾部如 `姓名 / 刚刚活跃 / 公司 / · / HRBP`、`认证资质 / 人力资源服务许可证 / 姓名 / 公司 / · / 猎头顾问`）。
拆法见 `core/jd_text.py::clean_legacy_jd`：尾部截掉、头部标签剥离为关键词（无标签时用技能词典兜底）、
正文按新停词清洗。纯本地规则，不启动浏览器、不调模型、不改其它字段。

用法（仓库根）:
    python scripts/clean-legacy-jd.py                            # 预览（默认，不写库）
    python scripts/clean-legacy-jd.py --apply                    # 先备份 DB 再写库
    python scripts/clean-legacy-jd.py --apply --no-backup        # 不备份（不建议）
    python scripts/clean-legacy-jd.py --apply --force            # 已清洗过的也重跑
    python scripts/clean-legacy-jd.py --db path/to/boss_state.db # 指定库
"""

import argparse
import datetime as _dt
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.jd_text import clean_legacy_jd, keywords_json, parse_keywords  # noqa: E402

DEFAULT_DB = ROOT / ".boss_profile" / "boss_state.db"
RESULT_PREFIX = "CLEAN_RESULT "
SAMPLE_LIMIT = 8


def _has_keyword_col(con: sqlite3.Connection) -> bool:
    cols = {row[1] for row in con.execute("PRAGMA table_info(applications)")}
    return "jd_keywords" in cols


def _backup_db(con: sqlite3.Connection, db_path: Path) -> Path:
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = db_path.with_name(f"{db_path.stem}.bak-{stamp}{db_path.suffix}")
    target = sqlite3.connect(str(dst))
    try:
        con.backup(target)
    finally:
        target.close()
    return dst


def run(db_path: Path, apply: bool = False, backup: bool = True, force: bool = False) -> dict:
    """回洗一个库；返回统计字典（含 sample 预览）。apply=False 时不写库。"""
    stats = {
        "db": str(db_path),
        "mode": "apply" if apply else "dry-run",
        "total": 0,
        "processed": 0,
        "skipped_cleaned": 0,
        "changed": 0,
        "unchanged": 0,
        "updated_desc": 0,
        "updated_kws": 0,
        "tag_only": 0,
        "no_keywords": 0,
        "backup": "",
        "sample": [],
    }
    if not db_path.exists():
        raise FileNotFoundError(f"数据库不存在: {db_path}")
    con = sqlite3.connect(str(db_path), timeout=10)
    con.row_factory = sqlite3.Row
    try:
        has_kw = _has_keyword_col(con)
        if apply and not has_kw:
            con.execute("ALTER TABLE applications ADD COLUMN jd_keywords TEXT DEFAULT ''")
            has_kw = True
        kw_expr = "jd_keywords" if has_kw else "'' AS jd_keywords"
        rows = con.execute(
            f"SELECT id, job_title, company, hr_name, hr_title, description, {kw_expr} "
            "FROM applications WHERE LENGTH(TRIM(COALESCE(description,'')))>0 ORDER BY id"
        ).fetchall()
        stats["total"] = len(rows)
        updates = []
        for r in rows:
            old_desc = r["description"] or ""
            old_kws = parse_keywords(r["jd_keywords"] or "")
            if old_kws and not force:
                stats["skipped_cleaned"] += 1
                continue
            stats["processed"] += 1
            text, kws = clean_legacy_jd(
                old_desc, r["company"] or "", r["hr_name"] or "", r["hr_title"] or ""
            )
            tag_only = not text
            if tag_only:
                stats["tag_only"] += 1
                text = old_desc  # 只有标签没有正文：保留原 description，不清空
            if not kws:
                stats["no_keywords"] += 1
            new_kw_text = keywords_json(kws)
            desc_changed = text != old_desc
            kws_changed = new_kw_text != (r["jd_keywords"] or "")
            if desc_changed or kws_changed:
                stats["changed"] += 1
                if desc_changed:
                    stats["updated_desc"] += 1
                if kws_changed:
                    stats["updated_kws"] += 1
                updates.append((text, new_kw_text, r["id"]))
                if len(stats["sample"]) < SAMPLE_LIMIT:
                    stats["sample"].append(
                        {
                            "id": r["id"],
                            "job_title": r["job_title"],
                            "tag_only": tag_only,
                            "len_before": len(old_desc),
                            "len_after": len(text),
                            "keywords": kws,
                        }
                    )
            else:
                stats["unchanged"] += 1
        if apply and updates:
            if backup:
                stats["backup"] = str(_backup_db(con, db_path))
            con.executemany(
                "UPDATE applications SET description=?, jd_keywords=? WHERE id=?",
                updates,
            )
            con.commit()
    finally:
        con.close()
    return stats


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description="回洗旧岗位 JD 正文并补 jd_keywords")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="SQLite 库路径（默认 .boss_profile/boss_state.db）")
    parser.add_argument("--apply", action="store_true", help="写库（默认只预览）")
    parser.add_argument("--dry-run", action="store_true", help="显式预览（默认行为，与 --apply 互斥）")
    parser.add_argument("--no-backup", action="store_true", help="写库前不备份 DB")
    parser.add_argument("--force", action="store_true", help="已有关键词的记录也重新清洗")
    args = parser.parse_args(argv)
    if args.apply and args.dry_run:
        parser.error("--apply 与 --dry-run 不能同时使用")

    stats = run(Path(args.db), apply=args.apply, backup=not args.no_backup, force=args.force)
    print(f"[{stats['mode']}] 库: {stats['db']}")
    print(
        f"有正文: {stats['total']} 待处理: {stats['processed']} 跳过(已清洗): {stats['skipped_cleaned']} "
        f"变更: {stats['changed']} 无变化: {stats['unchanged']} 改正文: {stats['updated_desc']} "
        f"改关键词: {stats['updated_kws']} 仅标签无正文: {stats['tag_only']} 关键词为空: {stats['no_keywords']}"
    )
    for s in stats["sample"]:
        print(
            f"  - #{s['id']} {s['job_title']} | {s['len_before']}→{s['len_after']} 字"
            f"{' (仅标签, 保留原文)' if s['tag_only'] else ''} | 关键词: {'、'.join(s['keywords']) or '空'}"
        )
    if stats["backup"]:
        print(f"备份: {stats['backup']}")
    if not args.apply and stats["changed"]:
        print("（预览模式未写库；加 --apply 执行）")
    print(RESULT_PREFIX + json.dumps(stats, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

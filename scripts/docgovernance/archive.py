#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""落地即自动归档：只读检出配对 + 机械执行搬迁（由 archive-docs.py 调用）。"""
import os
import re

from .model import (
    ARCHIVE_DIR, ARCHIVE_LAUNCH_REASON, ARCHIVE_REASON, EVIDENCE_DIR,
    GROUPED_DIRS, _slug, normalize_status, parse_front_matter,
)


def find_archivable(root, docs_dir):
    """检出「方案与对应任务均 ✅ 已生效」的严格配对，返回 [(sol_rel, task_rel, group, slug)]。"""
    docs_abs = os.path.join(root, docs_dir)
    active = {}
    for dp, _, fs in os.walk(docs_abs):
        rel_dir = os.path.relpath(dp, docs_abs).replace("\\", "/")
        if rel_dir.split("/")[0] in (ARCHIVE_DIR, EVIDENCE_DIR, "journal"):
            continue
        parts = rel_dir.split("/") if rel_dir != "." else []
        for f in fs:
            if not f.endswith(".md") or f == "_board.md":
                continue
            rel = (rel_dir + "/" + f) if rel_dir != "." else f
            try:
                with open(os.path.join(dp, f), encoding="utf-8", errors="ignore") as fh:
                    fm = parse_front_matter(fh.read())
            except OSError:
                continue
            if not fm or normalize_status(fm.get("status")) != "已生效":
                continue
            group = parts[1] if len(parts) >= 2 and parts[0] in GROUPED_DIRS else ""
            active[rel] = (fm.get("category", ""), group, _slug(f))
    tasks = {}
    for rel, (cat, group, slug) in active.items():
        if cat == "task" and group:
            base = slug[:-6] if slug.endswith("-tasks") else slug
            tasks[(group, base)] = rel
    pairs = []
    for sol_rel, (cat, group, slug) in sorted(active.items()):
        if cat != "solution" or not group:
            continue
        task_rel = tasks.get((group, slug))
        if task_rel:
            pairs.append((sol_rel, task_rel, group, slug))
    return pairs


def apply_archive(root, docs_dir, pairs):
    """执行落地即自动归档：先全库引用改写，再搬移、翻状态、写原因；返回旧→新路径映射。

    顺序不可颠倒：先搬移再全库替换会把刚写入的 archive/<...> 二次替换为 archive/archive/<...>。
    """
    docs_abs = os.path.join(root, docs_dir)
    mapping = {}
    for sol_rel, task_rel, _, _ in pairs:
        for rel in (sol_rel, task_rel):
            src = os.path.join(docs_abs, *rel.split("/"))
            dst_rel = ARCHIVE_DIR + "/" + rel
            dst = os.path.join(docs_abs, *dst_rel.split("/"))
            if not os.path.exists(src):
                continue
            if os.path.exists(dst):
                # 归档是终态、不可覆盖：同名冲突时跳过并提示，由人工处理命名
                print(f"[auto-archive] 归档目标已存在，跳过（归档是终态，不覆盖）：{dst_rel}")
                continue
            mapping[rel] = dst_rel
    if not mapping:
        return mapping
    # 1) 全库一次性正则替换（最长匹配优先，覆盖 docs/<rel> 与 <rel>，不递归二次替换）
    keys = sorted(mapping.keys(), key=len, reverse=True)
    pat = re.compile(r'(?<![\w/.-])(?:' + re.escape(docs_dir) + r'/)?(?:'
                     + "|".join(re.escape(k) for k in keys) + r')(?![\w/.-])')
    def _repl(m):
        s = m.group(0)
        prefix = docs_dir + "/"
        return prefix + mapping[s[len(prefix):]] if s.startswith(prefix) else mapping[s]
    files = [os.path.join(dp, f) for dp, _, fs in os.walk(docs_abs)
             for f in fs if f.endswith(".md")]
    infra = os.path.join(root, "DOC-GOVERNANCE.md")
    if os.path.exists(infra):
        files.append(infra)
    for full in files:
        raw = open(full, "rb").read()
        text = raw.decode("utf-8")
        nt = pat.sub(_repl, text)
        if nt != text:
            with open(full, "wb") as fh:
                fh.write(nt.encode("utf-8"))
    # 2) 搬移并翻状态、写原因（target_doc 已由步骤 1 改为新路径，仅兜底修正）
    for rel, dst_rel in mapping.items():
        src = os.path.join(docs_abs, *rel.split("/"))
        dst = os.path.join(docs_abs, *dst_rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        raw = open(src, "rb").read()
        newline = "\r\n" if b"\r\n" in raw else "\n"
        text = raw.decode("utf-8").replace("\r\n", "\n")
        text = re.sub(r'^(target_doc:\s*).+$', lambda m: m.group(1) + dst_rel,
                      text, count=1, flags=re.M)
        text = re.sub(r'^(status:\s*).+$', lambda m: m.group(1) + "\u26D4 归档",
                      text, count=1, flags=re.M)
        if not ARCHIVE_REASON.search(text):
            lines = text.splitlines(keepends=True)
            out, inserted = [], False
            for ln in lines:
                out.append(ln)
                if not inserted and ln.startswith(">"):
                    out.append(ARCHIVE_LAUNCH_REASON + "\n")
                    inserted = True
            if not inserted:
                out.insert(6, ARCHIVE_LAUNCH_REASON + "\n")
            text = "".join(out)
        if newline == "\r\n":
            text = text.replace("\n", "\r\n")
        with open(dst, "wb") as fh:
            fh.write(text.encode("utf-8"))
        os.remove(src)
    return mapping

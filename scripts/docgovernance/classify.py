#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自动判级：按改动路径与是否新建受管文档判 light / standard / full（只读 git）。"""
import os

from .model import LEVEL_CHANGELOG, LEVEL_DOC_DIRS, LEVEL_FULL_DIRS


def _git(args, root):
    """在 root 下执行只读 git 命令；非 git 仓库或失败返回 None。"""
    try:
        import subprocess
        r = subprocess.run(["git"] + args, cwd=root, capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else None
    except OSError:
        return None


def classify_changes(root, docs_dir, stage="auto"):
    """按「改动路径 + 是否新建受管文档」自动判级，返回 (level, reason)。"""
    if stage == "auto":
        stage = "pre-commit" if os.environ.get("DOC_GOVERNANCE_STAGE") == "pre-commit" else "worktree"
    if stage == "pre-commit":
        diff = _git(["diff", "--cached", "--name-only"], root)
        added = _git(["diff", "--cached", "--name-only", "--diff-filter=A"], root)
    else:
        a = _git(["diff", "--name-only"], root) or ""
        b = _git(["ls-files", "--others", "--exclude-standard"], root) or ""
        diff = a + ("\n" + b if b else "") if _git(["rev-parse", "--is-inside-work-tree"], root) else None
        added = b
    if diff is None:
        return "full", "无 git 改动信息，按最严判级（可用 --level 覆盖）"
    changed = [ln.strip().replace("\\", "/") for ln in diff.splitlines() if ln.strip()]
    new_files = set(ln.strip().replace("\\", "/") for ln in (added or "").splitlines() if ln.strip())
    if not changed:
        return "full", "未检出改动路径，按最严判级"
    prefix = docs_dir.strip("/") + "/"
    doc_changes = [p for p in changed if p.startswith(prefix) and p.endswith(".md")
                   and os.path.basename(p) != "_board.md"]
    for p in doc_changes:
        sub = p[len(prefix):].split("/")
        if sub[0] in LEVEL_FULL_DIRS:
            return "full", f"触碰架构/规范层 {p[len(prefix):]}（可用 --level 覆盖）"
        if p in new_files and len(sub) >= 2 and sub[0] in ("50-solution", "60-task"):
            return "full", f"新建方案或任务文档 {p[len(prefix):]}"
    for p in doc_changes:
        sub = p[len(prefix):].split("/")
        if len(sub) >= 2 and sub[0] in LEVEL_DOC_DIRS:
            return "standard", f"修改既有方案/任务/需求/手册 {p[len(prefix):]}"
        if p[len(prefix):] == LEVEL_CHANGELOG:
            continue
        return "full", f"触碰非白名单文档 {p[len(prefix):]}，按最严判级"
    return "light", "仅代码文件与 changelog，未新建或改动受管文档"

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""§4.2 静态合规校验：只读扫描 docs/，产出差距映射表与看板行。"""
import os
import re

from .model import (
    ADAPTER_COPY_MARKERS, ADAPTER_DOC, ADAPTER_MAX_BYTES,
    ALLOWED, ARCHIVE_REASON, ARCHIVED, DIR_CATEGORY, EVIDENCE_DIR, GROUPED_DIRS,
    INFRA_ROOT, OPTIONAL_DIRS, PLAN_TASK_TABLE, PRODUCT_VERSION_RE,
    REQUIRED_DIRS, REQUIRED_FIELDS, ROOT_DOC_CATEGORY, SKIP_FILES,
    TASK_COL_RE, TEMPLATE_FILE, TYPE_RULES, VERSIONED_NAME_RE, _row, _slug,
    is_archived, is_journal, normalize_status, parse_front_matter,
)


def scan(root, docs_dir, strict_time, spec_markers, no_anti=False):
    """只读扫描并返回 (fails, warns, rows, archive_rows)。"""
    fails, warns = [], []
    active_seen = []
    root = os.path.abspath(root)
    docs_abs = os.path.join(root, docs_dir)
    rows = []
    archive_rows = []

    if not os.path.isdir(docs_abs):
        fails.append((docs_dir, "§4.2-8 docs 目录缺失", ""))
        return fails, warns, rows, archive_rows

    # -8 必选目录缺失 = FAIL；可选目录缺失 = WARNING
    for d in REQUIRED_DIRS:
        if not os.path.isdir(os.path.join(docs_abs, d)):
            fails.append((d + "/", "§4.2-8 必选目录缺失", ""))
    for d in OPTIONAL_DIRS:
        if not os.path.isdir(os.path.join(docs_abs, d)):
            warns.append((d + "/", "§4.2-8 可选目录缺失（正常态，未建即不落盘）", ""))

    # -8 各受管目录的 _template.md（已存在的受管目录必须带模板；目录本身暂缺不强求）
    for d in DIR_CATEGORY:
        dpath = os.path.join(docs_abs, d)
        if os.path.isdir(dpath) and not os.path.exists(os.path.join(dpath, TEMPLATE_FILE)):
            fails.append((d + "/" + TEMPLATE_FILE, "§4.2-8 受管目录缺 _template.md", ""))

    md_files = []
    for dp, _, fs in os.walk(docs_abs):
        if any(x in dp for x in (".git", ".workbuddy", "__pycache__")):
            continue
        if os.path.relpath(dp, docs_abs).replace("\\", "/").split("/")[0] == EVIDENCE_DIR:
            continue
        for f in fs:
            if f.endswith(".md"):
                md_files.append(os.path.join(dp, f))

    for full in sorted(md_files):
        rel = os.path.relpath(full, docs_abs).replace("\\", "/")
        fname = os.path.basename(full)
        full_dir = os.path.dirname(full)

        if fname in SKIP_FILES:
            continue
        if rel == "README.md":
            warns.append((rel, "§4.2-5 索引漂移",
                          "docs/README.md 应删除，索引统一用 _board.md"))
            continue

        try:
            with open(full, encoding="utf-8", errors="ignore") as fh:
                text = fh.read()
        except (OSError, PermissionError) as e:
            print(f"  WARNING: 无法读取 {rel}：{e}（跳过，不阻塞）")
            continue

        # -10 front-matter 必填（模板与根指针豁免）
        if fname == TEMPLATE_FILE:
            fm = parse_front_matter(text)
            if not fm:
                fails.append((rel, "§4.2-10 模板缺 front-matter", ""))
                continue
            _check_category(rel, fm, full_dir, docs_abs, fails)
            _check_fields(rel, fm, fails)
            _check_status_values(rel, fm, fails)
            rows.append(_row(rel, fm, text))
            continue
        if fname in INFRA_ROOT:
            continue

        fm = parse_front_matter(text)
        if not fm:
            fails.append((rel, "§4.2-10 受管文档缺 front-matter",
                          "category/target_doc 必填，请补 YAML front-matter（参考各目录 _template.md）"))
            continue

        _check_category(rel, fm, full_dir, docs_abs, fails)
        _check_fields(rel, fm, fails)

        # -4 target_doc 一致性（模板除外）
        target = fm.get("target_doc", "")
        if target != rel:
            fails.append((rel, "§4.2-4 target_doc 不一致",
                          f"target_doc='{target}' 但实际路径='{rel}'"))

        # -3 四态值：status 唯一权威
        _check_status_values(rel, fm, fails)
        status = normalize_status(fm.get("status"))

        # -12 归档必须写原因
        if status == ARCHIVED and not ARCHIVE_REASON.search(text):
            fails.append((rel, "§4.2-12 归档缺原因",
                          "归档文档须在正文状态块写一行「> 归档原因：…」"))

        # -7 血缘完整
        for key in ("supersedes", "superseded_by"):
            val = (fm.get(key) or "").strip()
            if not val:
                continue
            if fname in ROOT_DOC_CATEGORY:
                fails.append((rel, "§4.2-7 约定名文件不得有血缘字段",
                              f"{key} 不允许出现在 {fname}（无版本号，不参与取代）"))
                continue
            if not (os.path.exists(os.path.join(docs_abs, val))
                    or os.path.exists(os.path.join(root, val))):
                fails.append((rel, "§4.2-7 血缘指向不存在",
                              f"{key}='{val}' 未找到对应文件（路径相对 {docs_dir}/）"))

        # -6 版本唯一性：先收集活跃版本，循环结束后按 slug 聚合判重
        if status == "已生效":
            active_seen.append((_slug(fname), rel))

        # -9 时间字段（正文状态块 创建时间/更新时间；默认 WARNING，--strict-time 升 FAIL）
        has_time = (bool(re.search(r'创建时间\s*[:：]', text)) and
                    bool(re.search(r'更新时间\s*[:：]', text)))
        if not has_time:
            msg = (rel, "§4.2-9 缺时间字段 创建/更新时间", "")
            if strict_time:
                fails.append(msg)
            else:
                warns.append(msg)

        # -2 命名（中文文件名 / 非约定名却无两段式 .vN.M）
        try:
            fname.encode("ascii")
        except UnicodeEncodeError:
            fails.append((rel, "§4.2-2 中文文件名", fname))
        if fname not in ROOT_DOC_CATEGORY and fname != TEMPLATE_FILE \
           and not VERSIONED_NAME_RE.match(fname):
            fails.append((rel, "§4.2-2 版本化命名缺失", "应为 <slug>.vN.M.md（两段式）"))

        # -13 两段式版本号一致
        m = re.search(r'\.v(\d+\.\d+)\.md$', fname)
        fm_version = (fm.get("version") or "").strip()
        if m:
            name_version = m.group(1)
            if fm_version != name_version:
                fails.append((rel, "§4.2-13 版本号不一致",
                              f"文件名 v{name_version} 与 front-matter version='{fm_version}' 不符"))
        elif fm_version and fname not in ROOT_DOC_CATEGORY:
            fails.append((rel, "§4.2-13 版本号缺失",
                          f"front-matter version='{fm_version}' 但文件名无 vN.M 段"))

        # -14 product_version 格式
        pv = (fm.get("product_version") or "").strip()
        if pv and not PRODUCT_VERSION_RE.match(pv):
            fails.append((rel, "§4.2-14 product_version 格式非法",
                          f"product_version='{pv}' 应为三段式 N.N.N（如 0.0.1）"))

        # -11 反模式（默认开，可 --no-anti-pattern 关；活跃文档门禁，归档件豁免 §2.7）
        category = fm.get("category", "")
        if not no_anti and not is_archived(rel):
            if category in ("plan", "solution") and PLAN_TASK_TABLE.search(text):
                fails.append((rel, "§4.2-11 反模式",
                              "solution 层不得内嵌任务表（发现以 T 编号为首列的表格行），请改为引用 task 层"))
            if spec_markers and category != "spec":
                for m in spec_markers:
                    if m in text:
                        fails.append((rel, "§4.2-11 反模式",
                                      f"非 spec 层不得包含架构段标记 '{m}'（架构只在 spec 层）"))
                        break

        # -15 / -16 / -17 / -18 按 category 加载 TYPE_RULES（活跃文档门禁，归档件豁免）
        if not is_archived(rel):
            _check_type_rules(rel, category, text, fails)

        # -19 项目适配层体检（活跃文档；防止复述通用 12 册全文）
        if not is_archived(rel) and rel == ADAPTER_DOC:
            _check_adapter(rel, full, text, fails)

        if is_archived(rel):
            parts = rel.split("/")
            group = parts[2] if len(parts) >= 4 and parts[1] in GROUPED_DIRS else "（未分组）"
            archive_rows.append((parts[1] if len(parts) > 1 else "", group, rel,
                                 fm.get("category", "—"), normalize_status(fm.get("status")) or "—"))
        elif not is_journal(rel):
            rows.append(_row(rel, fm, text))

    # -6 版本唯一性：同一 slug 只允许一个 ✅ 已生效
    by_slug = {}
    for slug, rel in active_seen:
        by_slug.setdefault(slug, []).append(rel)
    for slug, paths in sorted(by_slug.items()):
        if len(paths) > 1:
            fails.append((slug, "§4.2-6 同 slug 多个已生效版本",
                          "新版生效与旧版归档须同批完成：" + "、".join(sorted(paths))))

    # -8 必备文档存在性（相对 root）
    for rel in ("00-quick-start/quick-start.v1.0.md", "10-user-manual/capabilities.v1.0.md"):
        if not os.path.exists(os.path.join(root, docs_dir, *rel.split("/"))):
            fails.append((rel, "§4.2-8 必备文档缺失", ""))
    return fails, warns, rows, archive_rows


def _check_adapter(rel, full, text, fails):
    """§4.2-19 适配层只含本地化条款：体量上限 + 禁止复述通用册章节。"""
    size = os.path.getsize(full)
    if size > ADAPTER_MAX_BYTES:
        fails.append((rel, "§4.2-19 适配层膨胀",
                      f"适配层 {size} 字节 > {ADAPTER_MAX_BYTES} 字节；"
                      "通用细则应按 SKILL.md 路由读 skill 12 册"))
    for marker in ADAPTER_COPY_MARKERS:
        if marker in text:
            fails.append((rel, "§4.2-19 适配层复述通用规范",
                          f"发现通用册章节标记 '{marker}'；"
                          "适配层只写本地化条款，通用细则指向 skill 12 册"))
            break


def _check_type_rules(rel, category, text, fails):
    """按 TYPE_RULES[category] 逐条校验必填标题或表头列。"""
    for kind, keys, rule, hint in TYPE_RULES.get(category, ()):
        if kind == "heading":
            pat = r'^\s*#{1,4}\s*.*(?:' + "|".join(re.escape(k) for k in keys) + r')'
            if not re.search(pat, text, re.M):
                fails.append((rel, rule, hint))
        elif kind == "columns":
            header = text[:4000]
            missing = [k for k in keys if not TASK_COL_RE[k].search(header)]
            if missing:
                fails.append((rel, rule, hint + "；缺：" + "、".join(missing)))


def _check_category(rel, fm, full_dir, docs_abs, fails):
    category = fm.get("category", "")
    if category not in ALLOWED:
        fails.append((rel, "§4.2-4 category 非法",
                      f"category='{category}' 不在 {sorted(ALLOWED)}"))
        return
    if is_archived(rel):
        return
    rel_dir = os.path.relpath(full_dir, docs_abs).replace("\\", "/")
    fname = os.path.basename(rel)
    expected = None
    if rel_dir == ".":
        expected = ROOT_DOC_CATEGORY.get(fname)
    else:
        expected = DIR_CATEGORY.get(rel_dir)
        if expected is None:
            expected = DIR_CATEGORY.get(rel_dir.split("/")[0])
    if expected and category != expected:
        fails.append((rel, "§4.2-4 category 与目录不一致",
                      f"目录暗示 category='{expected}'，但 front-matter='{category}'"))


def _check_fields(rel, fm, fails):
    """§4.2-10 五字段齐全（模板同样要求，仅豁免 target_doc 一致性）。"""
    for k in REQUIRED_FIELDS:
        if k not in fm:
            fails.append((rel, "§4.2-10 front-matter 字段缺失", "缺 " + k))


def _check_status_values(rel, fm, fails):
    """§4.2-3 四态值合法性：四态之外的值一律 FAIL，不提供旧名迁移提示。"""
    if "status" not in fm:
        return
    raw = fm.get("status")
    if normalize_status(raw) is not None:
        return
    fails.append((rel, "§4.2-3 状态值非法",
                  f"status='{raw}' 不在四态之列"
                  "（草稿 / 待拍板 / 已生效 / 归档）"))

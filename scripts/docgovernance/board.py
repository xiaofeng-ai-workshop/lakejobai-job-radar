#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""看板渲染：由 front-matter 汇总行生成 docs/_board.md 文本。"""


def generate_board(docs_dir, rows, archive_rows=None):
    board = [
        "# 文档看板（唯一权威索引 · 由 check-docs.py 据 front-matter 生成）",
        "",
        "> 本文件是 `docs/` 的唯一权威索引，由校验脚本依各文档 front-matter 自动汇总，**不手编**。",
        "> 旧 `docs/README.md` 已塌缩进本文件并删除，避免双索引漂移。",
        "> 状态四态：`📝 草稿` / `⏳ 待拍板` / `✅ 已生效` / `⛔ 归档`（归档为唯一终态，两种读法：能按它做 / 别再按它做）。",
        "> 归档件（`docs/archive/` 下）退出活跃流转、不纳入本表，按原分类与分组键列在文末「已归档能力索引」。",
        "> `journal/` 旁路区（issue/meeting/retro）只增不改、不升版本，不纳入本表；`evidence/` 用完即弃、全量 gitignore，不参与校验。",
        "",
        "## 受管文档",
        "",
        "| 路径 | 类 | 状态 | target_doc |",
        "|------|----|------|-----------|",
    ]
    for rel, category, status, target in sorted(rows):
        board.append(f"| `{rel}` | {category} | {status} | `{target}` |")
    board += [
        "",
        "## 目录结构（规范口径 · 12 类 category）",
        "",
        "| 目录 | category | 职责 | 必选 |",
        "|------|----------|------|------|",
        "| `00-quick-start/` | guide | 快速开始 | 必选 |",
        "| `10-user-manual/` | guide | 用户手册 / runbook / 运维手册 | 必选 |",
        "| `20-design/` | design | WHY/WHAT：愿景、路线图 | 可选 |",
        "| `30-spec/` | spec | HOW：系统骨架、架构、ADR | 可选 |",
        "| `40-requirement/` | requirement | 需求 / PRD | 可选 |",
        "| `50-solution/` | solution | 功能技术方案 + 预期效果（只引任务） | 必选 |",
        "| `60-task/` | task | 任务清单（内容/完成/验证三列，唯一真相源） | 必选 |",
        "| `70-test/` | test | 测试计划 / 用例 / 报告 | 可选 |",
        "| `reference/` | reference | 跨生命周期外部参考 | 可选 |",
        "| `journal/issues/` | issue | Issue 记录（只增不改） | 可选 |",
        "| `journal/meetings/` | meeting | 会议纪要（只增不改） | 可选 |",
        "| `journal/retros/` | retro | 故障复盘（只增不改） | 可选 |",
        "| `glossary.md` | guide | 术语表（根级约定名） | 必选 |",
        "| `90-changelog.md` | meta | 变更 / 看板（根级约定名） | 必选 |",
        "| `archive/<原分类目录>/<分组键>/` | — | 归档区（保留完整原相对路径，见下方已归档能力索引） | — |",
        "| `evidence/` | — | 旁路区（用完即弃、gitignore、不参与校验） | — |",
        "",
        "> 生成物 `_board.md` 不纳入校验。",
        "",
        "## 已归档能力索引（由 check-docs.py 自 archive/ 自动生成）",
        "",
        "> 归档件退出活跃流转、归档是终态；此处按分类与分组键列出，保证已完成能力仍可查。",
        "",
        "| 原分类 | 分组键 | 归档路径 | 类 | 状态 |",
        "|--------|--------|---------|----|------|",
    ]
    for cat_dir, group, rel, category, status in sorted(archive_rows or []):
        board.append(f"| `{cat_dir}` | `{group}` | `{rel}` | {category} | {status} |")
    board.append("")
    return "\n".join(board)

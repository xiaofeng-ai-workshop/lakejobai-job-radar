#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""doc-governance · 只读门禁入口：§4.2 静态校验 + 自动判级 + 看板生成。

只读本地 .md、生成 _board.md，不执行归档或任何文档搬迁；
落地即归档由独立入口 scripts/archive-docs.py 承担。

用法：
    python scripts/check-docs.py --root . --docs docs
    python scripts/check-docs.py --root . --docs docs --strict-time
    python scripts/check-docs.py --root . --docs docs --level light
    python scripts/check-docs.py --root . --docs docs --stage pre-commit

退出码：0 = 无 FAIL；1 = 存在 FAIL（便于 pre-commit 串联）。WARNING 不影响退出码。
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docgovernance import board, checks, classify, model


def main():
    ap = argparse.ArgumentParser(description="doc-governance 只读核查脚本")
    ap.add_argument("--root", default=".")
    ap.add_argument("--docs", default="docs")
    ap.add_argument("--strict-time", action="store_true",
                    help="将 §4.2-9 时间字段由 WARNING 升级为 FAIL")
    ap.add_argument("--no-anti-pattern", action="store_true",
                    help="关闭 §4.2-11 反模式检查（plan 内嵌任务表 / 非 spec 架构段）")
    ap.add_argument("--level", choices=model.LEVELS, default=None,
                    help="手动覆盖自动判级（默认按改动路径与是否新建文档自动判级）")
    ap.add_argument("--stage", choices=("auto", "pre-commit", "worktree"), default="auto",
                    help="判级读取的 diff 阶段：pre-commit 读 --cached，worktree 读工作树")
    args = ap.parse_args()

    script_dir = os.path.dirname(os.path.abspath(__file__))
    spec_markers = model.load_spec_markers(script_dir)
    fails, warns, rows, archive_rows = checks.scan(
        args.root, args.docs, args.strict_time, spec_markers,
        no_anti=args.no_anti_pattern)
    level, reason = classify.classify_changes(args.root, args.docs, args.stage)
    overridden = bool(args.level)
    final_level = args.level or level

    print("=" * 60)
    print(f" doc-governance 核查结果（规范 §4.2 · 分级 {final_level}）")
    print("=" * 60)
    if overridden:
        print(f"[level] {final_level}（手动覆盖；自动判级={level}，判据：{reason}）")
    else:
        print(f"[level] {final_level}（自动判级，判据：{reason}）")
    print("[sync] 建议同步文档：" + "、".join(model.SYNC_SUGGESTIONS[final_level]))
    if fails:
        print(f"\n[FAIL] {len(fails)} 项违规：")
        if final_level != "light":
            for rel, rule, detail in fails:
                print(f"  - {rel} | {rule} | {detail}")
        else:
            print("  （light 精简摘要；加 --level full 查看逐条明细）")
    else:
        print("\n[FAIL] 0 项 —— 核心检查全部通过")
    if warns:
        print(f"\n[WARNING] {len(warns)} 项（非阻断）：")
        if final_level != "light":
            for rel, rule, detail in warns:
                print(f"  - {rel} | {rule} | {detail}")
        else:
            print(f"  （共 {len(warns)} 项，light 精简输出；加 --level full 查看明细）")

    board_path = os.path.join(args.root, args.docs, "_board.md")
    if not os.path.isdir(os.path.dirname(board_path)):
        print(f"\n[board] 跳过生成：{args.docs}/ 目录不存在（先建立文档目录再重跑）")
    else:
        try:
            with open(board_path, "w", encoding="utf-8") as fh:
                fh.write(board.generate_board(args.docs, rows, archive_rows))
            print(f"\n[board] 已生成/刷新：{os.path.relpath(board_path, args.root).replace(chr(92), '/')}")
        except OSError as e:
            print(f"\n[board] 生成失败（不阻塞核查结论）：{e}")

    print("\n" + "=" * 60)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

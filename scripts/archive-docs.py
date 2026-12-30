#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""doc-governance · 落地即自动归档独占入口（--plan 只读检出 / --apply 执行归档）。

先跑只读门禁 FAIL=0 才允许归档；归档是终态，目标已存在时跳过不覆盖。

用法：
    python scripts/archive-docs.py --root . --docs docs            # 默认 --plan
    python scripts/archive-docs.py --root . --docs docs --plan     # pre-commit 检出待归档项
    python scripts/archive-docs.py --root . --docs docs --apply    # 执行归档并刷新看板

退出码：0 = 检出/归档正常；1 = 全库存在 FAIL（归档被阻塞）。
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docgovernance import archive, board, checks, model


def main():
    ap = argparse.ArgumentParser(description="doc-governance 落地即自动归档入口")
    ap.add_argument("--root", default=".")
    ap.add_argument("--docs", default="docs")
    ap.add_argument("--strict-time", action="store_true",
                    help="将 §4.2-9 时间字段由 WARNING 升级为 FAIL")
    ap.add_argument("--no-anti-pattern", action="store_true",
                    help="关闭 §4.2-11 反模式检查")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true", help="只读检出待归档项（默认）")
    mode.add_argument("--apply", action="store_true", help="执行归档：改链、搬移、翻状态、写原因、刷新看板")
    args = ap.parse_args()

    script_dir = os.path.dirname(os.path.abspath(__file__))
    spec_markers = model.load_spec_markers(script_dir)
    fails, _, _, _ = checks.scan(
        args.root, args.docs, args.strict_time, spec_markers,
        no_anti=args.no_anti_pattern)
    pairs = archive.find_archivable(args.root, args.docs)

    if fails:
        print(f"[auto-archive] 检测到 {len(pairs)} 组待归档，但全库 FAIL={len(fails)}，阻塞归档：")
        for sol_rel, task_rel, group, slug in pairs:
            print(f"  - [{group}] {slug}：{sol_rel} ↔ {task_rel}")
        sys.exit(1)

    if args.apply:
        if pairs:
            mapping = archive.apply_archive(args.root, args.docs, pairs)
            # 归档后重扫，保证看板与校验结论反映归档后状态
            _, _, rows, archive_rows = checks.scan(
                args.root, args.docs, args.strict_time, spec_markers,
                no_anti=args.no_anti_pattern)
            board_path = os.path.join(args.root, args.docs, "_board.md")
            if os.path.isdir(os.path.dirname(board_path)):
                try:
                    with open(board_path, "w", encoding="utf-8") as fh:
                        fh.write(board.generate_board(args.docs, rows, archive_rows))
                except OSError as e:
                    print(f"[board] 生成失败（不阻塞归档结论）：{e}")
            print(f"\n[auto-archive] 已归档 {len(mapping)} 份文档：")
            for old, new in sorted(mapping.items()):
                print(f"  - {old} -> {new}")
        else:
            print("\n[auto-archive] 无待归档项")
    else:
        print(f"\n[auto-archive] 待归档 {len(pairs)} 组（请先单独提交归档，再继续业务提交）：")
        for sol_rel, task_rel, group, slug in pairs:
            print(f"  - [{group}] {slug}：{sol_rel} ↔ {task_rel}")


if __name__ == "__main__":
    main()

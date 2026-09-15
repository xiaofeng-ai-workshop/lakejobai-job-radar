"""一次性维护脚本：把 web/routers/*.py 里对共享状态的裸名引用统一改为 deps.X。

背景：架构重组 §4.5 P5 拆分后，router 里 `from web.deps import automation` 拿到的是
导入瞬间的快照，deps.automation 后来被 setter 改掉后 router 侧读不到 → 浏览器状态
永远 False、monitor_task 反复新建。改为 `deps.X` 走模块属性，读写同一份真身。

用法：
    python scripts/fix_p5_state_refs.py            # dry-run，打印 diff
    python scripts/fix_p5_state_refs.py --apply    # 写回
"""

import difflib
import io
import re
import sys
import tokenize
from pathlib import Path

NAMES = {"automation", "monitor_task", "monitor_paused", "ws_clients"}
SKIP_TOKENS = {
    tokenize.NL,
    tokenize.NEWLINE,
    tokenize.COMMENT,
    tokenize.INDENT,
    tokenize.DEDENT,
}


def _offsets(src: str):
    starts, off = [], 0
    for line in src.splitlines(keepends=True):
        starts.append(off)
        off += len(line)
    return starts


def rewrite_bare_names(src: str) -> str:
    """把裸的共享状态名替换成 `deps.X`（跳过属性访问与字符串/注释）。"""
    try:
        toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    except tokenize.TokenError:
        return src
    starts = _offsets(src)
    edits = []
    for i, tok in enumerate(toks):
        if tok.type != tokenize.NAME or tok.string not in NAMES:
            continue
        prev = next((toks[j] for j in range(i - 1, -1, -1) if toks[j].type not in SKIP_TOKENS), None)
        if prev is not None and prev.type == tokenize.OP and prev.string == ".":
            continue  # 已经是 X.y 形式，不动
        s = starts[tok.start[0] - 1] + tok.start[1]
        e = starts[tok.end[0] - 1] + tok.end[1]
        edits.append((s, e, "deps." + tok.string))
    out = src
    for s, e, new in reversed(edits):
        out = out[:s] + new + out[e:]
    return out


IMPORT_BLOCK = re.compile(
    r"from web\.deps import \(\n(?:.*\n)*?\)\n",
)


def strip_snapshot_imports(src: str) -> str:
    """从 from web.deps import (...) 里删掉那 4 个状态名（保留其余符号）。"""
    def _sub(m):
        block = m.group(0)
        lines = block.splitlines(keepends=True)
        kept = []
        for line in lines:
            stripped = line.strip()
            if stripped in NAMES or stripped in {f"{n}," for n in NAMES}:
                continue
            if stripped in {"automation, monitor_task, ws_clients, monitor_paused,",
                            "automation, monitor_task, monitor_paused, ws_clients,"}:
                continue
            kept.append(line)
        return "".join(kept)
    return IMPORT_BLOCK.sub(_sub, src)


def fix_file(path: Path, apply: bool) -> bool:
    src = path.read_text(encoding="utf-8")
    out = strip_snapshot_imports(src)
    out = out.replace("web.deps.", "deps.")
    out = rewrite_bare_names(out)
    if out == src:
        return False
    if apply:
        path.write_text(out, encoding="utf-8")
    else:
        diff = difflib.unified_diff(
            src.splitlines(keepends=True),
            out.splitlines(keepends=True),
            fromfile=str(path),
            tofile=str(path) + " (fixed)",
        )
        sys.stdout.writelines(diff)
    return True


def main():
    apply = "--apply" in sys.argv
    for f in sorted(Path("web/routers").glob("*.py")):
        changed = fix_file(f, apply)
        if changed:
            print(f"[{'写成' if apply else '待改'}] {f}")


if __name__ == "__main__":
    main()

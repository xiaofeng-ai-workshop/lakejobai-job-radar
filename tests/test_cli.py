"""P1 修复：CLI 调用面冒烟测试（守住重组后的命令面）。

验证目标：
- click 命令面可正常加载（--help 列出全部命令）；
- `lakejob schema` 输出的命令数与注册表一致；
- 不存在"声称有但实际未实现"的幽灵命令（P0 修复的回归护栏）。
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

pytest.importorskip("click")

from click.testing import CliRunner  # noqa: E402
from cli import cli as cli_mod  # noqa: E402
from core import capabilities as cap  # noqa: E402


def test_cli_help_lists_core_commands():
    runner = CliRunner()
    result = runner.invoke(cli_mod.main, ["--help"])
    assert result.exit_code == 0
    for name in ["collect", "batch", "analyze", "shortlist", "server", "restart"]:
        assert name in result.output


def test_cli_schema_command_count_matches_registry():
    runner = CliRunner()
    result = runner.invoke(cli_mod.main, ["schema"])
    assert result.exit_code == 0
    envelope = json.loads(result.output)
    schema = envelope["data"]
    assert len(schema["commands"]) == len(cap.list_commands(include_dead=True))


def test_cli_has_no_phantom_commands():
    # P0 修复回归：这三个能力（resume_optimize / chat_suggestion / company_query）
    # 从 Day 1 就是 Web-only，CLI 从未有对应命令。schema 不得凭空出现。
    runner = CliRunner()
    result = runner.invoke(cli_mod.main, ["schema"])
    envelope = json.loads(result.output)
    names = {c["name"] for c in envelope["data"]["commands"]}
    for phantom in ["optimize-resume", "chat-suggestion", "company-query"]:
        assert phantom not in names

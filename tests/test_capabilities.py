"""P0 验证：核心注册表与配置单测。

验证目标（对应 docs/30-spec/architecture-reorg.v1.0.md §8 + 任务表 P0）：
- capabilities 可导入、16 条能力（12 + V2 新增 4）可解析、CLI schema 可由其生成、能力矩阵可派生；
- config 配置解析优先级正确（env > settings > default）。
"""

import json
import sys
from pathlib import Path

import pytest

# 让测试能 import 项目根的 core 包
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from core import capabilities as cap  # noqa: E402
from core import config as cfg  # noqa: E402


# ── 能力注册表 ──
def test_import_ok():
    assert cap is not None


def test_capability_count_is_16():
    # 12 条原有 + V2 Web 能力补齐 4 条（resume_studio / profile_eval / apply_gate / target_roles）
    caps = cap.list_capabilities()
    assert len(caps) == 16


def test_capability_keys_unique():
    keys = [c.key for c in cap.list_capabilities()]
    assert len(keys) == len(set(keys))


def test_dead_link_capabilities_flagged():
    dead = [c.key for c in cap.list_capabilities() if c.status == "dead_link"]
    # P3 已下架 smart_send / company_preview 死链，注册表应无 dead_link 能力
    assert dead == []


def test_capability_matrix_derivable():
    matrix = cap.generate_capability_matrix()
    assert len(matrix) == 16
    assert all({"domain", "key", "title", "surfaces", "requires_browser"} <= set(row) for row in matrix)


def test_web_only_capabilities_do_not_claim_cli():
    # P0 修复回归：resume_optimize / chat_suggestion / company_query 是 Web-only 能力。
    # 历史上误标 surfaces=["web","cli"]，但重组前（P0 前 lakejob_cli）CLI 从未有这三者命令。
    # 注册表作为唯一真相源，不得声明实际不存在的 cli 暴露面，否则下游文档派生会跟着错。
    web_only = {"resume_optimize", "chat_suggestion", "company_query"}
    for c in cap.list_capabilities():
        if c.key in web_only:
            assert "cli" not in c.surfaces, f"{c.key} 不应声明 cli 暴露面（实为 Web-only）"


# ── 命令注册表 / schema 生成 ──
def test_command_count_is_22():
    cmds = cap.list_commands(include_dead=True)
    # P3 后 22；D2 下架 server + restart = 20；D2 撤回 = 恢复 22
    assert len(cmds) == 22


def test_dead_commands_excluded_when_requested():
    active = cap.list_commands(include_dead=False)
    # 22 总数（无 dead_link），活跃 = 22
    assert len(active) == 22
    assert all(c.status != "dead_link" for c in active)


def test_schema_generation_valid_json():
    schema = cap.generate_schema_dict(include_dead=True)
    # 可被 JSON 序列化（无不可序列化对象）
    text = json.dumps(schema, ensure_ascii=False)
    parsed = json.loads(text)
    assert parsed["name"] == "lakejob"
    assert parsed["version"] == cap.SCHEMA_VERSION
    assert len(parsed["commands"]) == 22
    # 每个命令有 name + description
    assert all("name" in c and "description" in c for c in parsed["commands"])


def test_schema_excludes_dead_when_requested():
    schema = cap.generate_schema_dict(include_dead=False)
    names = [c["name"] for c in schema["commands"]]
    assert "smart-send" not in names


def test_schema_command_maps_to_known_capability():
    schema = cap.generate_schema_dict(include_dead=True)
    valid_keys = {c.key for c in cap.list_capabilities()} | {""}
    for cmd in schema["commands"]:
        assert cmd["capability_key"] in valid_keys


# ── 配置统一 ──
def test_resolve_base_url_priority_env_over_settings():
    assert cfg.resolve_base_url("http://env", "http://settings") == "http://env"


def test_resolve_base_url_settings_over_default():
    assert cfg.resolve_base_url(None, "http://settings") == "http://settings"


def test_resolve_base_url_default_when_empty():
    assert cfg.resolve_base_url("", "") == cfg.DEFAULT_BASE_URL
    assert cfg.resolve_base_url(None, None) == cfg.DEFAULT_BASE_URL


# ── 终端能力对比契约（只读派生） ──
def test_capability_contract_derives_from_registry():
    data = cap.generate_capability_contract()
    assert set(data.keys()) == {"capabilities", "commands", "terminals", "caveats"}
    assert data["capabilities"] == cap.generate_capability_matrix()
    assert data["commands"] == cap.generate_schema_dict()["commands"]
    assert [t["key"] for t in data["terminals"]] == ["web", "cli", "agent", "independent"]
    agent = next(t for t in data["terminals"] if t["key"] == "agent")
    assert agent["derived_from"] == "cli"
    valid_keys = {c.key for c in cap.list_capabilities()}
    valid_terms = {t["key"] for t in data["terminals"]}
    for item in data["caveats"]:
        assert set(item.keys()) == {"capability_key", "terminal", "statement", "evidence", "impact"}
        assert item["capability_key"] in valid_keys
        assert item["terminal"] in valid_terms
        assert item["evidence"] and item["impact"]

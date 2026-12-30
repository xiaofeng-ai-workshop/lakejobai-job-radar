---
target_doc: 30-spec/adr-0002-capability-registry-single-source.v1.0.md
category: spec
version: 1.0
status: ✅ 已生效
supersedes:
---

# ADR-0002: 能力注册表 + 配置 单一真相源

> 状态：✅ 已生效
> 创建时间：2026-09-11
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。


## Status
Accepted

## Context
项目长期存在文档 / 调用面漂移：
- 命令数 README 写 18、SKILL 写 16、schema 14、代码实际 20；
- 版本号 README / SKILL / 后端三处各自为政；
- 配置来源不一致：AI Key 已不回显（v4.2），但设置项散在 `settings` 表 + env，
  CLI 用 env、Web 用表，两套来源易冲突。
- `smart_send` / `company_preview` 在 CLI 与 schema 里被宣称，后端无路由（死链）。

根因：没有单一真相源，能力清单、命令、API、配置、版本都是各处手搓。

## Decision
1. **能力注册表** = `core/capabilities.py`：定义全部能力（§3.1）与 CLI 命令级注册表，作为唯一真相源。
   Web / CLI / README / SKILL / schema 都由它派生，禁止在别处手搓。
2. **配置单一真相源**：运行时以 `settings` 表为权威；env 仅作为启动注入 / 回退。
   同一配置项不再允许 CLI 读 env、Web 读表导致两边值不同。
3. **版本号单一真相源**：以 `pyproject.toml` 为准（P4 起由脚本读取生成文档）。

## Consequences
- 正面：命令数 / 描述 / 版本 / 配置一处定义、处处一致；死链在注册表标记 `status=dead_link`，
  下架只需改生成开关，不再漏删。
- 负面：所有调用面与文档改为「读注册表」而非自带副本，需 P0 落地注册表、P3/P4 切换引用方。
- 约束：`core/capabilities.py` 与 `core/config.py` 不得 import 任何适配器，保持纯 core 层。


## Implementation

**落地阶段**：P0（注册表）+ P4（文档归树 + 版本号统一）

**关键改动**：
- `core/capabilities.py`：14 能力 / 20 命令注册表（P0 起；P3 删 2 死链→12 能力 / 20 命令；D2 先下架 server/restart 后撤回，净 0 → **12 能力 / 22 命令**）
- `cli/schema.json`：由 `core.capabilities.generate_schema_dict()` 派生，唯一真相源
- `docs/30-spec/capability-matrix.v1.0.md`：由 `core.capabilities` 实时派生（12 能力 × 22 命令矩阵）
- `core/config.py`：新增 `get_runtime_base_url()`（优先级 env > settings 表 > default，CLI 端已接入）+ `get_version()`（读 pyproject.toml=0.1.0 唯一来源）
- `cli/client.py`：原硬编码 `BASE_URL = os.environ.get(...)` 改为 `get_runtime_base_url()`（P0 收口遗漏，后补）
- `boss_app.py`（P5 拆为 `web/main.py`）：FastAPI `version="1.0.0"` → `get_version()`（统一为 0.1.0）
- `README.md` / `SKILL.md`：命令数声明 + badge 全部对齐注册表

**commit 引用**：`2c46213`（P0+P1 含 capabilities 注册表）→ `4293006`（P4-B 含版本号统一 + 文档命令数一致）→ `8889495`（P5 含目录大搬家）

**决策警示**：P0 注册表建好了 `core/config.py` 但 CLI 没接线，是"声称收口实际没接线"——后续复盘发现并已修。记入 [架构重组方案.md §9.2 决策警示](architecture-reorg.v1.0.md)。

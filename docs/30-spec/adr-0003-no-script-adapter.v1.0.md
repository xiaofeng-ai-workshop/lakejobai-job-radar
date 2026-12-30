---
target_doc: 30-spec/adr-0003-no-script-adapter.v1.0.md
category: spec
version: 1.0
status: ✅ 已生效
supersedes:
---

# ADR-0003: 不设独立"脚本适配器"

> 状态：✅ 已生效
> 创建时间：2026-09-11
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。


## Status
Accepted

## Context
项目当前有三个"调用面"的既视感：
- Web 控制台（给人，浏览器 owner + API server）
- CLI（给 AI Agent，纯 HTTP 客户端）
- 独立脚本 `match_report.py`（批处理 / 定时跑报告）

但实测：CLI 与脚本在架构上是同一件事——都是 HTTP 客户端调 Web API。
脚本的特殊性只是"运行模式"（非交互、长运行、本地产物如报告文件），不是"新能力集合"。

若把脚本列为第三个适配器，就要多维护一份能力矩阵 / 命令注册 / 文档，
会重演 README / SKILL / schema 三处命令数漂移的老路。

## Decision
**不设独立"脚本适配器"。** 批处理 / 定时任务只是 CLI 的"脚本模式"：
- 交互模式（默认）：人 / Agent 实时输入，`lakejob collect --city 武汉`
- 脚本模式：定时 / 批处理，`lakejob batch market-report`、cron、`automation_update`
  本地只跑**非浏览器**逻辑（调 API 拿数据后 import `core/report.py` 生成报告，读 SQLite，不开浏览器）

`match_report.py` 废弃，能力下沉 `core/report.py`，入口改为 `lakejob batch market-report`。
`scripts/`（一次性维护脚本如 `refine_search_kw.py`）保持独立，不纳入适配器。

## Consequences
- 正面：调用面收敛为 web + cli 两个，维护面减半，漂移面收窄。
- 负面：批处理场景需在 CLI 增加 `batch` 子命令壳（P2），且依赖 Web 控制台运行（见 ADR-0001）。
- 约束：CLI 脚本模式绝不自己开浏览器，浏览器需求一律经 Web API 委托。


## Implementation

**落地阶段**：P2（`match_report.py` 删除）+ P5（目录大搬家，无独立脚本目录）

**关键改动**：
- `cli/cli.py`：新增 `collect`（搜索+补齐JD）/ `batch` group（含 `market-report` / `match-report`）/ `doctor` / `relogin` 等子命令
- `lakejob_cli/` → `cli/` 搬移（P5）
- `match_report.py` 删除（P2）：采集能力迁入 `lakejob collect`（调 `/api/jobs/search` + 新增 `/api/jobs/fetch-details`）；报告能力迁入 `lakejob batch {market,match}-report`（读 SQLite，调 `core.analyze` + `core.report`）
- `boss_geo.py` 370 行删除（D2 顺手清理，零代码引用）
- 浏览器互斥问题自动解决：CLI/script 不再自开 Firefox profile，所有浏览器操作都走 Web 端 → 自然互斥
- `cli/schema.json` 派生命令：现 **22 条**（P0 的 20 + P2 加 3：collect/batch market-report/batch match-report；P3 减 1 smart-send；D2 撤回后 server/restart 又恢复 = 22）

**commit 引用**：`0ccfb3f`（P2 含 match_report 删除 + 3 CLI 新命令）→ `8889495`（P5 含 lakejob_cli → cli 搬移）→ `b30afc0`（D2 下架 + 全文档同步）→ D2 撤回 commit（恢复 server/restart，底层 = `python -m web.main`）

**决策警示**：旧 `lakejob server` / `lakejob restart` 命令硬编码 `boss_app.py` 路径，P5 后文件已删命令还挂着。**D2 走了一个来回**：先下架（commit `b30afc0`），但用户回测时发现这两条命令的"一键起停服务"能力仍有价值，于是 D2 撤回——恢复 `server` / `restart` 但底层实现从 `python boss_app.py` 改为 `python -m web.main`。记入 [架构重组方案.md §9.2 决策警示](architecture-reorg.v1.0.md)。

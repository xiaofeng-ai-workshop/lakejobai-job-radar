---
target_doc: 30-spec/adr-0001-browser-singleton-web.v1.0.md
category: spec
version: 1.0
status: ✅ 已生效
supersedes:
---

# ADR-0001: 浏览器（Firefox profile）单例归 Web 控制台独占

> 状态：✅ 已生效
> 创建时间：2026-09-11
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。


## Status
Accepted

## Context
BOSS 直聘的浏览器操作依赖一个 Firefox profile（登录态、cookie）。当前存在多个调用面会触发浏览器：
- Web 控制台（`boss_app.py`）自己 import `boss_firefox` 直接驱动；
- 独立脚本 `match_report.py` 也自己 import `boss_firefox` 直接驱动；
- CLI 是纯 HTTP 客户端，不直接开浏览器。

Firefox profile 不能同时被两个进程持有，否则登录态互相踩、点击错乱、数据污染。
现状中 Web 与脚本不能同时跑（项目记忆已记载），互斥死结一直没解开。

## Decision
浏览器单例**唯一 owner 是 Web 控制台进程**。CLI（含脚本模式）绝不自己开浏览器，
所有浏览器相关操作（采集、投递、聊天监控）一律委托运行中的 Web 控制台（经 API）。
独立脚本 `match_report.py` 废弃，其批处理能力改走 CLI 脚本模式 → Web API（决策③）。

## Consequences
- 正面：互斥死结彻底解开；多调用面可安全并发提交任务（配合 ADR 后续浏览器操作锁）。
- 负面：CLI / 脚本执行浏览器操作前必须确保 Web 控制台在运行；需 P2 实现浏览器操作锁做并发排队。
- 约束：core 层的 `scrape.py` 只在 Web 进程内被真正实例化，CLI 只发 API 请求。


## Implementation

**落地阶段**：P2（架构重组方案 §6）

**关键改动**：
- `core/scrape.py`：新文件，提供 `browser_session()` async 上下文管理器（进程内 `asyncio.Lock` + 最小间隔 + 每日上限）
- `web/routers/{jobs,apply,analyze,chat,settings,system}.py`：49 路由中**11 个会操作 Firefox 页面的**统一包 `async with browser_session(...)`
- `boss_app.py`（P5 拆为 `web/main.py`）原 `browser_sync_lock` 全局锁删除
- `tests/test_scrape.py`：6 项 BrowserGate 单测（lock/busy/min-interval/daily-limit/reset_gate）

**commit 引用**：`2c46213`（P0+P1）→ `0ccfb3f`（P2 含 BrowserGate）→ `b830ef0`（P4 含 4 文档归树）

**决策警示**：P2 初版只包了 7 个路由，后续复盘发现漏 5 个（`apply`/`apply-batch`/`open-conversation`/`heartbeat`/`navigate-chat`），已全部补齐——记入 [架构重组方案.md §9.2 决策警示](architecture-reorg.v1.0.md)。

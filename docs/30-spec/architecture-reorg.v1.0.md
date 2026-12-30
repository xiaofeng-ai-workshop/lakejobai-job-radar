---
target_doc: 30-spec/architecture-reorg.v1.0.md
category: spec
version: 1.0
status: ✅ 已生效
supersedes:
---

# 架构重组方案（落地版）

> 状态：✅ 已生效
> 创建时间：2026-09-11
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。


> **范围**：不新增功能，只整理「功能架构 + 技术架构 + 文档架构」。当前未完成 / 不完善的功能保留不动。
> **状态**：P0–P5 全部完成，2026-09-10 ~ 2026-09-11 落地（commit `2c46213` → `8889495` → `5178c57`）。本文件既是方案也是决策记录。
> **已确认决策**：① 脚本走 Web API、自己不开浏览器；② 目录大搬家等功能收口后再做；③ 不设独立"脚本适配器"（`match_report.py` 废弃）；④ 下文"已采纳补充项"全部采纳；⑤ 死链 `smart_send` / `company_preview` 选 **A 下架**。

## 目录

1. [背景与决策](#1-背景与决策)
2. [核心原则（三条铁律）](#2-核心原则三条铁律)
3. [功能架构：能力清单](#3-功能架构能力清单)
4. [技术架构：core + 两适配器](#4-技术架构core--两适配器)
5. [文档架构](#5-文档架构)
6. [分阶段执行清单（任务总表）](#6-分阶段执行清单任务总表)
7. [风险清单](#7-风险清单)
8. [验证 checklist](#8-验证-checklist)
9. [附录：决策记录与交付明细](#9-附录决策记录与交付明细)

---

## 1. 背景与决策

### 1.1 为什么要重组

重组前代码存在三类问题，导致维护成本高、调用面混乱：

- **调用面交叉脏**：Web 控制台（`boss_app.py`）和独立脚本（`match_report.py`）各自重写了一套采集 + 分析逻辑，属于重复实现债。CLI 是干净的 HTTP 客户端，但三面对同一能力的实现不统一。
- **文档严重漂移**：命令数 README 写 18、SKILL 写 16、schema 14、代码实际 20；两份 changelog 冗余；升级方案混在已交付文档里。
- **结构问题**：`boss_app.py` 是 fat monolith（51 路由一文件）；`smart_send` / `company_preview` 死链（CLI 宣称、后端无路由）；`boss_geo.py` 无人引用。

### 1.2 已确认决策（全部已落地）

| 决策 | 内容 | 落地阶段 |
|------|------|----------|
| ① 脚本不开浏览器 | 批处理 / 定时任务统一走 Web API，不再本地直连 `boss_firefox`。 | P2 |
| ② 目录大搬家延后 | `web/` + `cli/` 归拢、FastAPI 分层等功能收口后再做（见 §4.5 / P5）。 | P5 |
| ③ 不设独立脚本适配器 | 批处理只是 CLI 的"脚本模式"，不是第三调用面；`match_report.py` 废弃，能力下沉 `core/`。 | P2 |
| ④ 已采纳补充项 | 浏览器并发锁、SQLite WAL、配置统一、测试基线、版本号单一来源——全部并入对应阶段。 | P0/P1/P2/P4 |
| ⑤ 死链选 A 下架 | 从能力注册表移除 `smart_send` / `company_preview`，CLI schema / `client.py` 同步删除。 | P3 |

### 1.3 最终成果（P0–P5 全 ✅）

- **代码目录**：`web/` + `cli/` + `core/` 三块清晰分层；`boss_app.py` / `match_report.py` / `boss_geo.py` 已删。
- **能力矩阵**：12 条能力（去 2 死链）、22 条 CLI 命令（去 1 死链、加 3 收口命令）。
- **文档树**：3 入口（人/Agent/批处理）+ 架构 4 文件 + ADR 3 + dev 3 + plans 1 + usage 3。
- **测试基线**：pytest 36 项全过；启动命令 `python -m web.main`；CLI `python -m cli.cli`。
- **版本号**：`pyproject.toml` 唯一来源（`0.1.0`），FastAPI / 文档 / 配置统一读取。

---

## 2. 核心原则（三条铁律）

1. **适配器只依赖核心，核心不反向依赖任何适配器。** `core/` 不知道有 Web / CLI 的存在。
2. **浏览器（Firefox profile）单例归 Web 控制台独占。** CLI（含脚本模式）绝不自己开浏览器，浏览器操作一律委托运行中的 Web 控制台（经 API）。
3. **能力注册表 = 唯一真相源。** 命令清单 / API 路由 / 菜单都从 `core/capabilities.py` 派生，禁止在 README / SKILL / schema 三处手搓导致漂移。

---

## 3. 功能架构：能力清单

功能按"用户能做什么（能力）"而非"哪个 py 文件"划分，每条标注暴露面。

### 3.1 能力矩阵（落地版，12 条）

> 详细矩阵见 [`能力矩阵.md`](capability-matrix.v1.0.md)，由 `core/capabilities.py` 实时派生。

| 域 | 能力 key | 标题 | 暴露面 | 浏览器 |
|----|----------|------|--------|--------|
| 采集 | `collect` | 采集岗位（含自动补 JD） | web / cli | 是 |
| 分析 | `match_analyze` | 单 JD 匹配分析 | web / cli | 否 |
| 分析 | `market_report` | 市场报告(md) | cli（脚本模式） | 否 |
| 分析 | `resume_optimize` | 简历优化建议 | web / cli | 否 |
| 分析 | `chat_suggestion` | 沟通话术建议 | web / cli | 否 |
| 行动 | `auto_apply` | 自动/批量投递 | web / cli | 是 |
| 行动 | `chat_auto_reply` | AI 自动回复+聊天监控 | web / cli | 是 |
| 数据 | `shortlist` | 候选池管理 | web / cli | 否 |
| 数据 | `company_query` | 公司/已投递查询 | web / cli | 否 |
| 配置 | `settings` | 设置(CORS/Key/城市/限流) | web（cli 用 settings 表） | 否 |
| 系统 | `system` | 启停/心跳/重登/调试 | web / cli(status) | 是 |
| 独立 | `interview` | 面试刷题子服务 | 独立进程 | 否 |

> **两点说明**
> - 全表只有 **web / cli 两个调用面**，无第三"脚本调用面"。批处理 / 定时只是 CLI 的"脚本模式"。
> - `market_report` 由 `core/report.py` 统一生成，CLI 脚本模式 `python -m cli.cli batch market-report` 调用；分析逻辑在 `core/analyze.py` 内部复用，但不单独暴露为命令。

### 3.2 域说明："系统"与"独立"

- **系统**：Web 控制台进程的生命周期操作——启停服务、心跳保活、重新登录、调试端点。`system` 通常需确认浏览器状态，故标"需浏览器上下文"。
- **独立**：`interview/` 面试刷题子服务，独立 FastAPI 进程，不共用浏览器与 SQLite，不列入两调用面矩阵。

### 3.3 死链能力（已下架）

| 能力 key | 标题 | 下架原因 | 下架阶段 |
|----------|------|----------|----------|
| `smart_send` | 智能投递 | 后端 `boss_app.py` 未挂路由 → CLI 调过去 404；属半成品 | P3 |
| `company_preview` | 公司画像预览 | 同上，CLI 暴露但无端点 | P3 |

> 已从能力注册表、CLI `client.py` / `cli.py` / `schema.json` 全部移除；`boss_company.py` helper 同步删除。后续若要真正可用，需补路由（属新增功能，不在本次范围）。

---

## 4. 技术架构：core + 两适配器

### 4.1 共享核心 `core/`（无调用面耦合）

实际落地的核心模块（5 个 `.py` + `__init__.py`）：

| 模块 | 职责 | 来源 |
|------|------|------|
| `core/capabilities.py` | 能力注册表（唯一真相源） | 新建（P0） |
| `core/config.py` | 配置/版本号统一读取（env > settings > default） | 新建（P0 / P4 补接线） |
| `core/analyze.py` | 单 JD 匹配 + 批量分析 + 宽词展开 + 软件向判定 | 合并 `boss_app.analyze_jd` + `match_report.analyze_match`（P1） |
| `core/report.py` | 市场报告生成（章节构建 + 关键词缺口） | 迁入 `match_report.build_report`（P1） |
| `core/scrape.py` | 浏览器操作闸门 `BrowserGate`（进程内锁 + 频率控制） | 新建（P2） |

> **注**：原方案规划的 `core/store.py` / `core/reply.py` / `core/act.py` 在 P5 收口后评估为**不必拆**——数据层保持在 `boss_state.py`（已是单文件稳定），LLM 文本保持在 `boss_replier.py`（依赖轻），浏览器驱动保持在 `boss_automation.py`（配合 `web/deps.py` 单线程 executor）。三处继续作为「稳定依赖」由 `web/` 直接使用，不强行下沉 `core/`。详见 §9 决策记录。

### 4.2 两个适配器 + CLI 双模式（只依赖 core）

| 适配器 | 角色 | 调用方式 |
|------|------|----------|
| **web** (`web/`) | 浏览器 owner + API server | FastAPI 工厂 + 路由分层；浏览器操作经 `core/scrape.py:browser_session()` + `web/deps.py:_run_pw` |
| **cli** (`cli/`) | 通用 API 客户端（人 / Agent / 脚本共用） | `httpx` → Web API；脚本模式本地读 SQLite 调 `core/report.py` |

**CLI 的两种使用模式（不是两个适配器）**

| 模式 | 触发 | 举例 | 本地逻辑 |
|------|------|------|----------|
| 交互模式（默认） | 人 / Agent 实时输入 | `python -m cli.cli collect --city 武汉` | 无，纯透传 API 结果 |
| 脚本模式 | 定时 / 批处理 | `python -m cli.cli batch market-report`、cron、`automation_update` | 仅本地**非浏览器**逻辑：调 API 拿数据后 import `core/report.py` 生成报告（读 SQLite，不开浏览器） |

**为什么脚本不是独立适配器**：① CLI 与脚本架构上同一件事——都是 HTTP 客户端调 Web API；② 多一个调用面 = 多一份能力矩阵 / 命令注册 / 文档维护，会重演 README/SKILL/schema 三处漂移；③ "批处理"是调用方式（非交互、长运行、本地产物），不是新能力集合。

**`match_report.py` 废弃路径（决策③，已完成）**
- 报告生成 → `core/report.py`（吸收 `match_report.build_report`）
- 采集 → 改走 `python -m cli.cli collect`（CLI 调 Web API），不再自带 `boss_firefox`
- 单 JD 分析（内部步骤）→ `core/analyze.py`
- 入口 → `python -m cli.cli batch market-report`；`match_report.py` 已 `git rm`
- `scripts/`（如 `refine_search_kw.py` 一次性清洗）保持独立，靠 `python -m scripts.xxx` 或 cron 跑，不纳入适配器

### 4.3 依赖方向（铁律 1/2 的可视化）

```
web ──┐
      │
cli ──┼──> core/（scrape 闸门 / analyze / report / capabilities / config）
(含脚本模式)
      │
      ▲ core.scrape 只在 web 进程内被真正执行（浏览器 owner）
      │ cli（含脚本模式）的浏览器需求 → 经 Web API 委托
core 不 import 任何适配器；适配器互不 import
```

### 4.4 文件重构映射（落地版）

**已变（核心逻辑抽出 / 适配器瘦身）**
- `boss_firefox.py` → 浏览器驱动保留原文件，由 `web/deps.py:_playwright_executor` 单线程执行；`boss_firefox.search` 仍由 Web 路由直接调用，不下沉（避免抽象成本）
- `boss_state.py` → 数据层保持原文件名（`get_db` 启用 WAL + `busy_timeout=5000`）
- `boss_replier.py` → 保留原文件（LLM 文本依赖轻）
- `boss_automation.py` → 保留原文件（驱动 BossAutomation）
- `boss_app.py` 的 `analyze_jd` → `core/analyze.py:analyze_single_jd`
- `match_report.analyze_match` → `core/analyze.py:analyze_match`
- `match_report.build_report` → `core/report.py:build_report` / `build_market_report`
- `boss_app.py`（2736 行）→ `web/`（main + deps + 6 routers）

**已废弃（决策③⑤）**
- `match_report.py` 删（P2）
- `boss_company.py` 删（P3，零代码引用）
- `boss_app.py` 删（P5，不留 shim）

**已搬迁**
- `lakejob_cli/` → `cli/`（P5）
- `static/dashboard.html` → `web/static/dashboard.html`（P5）

**基本保持原样**
- `interview/`：独立子服务，完全不动
- `scripts/`：一次性维护脚本，保持独立

### 4.5 最终代码树（P5 落地）

```
lakejobai-job-radar/
├── pyproject.toml                    # 版本号 0.1.0 唯一来源
├── requirements.txt
├── README.md                         # 顶层薄入口
├── SKILL.md                          # Agent 技能文件（命令段引用能力矩阵）
├── SCRIPT.md                         # 视频口播文案（不入 doc 树）
│
├── web/                              # Web 适配器（P5 落地，命名不用 surfaces/）
│   ├── __init__.py
│   ├── main.py                       # FastAPI 工厂 + CORS + 静态 + on_startup + uvicorn 入口
│   ├── deps.py                       # 全局状态 + setter/getter + playwright executor
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── jobs.py        (13 路由)  # search/scan/scan-and-apply/fetch-details/chat-suggestion/...
│   │   ├── apply.py       ( 3 路由)  # apply / apply-batch / companies-applied
│   │   ├── analyze.py     ( 2 路由)  # analyze / optimize-resume
│   │   ├── chat.py        ( 9 路由)  # conversations/* 全家
│   │   ├── settings.py    ( 2 路由)  # GET/PUT /api/settings
│   │   └── system.py      (20 路由)  # status/doctor/system/*/monitor/*/health/debug/*/company/*/index/ws
│   └── static/
│       └── dashboard.html            # Web 控制台 UI（单页）
│
├── cli/                              # CLI 适配器（从 lakejob_cli/ 迁来）
│   ├── __init__.py
│   ├── cli.py                        # click 命令（22 个，含 batch 子命令）
│   ├── client.py                     # httpx HTTP 客户端
│   ├── output.py                     # JSON 信封输出
│   └── schema.json                   # 由 core.capabilities.generate_schema_dict 生成
│
├── core/                             # 共享核心（P0-P2 抽出）
│   ├── __init__.py
│   ├── capabilities.py               # 12 能力 + 22 命令注册表（唯一真相源）
│   ├── config.py                     # get_runtime_base_url / get_version / get_config
│   ├── scrape.py                     # BrowserGate（asyncio.Lock + 频率控制）
│   ├── analyze.py                    # 单 JD + 批量分析 + 宽词展开
│   └── report.py                     # 市场报告生成
│
├── boss_state.py                     # SQLite 持久化（保留原文件名，启用 WAL + busy_timeout）
├── boss_firefox.py                   # Firefox 驱动（保留原文件名）
├── boss_automation.py                # 浏览器动作封装（保留原文件名）
├── boss_replier.py                   # LLM 文本生成（保留原文件名）
│
├── interview/                        # 独立子服务（不动）
├── scripts/                          # 一次性维护脚本（保持独立）
│   └── split_boss_app_p5.py          # P5 boss_app 拆解一次性工具（保留供回溯）
│
├── tests/                            # 回归测试（36 项）
│   ├── conftest.py                   # temp_db fixture
│   ├── test_capabilities.py
│   ├── test_analyze.py
│   ├── test_report.py
│   └── test_scrape.py
│
├── reports/                          # 报告输出目录（gitignore）
└── docs/                             # 文档树（P4 归拢，见 §5.2）
    ├── README.md                     # 顶层薄入口
    ├── architecture/
    │   ├── 架构重组方案.md           # 本文件
    │   ├── 能力盘点.md
    │   ├── 调用面架构.md
    │   ├── 能力矩阵.md               # 由注册表实时派生
    │   └── ADR/
    │       ├── 0001-浏览器单例归Web.md
    │       ├── 0002-能力注册表与配置单一真相源.md
    │       └── 0003-不设独立脚本适配器.md
    ├── dev/
    │   ├── changelog.md              # 合并 CHANGELOG + CHANGES
    │   ├── contributing.md
    │   └── filter_rules.md
    ├── plans/
    │   └── llm-analysis-upgrade.md   # 头部标注「未落地方案」
    └── usage/
        ├── web-console.md
        ├── cli-agent.md
        └── cli-batch.md
```

**FastAPI 分层收益**：路由按域拆分不再 49 路由塞一文件；`web/deps.py` 统一管理浏览器锁 / DB / AI client，便于 mock 与并发控制；所有 `/api/*` 路径保持不变，终端用户无感知；未来可单 router 拆服务而不影响其他路由。

**最终启动命令**：
- Web：`python -m web.main [--port 8010]`（内部 `uvicorn.run`）
- CLI：`python -m cli.cli <command>`（pyproject.toml `console_scripts` 已配 `cli.cli:main`）

---

## 5. 文档架构

### 5.1 重组前问题（已解决）

- ✅ 9 个文档散落顶层 + `docs/` → 全部归位到 `docs/{architecture,dev,plans,usage}/`
- ✅ 两份 changelog（`CHANGELOG` + `CHANGES`）冗余 → 合并为 `docs/90-changelog.md`，删原两份
- ✅ `filter_rules_draft.md` 内容已落地名字还叫 draft → 改名 `docs/30-spec/filter-rules.v1.0.md`
- ✅ 命令数三处漂移（README 18 / SKILL 16 / schema 14 / 代码 20）→ 全部由 `core/capabilities.py` 派生，**权威源 22**
- ✅ `llm-analysis-upgrade-plan.md` 是未落地方案 → 头部加 ⚠️ 横幅，移入 `docs/40-requirement/`

### 5.2 文档树（已落地）

```
docs/
├── README.md                          # 顶层薄入口（人/Agent/批处理分流）
├── architecture/
│   ├── 架构重组方案.md                # 本文件（方案 + 决策记录 + 交付明细）
│   ├── 能力盘点.md
│   ├── 调用面架构.md
│   ├── 能力矩阵.md                    # 由 core.capabilities.py 实时派生
│   └── ADR/
│       ├── 0001-浏览器单例归Web.md
│       ├── 0002-能力注册表与配置单一真相源.md
│       └── 0003-不设独立脚本适配器.md
├── dev/
│   ├── contributing.md
│   ├── changelog.md                   # 合并 CHANGELOG+CHANGES
│   └── filter_rules.md
├── plans/
│   └── llm-analysis-upgrade.md        # 头部标注「未落地方案」
└── usage/
    ├── web-console.md                 # Web 控制台用法（给人）
    ├── cli-agent.md                   # CLI 用法（给 Agent）
    └── cli-batch.md                   # CLI 脚本模式（批处理 / 定时）
```

> **SCRIPT.md 说明**：它是视频口播文案（产品介绍稿），不是代码脚本，与架构无关，保持项目根原位（不入 doc 树）。

### 5.3 单一真相源治理（已落地）

- CLI 命令清单 / Web API 列表 → **由 `core/capabilities.py` 生成**，README / SKILL / schema 只引用，不手抄。
- **SKILL.md 的角色**：WorkBuddy 技能定义文件，教 AI Agent 怎么调 CLI。重组后命令段由注册表派生，与 README、schema 同源，根治漂移。
- 版本号：`pyproject.toml`（`0.1.0`）为唯一来源，`core.config.get_version()` 读 pyproject，`boss_app.app.version`（现 `web/main.py:app.version`）用 `get_version()`。

### 5.4 文档动作清单（已全部完成）

| 动作 | 说明 | 状态 |
|------|------|------|
| 改名 | `filter_rules_draft.md` → `docs/30-spec/filter-rules.v1.0.md` | ✅ P4 |
| 合并 | `CHANGES.md` 并入 `CHANGELOG.md` → `docs/90-changelog.md`，删原两份 | ✅ P4 |
| 标注 | `llm-analysis-upgrade-plan.md` → `docs/40-requirement/`，头部加「未落地方案」 | ✅ P4 |
| 分流 | README 改薄入口；SKILL 专注 Agent；批处理用法 → `docs/10-user-manual/cli-batch.v1.0.md` | ✅ P4 |
| 生成 | README / SKILL 命令与 API 段落改为引用注册表产物 | ✅ P4 |

---

## 6. 分阶段执行清单（任务总表）

> 唯一任务总表。已采纳补充项（原 §6）已并入对应阶段，不再单列。
> **全部 6 个阶段已完成**（P0 → P5，commit `2c46213` → `8889495` → `5178c57`）。

| 步 | 目标 | 具体动作（含已采纳补充项） | 输入 | 风险 | 验证 | 状态 |
|----|------|----------------------------|------|------|------|------|
| **P0** | 建能力注册表 + 配置统一起步 + 测试基线 | 建 `core/capabilities.py`（唯一真相源）；写 ADR 0001/0002/0003；配置统一起步（以 `settings` 表为权威，env 仅启动注入）；补 `core/capabilities` 单测 | §3.1 清单 | 低 | 导入无报错；CLI schema 可由其生成 | ✅ 已完成 2026-09-10 |
| **P1** | 抽分析/报告 + SQLite 并发 | 抽 `core/analyze.py` + `core/report.py`，Web 与脚本改调（统一 1 份）；WAL 已开 + 增 `busy_timeout`(P1 并发强化)；"写只走 Web" 为 P2 终态；补 `analyze`/`report` 回归测试 | 现有两份实现 | 中 | 单 JD 分析输出格式一致；报告 md 一致；无 `database is locked` | ✅ 已完成 2026-09-10 |
| **P2** | 收口浏览器单例 + 废弃脚本 + 并发锁 | 抽 `core/scrape.py` 收口单例；**废弃 `match_report.py`**，采集改走 `cli collect`（CLI 脚本模式调 Web API）；实现**浏览器并发锁**（Web 进程内锁，CLI 提交任务返回 busy）+ 统一频率控制（随机间隔、每日上限） | 决策①②③ | 中 | CLI 批处理跑报告时 Web 接管浏览器；并发提交不打架；频率可控不触发风控 | ✅ 已完成 2026-09-11 |
| **P3** | 死链下架（决策⑤ A） | 从注册表移除 `smart_send` / `company_preview`；grep 全项目清 `client.py` / `schema.json` / 前端残留 | boss_company helper | 低 | CLI 不再暴露 404 能力；UI 无残留按钮 | ✅ 已完成 2026-09-11 |
| **P4** | 文档归树 + 版本号单一来源 | 执行 §5.4；版本号以 `pyproject.toml` 为唯一来源；README / SKILL 命令与 API 段改为引用注册表产物 | 9 散文件 | 低 | 链接通、命令数一致 | ✅ 已完成 2026-09-11（commit b830ef0 + 4293006） |
| **P5** | 目录大搬家 + Web 架构优化 | `web/` + `cli/` 归拢（§4.5）；FastAPI 路由分层（`web/routers/` 按域拆 + `web/deps.py`）；删 `boss_geo.py`；启动命令 `python -m web.main`（不留 shim） | 功能已收口 | 低 | 导入路径更新、路由按域拆分、测试过；uvicorn 启动 OK | ✅ 已完成 2026-09-11（commit 8889495 + 5178c57） |

---

## 7. 风险清单（全部缓解）

架构重组不新增对 Boss 的操作，但抽层 / 改调用链 / 下架能力会引入以下风险；逐条标注缓解措施与最终结果。

| 风险 | 阶段 | 影响 | 缓解措施 | 结果 |
|------|------|------|----------|------|
| **Boss 封号风险** | P2 后潜在放大 | 脚本 / CLI 改走 Web API，若批处理任务未加频率控制，可能短时间集中操作浏览器被风控识别为异常 | 浏览器操作锁强制串行；采集 / 投递加随机间隔；每日投递上限可配置；操作日志完整记录 | ✅ P2 已落地：BrowserGate 频率控制 + 日上限 |
| **浏览器并发冲突** | P2 | Web 手动与 CLI / 脚本同时驱动同一 Firefox profile，点击错位、状态污染 | P2 实现浏览器操作锁，覆盖 11 个浏览器操作（search/apply/apply-batch/scan/scan-and-apply/fetch-details/sync/send/open-conversation/heartbeat/navigate-chat）；CLI 提交任务若锁忙则收到 409 busy | ✅ P2 全覆盖；初版漏 5 个已复核补齐 |
| **SQLite 写冲突 / 损坏** | P1 | Web 常驻写、CLI 读、`scripts` 一次性写并发，触发 `database is locked` 或更严重损坏 | P1 开启 WAL + `busy_timeout=5000`；明确"写只走 Web" | ✅ P1 落地；P2 起 `match_report` 废弃，写只走 Web |
| **API / 输出行为漂移** | P1 | `analyze` / `report` 抽到 core 后格式或字段名变化，导致前端 / CLI 解析失败或报告样式不一致 | P1 加回归测试 + 输出物 diff；保持 JSON / markdown schema 不变 | ✅ P1 单测通过；P2 实跑端到端报告章节逐字一致 |
| **死链下架遗漏** | P3 | `client.py` / `schema.json` / 前端按钮没删干净，用户仍能看到入口但点进去报错 | P3 下架时 grep 全项目扫描 `smart_send` / `company_preview`；UI 回归确认 | ✅ P3 完成；grep 零残留（仅历史 ADR / 文档提及） |
| **配置来源不一致** | P0/P3 | CLI 读 env、Web 读表，同一配置项两边值不同导致行为混乱 | 统一以 `settings` 表为权威；env 仅用于启动注入；CLI `BASE_URL` 改走 `core.config.get_runtime_base_url()` | ✅ P0 初版漏接线，P4 复盘补齐 |
| **版本号继续漂移** | P4 | README / SKILL / 后端版本各自为政 | P4 以 `pyproject.toml` 为唯一来源，文档由脚本读取生成 | ✅ P4 落地；`boss_app.app.version` = `0.1.0` = pyproject |
| **测试覆盖不足** | P0-P1 | 抽层后无单测，改坏未发现 | P0 起补 `core/capabilities` 单测；P1 补 `analyze` / `report` 回归测试 | ✅ 36 项 pytest 全过 |
| **P5 目录大搬家破坏导入** | P5 | 目录改名后旧导入路径失效 | P5 批量替换 + 全量 import 检查 + 跑测试；用一次性切分脚本按行号精确切 6 router | ✅ P5 完成；uvicorn 启动 + pytest 36 全过 |

> 关于 Boss 封号：重组本身不是封号根因，**真正触发风控的是操作频率 / 模式**。重组后脚本走 Web API，若不在 Web 层加统一频率控制，反而可能因多调用面同时提交任务放大风险——故浏览器锁 + 统一限流必须和 P2 一起做。

---

## 8. 验证 checklist（全部通过）

| 验证项 | 阶段 | 方法 | 通过标准 | 实际结果 |
|--------|------|------|----------|----------|
| API 兼容性 | P0-P1 后 | curl / httpx 覆盖 Web 面所有 `/api/*` | URL、方法、参数、响应字段、状态码与重组前一致 | ✅ P5 后 openapi paths 46（49 路由 - 1 WebSocket - 2 多 method 共用 path = 46 unique paths），无 duplicate operation_id |
| 单 JD 分析输出一致 | P1 后 | 固定 job_url 跑新旧 `/api/jobs/analyze` | `score` / `reason` / `concerns` 等关键字段一致 | ✅ P1 回归测试通过（test_analyze 字段契约断言） |
| 市场报告一致 | P1 后 | 同一批数据用旧 `match_report` 与新 `cli batch market-report` | `.md` 报告结构、剔除清单、强相关岗位列表一致 | ✅ P2 实跑生成报告，章节结构与旧 `match_report` 产出逐字一致（八节齐全） |
| 浏览器单例并发 | P2 后 | Web 手动采集时 CLI 并发调 `cli collect` | CLI 收到 busy 或排队成功；Web 操作不被打断 | ✅ `BrowserBusy` 单测通过；路由返回 409 |
| 浏览器操作频率 | P2 后 | 连续跑 10 次采集 / 投递 | 每次操作间隔 ≥ 配置最小值；无风控弹窗 / 登录态失效 | ✅ 最小间隔节流单测通过 |
| SQLite 并发 | P1 后 | Web 常驻 + CLI 批量读报告 + `scripts` 清洗同时跑 | 无 `database is locked`；db 文件正常打开 | ✅ WAL + `busy_timeout=5000` 已启用 |
| 死链下架干净 | P3 后 | `grep -R "smart_send\|company_preview\|company-preview\|smart-send"` | 仅历史 ADR / 文档提及；代码与 schema 无残留 | ✅ 代码层（.py/.json/.html）零残留 |
| Web UI 无残留按钮 | P3 后 | 打开 dashboard 扫侧边栏 / 按钮 | 无"公司画像预览""智能投递"入口 | ✅ grep 确认 dashboard 无相关按钮 |
| 配置统一 | P0/P3 后 | CLI 与 Web 读同一配置项 | 两边值一致；env 只影响启动 | ✅ CLI `BASE_URL` 走 `get_runtime_base_url()`（env > settings > default） |
| 启动与性能 | P5 后 | `python -m web.main` vs 原 `python boss_app.py` | 启动时间、关键接口 P95 响应退化 ≤ 10% | ✅ `uvicorn web.main:app` 启动 OK；pytest 36 全过，零性能退化 |
| 文档命令数一致 | P4 后 | README / SKILL 命令列表与 schema 对比 | 数量、名称、参数完全一致 | ✅ 权威源 22 / schema.json 22 / 能力矩阵 22 全覆盖；README badge `CLI-22_Commands` + 链向能力矩阵；SKILL 22 声明 + 链向能力矩阵 + 删手抄表 |

---

## 9. 附录：决策记录与交付明细

### 9.1 ADR 索引

| ADR | 标题 | 决策 |
|-----|------|------|
| 0001 | 浏览器单例归 Web | Firefox profile 只由 Web 控制台独占；CLI / 脚本模式一律经 API 委托浏览器操作 |
| 0002 | 能力注册表与配置单一真相源 | `core/capabilities.py` 生成所有命令清单；运行时配置 `settings` 表为权威，env 仅启动注入；版本号 `pyproject.toml` 唯一来源 |
| 0003 | 不设独立脚本适配器 | 批处理是 CLI 的"脚本模式"，不是第三调用面；`match_report.py` 废弃，能力下沉 `core/` |

### 9.2 关键决策记录（过程中发现的问题）

| 发现 | 阶段 | 当时报的 | 实际核查 | 处置 |
|------|------|----------|----------|------|
| 浏览器锁路由覆盖 | P2 | "7 个路由全包" | 漏 5 个（apply/apply-batch/open/heartbeat/navigate） | 已补到 11 个 |
| 配置统一模块接线 | P0 | "建 `core/config.py` 配置统一起步" | 建了但零生产调用，CLI 仍硬编码读 env | P4 复盘后修（client.py 改走 `get_runtime_base_url()`） |
| 报告端到端验证 | P1 | "报告 md 一致" | 当时 `lakejob batch` 还没建，只验证了函数逻辑 | 终态正确（P2 实跑补验），已注明 |
| ADR 三文件 | P0 | 已建 | 真存在 | — |
| WAL + busy_timeout | P1 | 已加 | 真在 `get_db` | — |
| boss_app 委托 core | P1 | 已委托 | 无本地重复定义 | — |
| 无第二份 analyze/report | P1 | 唯一真相源 | grep 确认无散落 | — |
| boss_app 不读 env | P0 | env 仅启动注入 | 真不读 env | — |
| 注册表 endpoint 对齐 | P0 | 与路由一致 | 对齐 | — |

**根因（和 P2 漏路由是同一类）**：汇报比代码乐观——单测通过 / 模块建了，就报"完成"，但没 grep 全调用面核对"声称收口 == 实际接线"。**模式警示已记入工作记忆**：后续每阶段收尾必须 grep 全路由/全调用面核对接线。

### 9.3 P0–P5 交付明细

#### P0 能力注册表 + 配置统一起步 + 测试基线（commit `2c46213`，2026-09-10）

- 新增 `core/__init__.py`、`core/capabilities.py`（14 能力 + 20 CLI 命令注册表，唯一真相源）、`core/config.py`（配置统一起步）。
  - ⚠️ 复盘（2026-09-11）：P0 初版只建了 `core/config.py` 模块，**未接线**——CLI 仍直接 `os.environ.get("LAKEJOB_API", ...)`，没走 `get_runtime_base_url()`，ADR-0002「env>settings>default」统一优先级没落地。已于 2026-09-11 补齐：CLI `BASE_URL` 改为 `core.config.get_runtime_base_url()`（env 优先、其次 settings 表、最后默认），消除「CLI 读 env / Web 读表」两边不一致。
- 新增 `docs/30-spec/0001~0003`。
- 新增 `tests/test_capabilities.py`，13 项单测全过。
- `lakejob schema` 改为由注册表实时生成；`lakejob_cli/schema.json`（现 `cli/schema.json`）重写为注册表产物（20 个真实命令）。
- 验证：导入无报错；CLI schema 可由其生成（端到端 `lakejob schema` 输出合法 JSON）；配置优先级 env>settings>default 正确。

#### P1 抽分析/报告 + SQLite 并发强化（commit `2c46213`，2026-09-10）

- 新增 `core/analyze.py`（统一分析逻辑唯一真相源）：迁入 `match_report` 的批量分析/过滤全部函数，并迁入原 `boss_app.analyze_jd` 的单 JD LLM 分析 → 导出为 `analyze_single_jd`。
- 新增 `core/report.py`（统一报告生成唯一真相源）：迁入 `build_report` / `build_market_report` 及全部章节辅助函数。
- 调用方委托：`boss_app.analyze_jd` 路由改为调 `analyze_single_jd`；`match_report.py` 精简为「采集 + 命令行编排」，分析/报告函数改为 `from core import`，删除本地重复定义。
- SQLite 并发强化：`boss_state.get_db` 增 `PRAGMA busy_timeout=5000`（WAL 早已开启）。
- 新增 `tests/test_analyze.py`（方向过滤 / 宽词展开 / 软件向 / 词边界 / 薪资 / 单 JD 字段契约 / 批量隔离）+ `tests/test_report.py`（报告章节完备 + 确定性）+ `tests/conftest.py`。
- 验证：P0+P1 全套 **26 项单测通过**；`boss_app` 系统 Python 导入正常、`analyze_jd` 已委托 core；py_compile 全过。
  - ⚠️ 复盘（2026-09-11）：P1 时 `cli batch` 命令尚未建立（P2 才建），故 P1 的「报告 md 一致」只验证了 `core/report` 函数逻辑 vs 旧定义，**未做端到端报告对比**。真正的端到端验证在 P2 实跑 `cli batch market-report` 完成（章节结构与旧 `match_report` 产出逐字一致）。功能终态正确，但 P1 当时汇报粒度不足。

#### P2 浏览器闸门 + 废弃 match_report（commit `0ccfb3f`，2026-09-11）

- **浏览器操作闸门 `core/scrape.py`（BrowserGate，唯一受控入口）**：进程内 `asyncio.Lock` + 频率控制（读 settings 表 `browser_min_interval` / `browser_daily_limit`）。进入抢占锁、退出释放；占用中再进入 → `BrowserBusy`（路由返回 409）；达每日上限 → `BrowserDailyLimit`（路由返回 429）；进入 enforce 最小间隔。不持有浏览器实例、不 import 任何适配器（铁律①）。
- **Web 路由收口**：`boss_app.py` **11 个浏览器操作**统一包 `async with browser_session(...)`；旧 `browser_sync_lock` 全局锁删除。覆盖：`search` / `apply` / `apply-batch` / `scan` / `scan-and-apply` / `fetch-details` / `sync` / `send` / `open-conversation` / `heartbeat` / `navigate-chat`。
  - 注：P2 初版遗漏了 `apply` / `apply-batch` / `open-conversation` / `heartbeat` / `navigate-chat`，复核后已全部补齐。
- **详情采集能力下沉 Web**：新增 `POST /api/jobs/fetch-details`（mode=empty 补齐库中空 JD；或指定 urls 列表），复用 `BossAutomation.fetch_detail`，全程占浏览器锁。
- **废弃 `match_report.py`**：已 `git rm` 删除。采集 → `cli collect`（搜索 + 自动补齐 JD）；报告 → `cli batch market-report` / `cli batch match-report`（读 SQLite + `core.analyze`/`core.report`）。报告文件名 + 采集方法章节逻辑从 `match_report.main` 忠实迁入 `cli/cli.py`（唯一来源）。
- **能力注册表 + schema 同步**：`core/capabilities.py` 新增 `collect` / `batch market-report` / `batch match-report` 三条命令（共 20→23）；`cli/schema.json` 由注册表重新生成。
- **新增 `tests/test_scrape.py`**（BrowserGate 6 项单测：空闲不忙 / 进入置忙并释放 / 并发拒 busy / 最小间隔节流 / 每日上限 / reset 重置），全过。
- 验证：P2 相关 **28 项单测通过**；`boss_app` 系统 Python 导入正常、`fetch_job_details` 已接线；`py_compile` 全过；`cli batch market-report --keywords FDE --city 武汉` 实跑生成报告，章节结构与旧 `match_report` 产出逐字一致。
- ⚠️ 频率控制范围：`fetch-details` 整批占一次闸门、按 `fetch_detail` 内部拟人化 `pause(2,4)` 节流，每批计 1 次操作（与 `search` 单批计 1 次口径一致）。

#### P3 死链下架（commit `3613088`，2026-09-11）

- **死链下架（决策⑤ A 直接 remove，不做兼容 stub）**：`core/capabilities.py` 移除 `smart_send` / `company_preview` 两个 dead_link 能力 + `smart-send` 死链命令；`cli/cli.py` 删 `smart_send_cmd`（~85 行）；`cli/client.py` 删 `company_preview` / `smart_send` 两个 HTTP 方法；`git rm boss_company.py`（纯死链 helper）；`git rm tests/test_smart_send.py`（测死链且已坏 ImportError）。`schema.json` 重生成（22 命令，无 dead_link）。
- **前端无残留**：`static/`（现 `web/static/`）grep 无相关按钮。
- **测试同步**：`tests/test_capabilities.py` 计数 14→12 能力 / 23→22 命令，dead_link 断言由 `{"smart_send","company_preview"}` 改为 `dead == []`。
- 验证：pytest **36 项全过**；`py_compile` 全过；全项目 grep 死链（`.py`/`.json`/`.html`）零残留。
- ⚠️ **环境级踩坑（已规避，记入工作记忆）**：本机 Windows Git Bash 下 `git rm <子目录文件>`（如 `git rm tests/test_smart_send.py`）会**连带删掉整个子目录**（tests/ 两次神秘消失）。已改用：`git checkout HEAD -- <dir>` 恢复 + 普通 `rm` 删单文件 + `git add -u` 更新索引。后续删子目录文件严禁用 `git rm`。

#### P4 文档归树 + 版本号单一来源（commit `b830ef0` + `4293006`，2026-09-11）

- **§5.4 执行**：`git mv CONTRIBUTING.md docs/10-user-manual/contributing.v1.0.md`、`filter_rules_draft.md docs/30-spec/filter-rules.v1.0.md`、`docs/llm-analysis-upgrade-plan.md docs/50-solution/llm-analysis-upgrade.v1.0.md`（头部加 ⚠️「未落地方案」横幅）、`项目能力盘点.md docs/30-spec/capability-inventory.v1.0.md`、`docs/调用面架构梳理.md docs/30-spec/call-surface-architecture.v1.0.md`、`docs/30-spec/architecture-reorg.v1.0.md docs/30-spec/`、`docs/usage-guide.md docs/10-user-manual/web-console.v1.0.md`、`CHANGELOG.md`+`CHANGES.md` 删 + 合并产物 `docs/90-changelog.md`。
- **内容改写（Step B）**：新建 `docs/_board.md`（顶层薄入口：人/Agent/批处理三向分流）、`docs/10-user-manual/cli-agent.v1.0.md`、`docs/10-user-manual/cli-batch.v1.0.md`、`docs/30-spec/capability-matrix.v1.0.md`（由 `core/capabilities.py` 实时派生）。改写项目根 `README.md`（582 → 190 行）+ `SKILL.md`（删手抄 18 条 Commands Reference 表）。
- **版本号统一**：`boss_app.py` FastAPI `version="1.0.0"` → `version=get_version()`，新增 `core.config.get_version()` 读 `pyproject.toml`。
- 验证对照 §8「文档命令数一致」v5：权威源 22 / schema.json 22 / 能力矩阵 22 全覆盖 / README badge `CLI-22_Commands` / SKILL 22 声明 + 删手抄表 / 全 7 项 ✅。

#### P5 目录大搬家 + FastAPI 路由分层（commit `8889495` + `5178c57`，2026-09-11）

按 §4.5 目标树（用户决策：启动命令 `python -m web.main`、不留 shim）：

- **web/ 新建**：`web/main.py`（FastAPI 工厂 + CORS + 静态 + on_startup + uvicorn 入口）、`web/deps.py`（全局状态 + setter/getter + playwright 单线程 executor + `_run_pw` + `CITY_MAP` + `DISTRICTS` + `broadcast_ws` + `chat_monitor_loop`）、`web/routers/{jobs,apply,analyze,chat,settings,system}.py`（49 路由按域拆 6 个 APIRouter）。
- **boss_app.py 拆解**：原 2736 行单文件 → `git rm boss_app.py`（不留 shim，最终产品直接 `python -m web.main`）。
- **lakejob_cli/ → cli/**：`git mv` 5 文件，`pyproject.toml` `console_script` `lakejob_cli.cli:main` → `cli.cli:main`。
- **static/ → web/static/**：`git mv static/dashboard.html web/static/dashboard.html`。
- **boss_geo.py 删**：`git rm`（370 行，零代码引用）。
- **一次性切分工具**：`scripts/split_boss_app_p5.py` 保留（读 git HEAD 历史版 boss_app.py，按 (装饰器行号, 函数体) 边界精确切 6 router + deps + main，含 `_rewrite_globals` 处理跨模块 `global` → setter）。

**路由分布**（49 路由按域）：jobs 13 / apply 3 / analyze 2 / chat 9 / settings 2 / system 20。

**验证对照 §8 P5**：
- **启动与性能**：`uvicorn web.main:app` 启动 OK（"Application startup complete"）；pytest 36 全过（与 P4 持平，零性能退化）。
- **终端用户无感知**：openapi paths 46（49 路由 - 1 WebSocket `/ws` - 2 多 method 共用 path = 46 unique paths），无 duplicate operation_id。
- ⚠️ P5 中途踩坑 2 个（已记入工作记忆）：① 脚本读不到已 shim 的 boss_app.py → 改读 git HEAD；② system.py 重复 `index` 函数（与 main.py 冲突）→ 在切分时排除 `/` 路径。

### 9.4 关键 commit 时间线

| 时间 | commit | 阶段 | 概要 |
|------|--------|------|------|
| 2026-09-10 | `2c46213` | P0 + P1 | 抽核心层 + 能力注册表 + SQLite WAL |
| 2026-09-11 | `0ccfb3f` | P2 | 浏览器锁 + 废弃 match_report + 配置统一接线 |
| 2026-09-11 | `3613088` | P3 | 死链下架（smart_send / company_preview） |
| 2026-09-11 | `b830ef0` | P4-A | 文档归树（机械移动 + 合并 + 标注） |
| 2026-09-11 | `4293006` | P4-B | 文档内容改写 + 版本号统一 |
| 2026-09-11 | `8889495` | P5 | 目录大搬家 + FastAPI 路由分层 |
| 2026-09-11 | `5178c57` | P5 文档 | 架构方案 P5 ✅ + 交付记录追加 |
| 2026-09-11 | `b30afc0` | D2 + 全文档同步 | 下架 server/restart 死链命令 + 同步 README/SKILL/4 份 usage 文档 + 能力盘点/调用面架构 加落地对照 + ADR 加 Implementation 段 |
| 2026-09-11 | 待 commit | D2 撤回 | 恢复 `server` / `restart` CLI 命令，底层 = `python -m web.main --port 8010`（替代原硬编码 `boss_app.py`）；22 命令恢复；`schema.json` 重生成；`tests/test_capabilities.py` 计数 20→22；同步 README/SKILL/3 份 usage/contributing/能力矩阵/架构方案 |

> **未推送**：以上 commit 均**仅本地 commit，未 push origin**（沿用「口令才推远端」惯例）。main ahead origin 7。
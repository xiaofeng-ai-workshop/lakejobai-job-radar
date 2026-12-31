---
target_doc: 30-spec/capability-inventory.v1.0.md
category: spec
version: 1.0
status: ✅ 已生效
supersedes:
---

# lakejobai-job-radar · 项目能力盘点与实现情况（**重组后现状**）

> 状态：✅ 已生效
> 创建时间：2026-09-11
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。


> 更新时间：2026-09-15 补充（原 2026-09-11）｜ 口径：以 `core/capabilities.py` 能力注册表（**唯一真相源**）＋ `cli/cli.py` 实测为准。
>
> **原则：文档 = 实现。** 本文所有能力 / 命令 / 参数均从注册表与代码派生，不再手搓；README / SKILL / 能力矩阵 / schema.json 全部由同一注册表对齐到 **16 能力 / 22 命令**。
>
> P0 前的旧盘点已降级为文末「附录 A：P0 前历史快照」，仅作回溯，不反映现状。

---

## 一、一句话结论

架构重组 P0-P5 已全部完成（2026-09-10 ~ 2026-09-11）。变化要点：

- 原 `boss_app.py`（51 路由单文件）拆为 `web/`（main + deps + 6 域 router，49 路由）；
- `match_report.py` / `boss_company.py` / `boss_geo.py` 删除或下移，`lakejob_cli/` → `cli/`；
- 新增 `core/` 核心层与 `core/capabilities.py` **单一真相源**；
- 当前 **16 能力 / 22 命令**（V2 Web 能力补齐新增 4 条：`resume_studio` / `profile_eval` / `apply_gate` / `target_roles`），注册表 / 能力矩阵 / schema.json 三方一致；pytest 全过。

**唯一未落地的规划**：岗位画像聚类 `cluster.py`（🔲，仅 `docs/50-solution/llm-analysis-upgrade.v1.0.md` 方案，零代码）。原 P0 前的 `smart-send` / `company-preview` 死链已于 P3 下架，现状无死链命令。

---

## 二、能力总览（16 能力，按域）

| 域 | 能力 | key | 暴露面 | 需浏览器 |
|---|---|---|---|---|
| 采集 | 采集岗位 | `collect` | web, cli | ✅ |
| 分析 | 单 JD 匹配分析 | `match_analyze` | web, cli | — |
| 分析 | 市场报告(md) | `market_report` | cli | — |
| 分析 | 简历优化建议 | `resume_optimize` | web | — |
| 分析 | 多简历版本与通用/定向优化 | `resume_studio` | web | — |
| 分析 | 岗位画像与周期评估报告 | `profile_eval` | web | — |
| 分析 | 沟通话术建议 | `chat_suggestion` | web | — |
| 行动 | 自动/批量投递 | `auto_apply` | web, cli | ✅ |
| 行动 | 投递闸门(L2门槛/强制留痕) | `apply_gate` | web | — |
| 行动 | AI 自动回复 + 聊天监控 | `chat_auto_reply` | web, cli | ✅ |
| 数据 | 候选池管理 | `shortlist` | web, cli | — |
| 数据 | 公司/已投递查询 | `company_query` | web | — |
| 数据 | 目标岗位与周期采集配置 | `target_roles` | web | ✅ |
| 配置 | 设置(CORS/Key/城市) | `settings` | web | — |
| 系统 | 启停/心跳/重登 | `system` | web, cli | ✅ |
| 独立 | 面试刷题子服务 | `interview` | independent | — |

---

## 三、模块架构（当前）

| 层 | 现状 | 说明 |
|---|---|---|
| `web/` | `main.py`（FastAPI 工厂 + on_startup）+ `deps.py`（全局状态 + Playwright executor + CITY_MAP/DISTRICTS + chat_monitor_loop）+ `routers/{jobs,apply,analyze,chat,settings,system}.py`（**49 路由**按域拆） | 原 `boss_app.py` 拆解产物 |
| `core/` | `{analyze, report, capabilities, config, scrape}.py`（5 模块） | `analyze`=单JD+批量+宽词展开+软件向；`report`=build_report/build_market_report；`capabilities`=注册表；`config`=get_version；`scrape`=BrowserGate 进程内锁（P2） |
| `cli/` | `cli.py`（click 22 命令）+ `client.py`（httpx）+ `output.py`（JSON 信封）+ `schema.json` | 原 `lakejob_cli/` 改名 |
| `boss_state.py` | SQLite（applications / conversations / messages / settings / daily_stats / shortlists / companies） | 不变 |
| `boss_firefox.py` | `BossScraper`（搜索/详情/福利/HR活跃/滚动） | 不变 |
| `boss_automation.py` | 投递 + 聊天监控 + AI 接管 + 交换微信/简历 | 不变 |
| `boss_replier.py` | 招呼语 / 智能招呼语 / AI 回复 | 不变 |
| `interview/` | 独立 FastAPI（出题/批改/embedding/弱项），需 Ollama + DeepSeek Key | 不变 |
| **已删除** | `boss_app.py`、`match_report.py`、`boss_company.py`、`boss_geo.py` | 见 §六 |

---

## 四、CLI 命令清单（22，按能力分组）

| 命令 | 作用 | 端点 / 来源 | 关联能力 |
|---|---|---|---|
| `version` | 查看版本号 | meta | — |
| `schema` | 输出工具描述（供 Agent） | meta | — |
| `search <kw> --city` | 搜索岗位 | `POST /api/jobs/search` | collect |
| `collect <kw> --city --count --no-details` | 采集岗位（不自开浏览器） | `search`+`fetch-details` | collect |
| `batch market-report` | 市场热词报告（读 SQLite） | core.analyze | market_report |
| `batch match-report` | 简历-JD 匹配报告（读 SQLite + LLM） | core.analyze | match_analyze |
| `status` | 浏览器 + 今日统计 | `GET /api/status` | system |
| `stats` | 投递转化漏斗 | `GET /api/stats` | auto_apply |
| `jobs [--status] [--limit]` | 列出本地岗位 | `GET /api/jobs` | collect |
| `apply <url>` | 投递单个岗位 | `POST /api/jobs/apply` | auto_apply |
| `apply-batch` | 批量投递待投递 | `POST /api/jobs/apply-batch` | auto_apply |
| `scan` | 扫描当前搜索结果页 | `POST /api/jobs/scan` | collect |
| `scan-apply` | 扫描 + 一键批量投递 | `POST /api/jobs/scan-and-apply` | auto_apply |
| `conversations` | 列出 HR 会话 | `GET /api/conversations` | chat_auto_reply |
| `chat <conv_id>` | 查看聊天记录 | `GET /api/conversations/{id}/messages` | chat_auto_reply |
| `send <conv_id> --msg` | 向 HR 发消息 | `POST /api/conversations/{id}/send` | chat_auto_reply |
| `doctor` | 环境诊断 | `GET /api/doctor` | system |
| `login` | 重新扫码登录 | `POST /api/system/relogin` | system |
| `analyze <url>` | AI 分析单岗位匹配度 | `POST /api/jobs/analyze` | match_analyze |
| `shortlist <list\|add\|remove>` | 候选池管理 | `GET /api/shortlists` | shortlist |
| `server [--start] [--stop] [--port]` | 管理后台服务（底层 `python -m web.main`） | meta | system |
| `restart [--port]` | 杀旧进程 + 起新服务 | meta | system |

> `server` / `restart` 底层 = `python -m web.main --port 8010`，**非死链**（D2 撤回后实现已改为 web.main）。

---

## 五、关键缺口与风险（当前）

| 级别 | 项 | 说明 |
|---|---|---|
| 🔴 | 岗位画像聚类 `cluster.py` | 仅 `docs/50-solution/llm-analysis-upgrade.v1.0.md` 方案（embedding + LLM 命名），`boss_state.py` 无 `job_embeddings`/`report_clusters` 表，零落地。属规划资产。 |
| ✅ 已闭环 | `smart-send` / `company-preview` 死链 | P3 决策⑤A 下架，注册表 / CLI / schema 均无残留，现状无死链命令。 |
| ℹ️ 待核实 | 简历优化 / 沟通建议前端对接 | 后端 `/api/jobs/optimize-resume`、`/api/jobs/chat-suggestion` 端点齐全（analyze.py / jobs.py），前端 dashboard 实际弹窗对接状态为历史遗留待核实项。 |
| ⚠️ 已知边界 | **Web 控制台无市场热词分析入口** | 热词仅在 CLI `batch market-report` 出（设计如此，非 bug）；Web 想看某方向热词属新增能力。 |
| ⚠️ 不便 | **CLI 无本地简历文件导入命令** | 简历只能 Web 设置页粘贴，或 Python 直写 `settings.resume_summary`；`analyze.py` 报错文案里的 `--resume-file` 是过时提示，别照用。 |
| ⚠️ 疑似回归 | **前端搜索表单默认值未从 settings 回填** | 疑似 P5 重构丢失预填，每次抓岗要手填关键词/城市；DB 层 `search_kw` 未被覆盖（已实测验证），仅 UI 预填丢失，待核实。 |
| ✅ 已修复 | **采集两个 500 bug（2026-09-15）** | ① `area_business` 参数缺失；② `limit` 被吞导致 `_scroll_all` 滚屏抓满 300 条。`boss_firefox.search` 补 `area_business`/`limit`，`jobs.py` 透传 `req.limit`，`collect --count` 默认 60→**20**。commit `f3ab2e2`。 |

---

## 六、重组前后不一致清单（核对任务）

> 基准 = 2026-09-10 P0 前盘点；现状 = 2026-09-11 重组完成后。凡「不一致」均属预期内的架构演进，**非回归 bug**。

### 6.1 能力层（Capability）

| 能力 | 重组前 | 重组后 | 性质 |
|---|---|---|---|
| `smart_send`（智能投递） | ✅ 宣称（CLI + schema 有，后端无路由） | ❌ **下架**（P3） | 删除死链 |
| `company_preview`（公司画像预览） | ✅ 宣称（后端无路由） | ❌ **下架**（P3） | 删除死链 |
| `boss_app.py` Web 后端全部能力 | 单文件 51 路由 | `web/` 分层 49 路由 | 重组保留（拆文件） |
| `lakejob_cli` 命令行能力 | 目录 `lakejob_cli/` | 目录 `cli/`（命令名 `lakejob` 不变） | 改名 |
| 简历-JD 匹配报告能力 | `match_report.py` 承载 | `batch match-report`（core.analyze/report） | 迁移 |
| 市场报告能力 | `match_report.py` 承载 | `batch market-report` | 迁移 |

### 6.2 命令层（Command）

| 命令 | 重组前 | 重组后 | 性质 |
|---|---|---|---|
| `smart-send` | 存在（死链） | ❌ 删除（P3） | 删除死链 |
| `server` / `restart` | 存在，底层 `python boss_app.py` | 存在，底层改 `python -m web.main` | 恢复 + 底层变更（非死链） |
| `collect` | 无（`match_report.py` 不暴露采集命令） | `lakejob collect` | **新增** CLI 采集命令 |
| `batch market-report` | 无（`match_report.py` 子功能） | `lakejob batch market-report` | 迁移进 CLI |
| `batch match-report` | 无（`match_report.py` 子功能） | `lakejob batch match-report` | 迁移进 CLI |
| 命令总数 | 口径漂移：README 18 / SKILL 16 / schema 14 / 实际 20 | **统一 22**（注册表派生） | 漂移已根治 |

### 6.3 参数层（当前 CLI 真实参数，以 `cli/cli.py` 实测为准）

> 不强行映射旧 `match_report.py` 参数到当前命令。旧脚本已删除；当前各命令参数独立定义，以代码实测为准。

| 命令 | 位置参数 | 选项 | 默认值 |
|---|---|---|---|
| `collect` | `keywords` | `--city`, `--count`, `--no-details` | `city=武汉`, `count=20`（keywords 必填无默认） |
| `batch market-report` | — | `--keywords`, `--city`, `--limit`, `--include-non-tech`, `--only-new`, `--new-since-minutes`, `--search-kw`, `--out` | `limit=500`, `new-since-minutes=60` |
| `batch match-report` | — | `--limit`, `--keyword-only`, `--include-non-tech`, `--only-new`, `--new-since-minutes`, `--search-kw`, `--out` | `limit=500`, `new-since-minutes=60` |
| `scan` | — | — | — |
| `scan-apply` | — | — | — |
| `jobs` | — | `--status`, `--limit` | `limit=50` |
| `apply` | `job_url` | — | — |
| `analyze` | `job_url` | `--title`, `--company`, `--desc` | — |
| `shortlist` | `action` | `--job-url`, `--title`, `--company`, `--id` | — |
| `server` | — | `--start`, `--stop`, `--port` | `port=8010` |
| `restart` | — | `--port` | `port=8010` |
| `send` | `conv_id` | `--msg` | — |

**已删除的旧参数（不再存在等价命令）**：
- `match_report.py` 的 `--per-query`、`--max-total`、`--report-only`、`--resume-file` 随脚本删除而删除。
- 文档 `docs/10-user-manual/web-console.v1.0.md` 此前误写的 `--per-query` / `--max-total` / `--report-only` / `--max-pages` 已清理。

### 6.4 已删除 / 已迁移模块

| 模块 | 重组前 | 重组后 |
|---|---|---|
| `boss_app.py` | Web 后端单文件 2736 行 | 删，拆为 `web/` |
| `match_report.py` | 简历-JD 匹配报告脚本 | 删，功能 → `batch match-report` / `batch market-report`；采集能力由新增 `collect` 承担 |
| `boss_company.py` | 公司画像辅助函数（路由未挂载） | 删（P3，死链源头） |
| `boss_geo.py` | 城市/区映射（未被引用） | 删（D2，零引用） |
| `lakejob_cli/` | CLI 目录 | 改名 `cli/` |
| 核心能力模块 | 散在 `boss_*.py` | 收口到 `core/{analyze,report,capabilities,config,scrape}.py` |
| 版本号 | README "v4.1/v4.2" / 后端 "1.0.0" / CLI "0.1.0" 漂移 | `pyproject.toml` = `0.1.0` 唯一来源（`core.config.get_version()`） |
| 浏览器并发锁 | 无统一锁 | `core/scrape.py` BrowserGate（P2，11 路由统一包锁） |

---

## 七、文档资产清单（更新后路径）

| 文件 | 性质 |
|---|---|
| `README.md` | 主文档（架构图指向 `web/main.py` + `core/`，CLI 22 命令） |
| `SKILL.md` | Agent 集成（链向能力矩阵，命令演化日志） |
| `SCRIPT.md` | 口播文案 |
| `docs/_board.md` | 文档树分流入口 |
| `docs/30-spec/architecture-reorg.v1.0.md` | 重组方案 + 决策记录 |
| `docs/30-spec/capability-matrix.v1.0.md` | **由注册表实时派生**的 16 能力 × 22 命令矩阵 |
| `docs/30-spec/call-surface-architecture.v1.0.md` | Web / CLI / 独立脚本 调用面 + P0-P5 落地对照 |
| `docs/30-spec/0001~0003.md` | 浏览器单例 / 单一真相源 / 不设独立脚本适配器 |
| `docs/10-user-manual/web-console.v1.0.md` | 场景一~三 + FAQ（参数已对齐 CLI） |
| `docs/10-user-manual/cli-agent.v1.0.md` / `cli-batch.md` | Agent / 批量集成 |
| `docs/10-user-manual/contributing.v1.0.md` / `changelog.md` | 贡献约定 / 变更日志 |
| `docs/50-solution/llm-analysis-upgrade.v1.0.md` | **规划方案**（🔲 未落地，含 `--per-query` 等旧参数属历史） |
| `reports/*.md` | 4 份 09-10 武汉匹配报告 |
| `scripts/refine_search_kw.py` | 一次性脚本（按标题重写 search_kw） |

---

## 附录 A：P0 前历史快照（2026-09-10，仅回溯）

> 以下为重组前盘点的原文，反映当时事实，**不代表现状**。

### A.1 一句话结论（旧）
以 BOSS 直聘自动化为核心的个人求职工具，主体功能已落地且代码与文档基本一致；但存在三处明确缺口：① 岗位画像聚类(cluster.py) 仅停留方案未写代码；② CLI 的 `smart-send`/`company-preview` 命令与 schema 存在但后端路由从未挂载，是死链；③ v4.1「简历优化/沟通建议前端弹窗未对接」。文档与代码在 CLI 命令数、API 清单、依赖声明上有明显漂移。

### A.2 能力总览表（旧）
| 模块 | 能力 | 状态 |
|---|---|---|
| boss_app.py | Web 后端 / REST+WS / 51 路由 | ✅ |
| boss_state.py | SQLite 数据层 | ✅ |
| boss_firefox.py | BOSS 爬虫 | ✅ |
| boss_automation.py | 自动化投递 + 聊天监控 + AI 接管 + 交换微信/简历 | ✅ |
| boss_replier.py | 招呼语 / 智能招呼语 / AI 回复 | ✅ |
| match_report.py | 简历-JD 匹配报告 | ✅ |
| lakejob_cli | 命令行（Agent 友好 JSON 信封） | ⚠️（当时 20 命令，文档 18/16/14 漂移） |
| interview/ | 面试刷题子服务 | ✅ |
| boss_company.py | 公司画像聚合 | 🔲（路由未挂载） |
| 画像聚类 cluster.py | 岗位画像聚类 | 🔲（仅方案） |

### A.3 关键缺口（旧，均已演进）
- 🔴 `smart-send` / `company-preview` 死链 → **P3 已下架**。
- 🔴 岗位画像聚类 cluster.py 未实现 → **至今仍 🔲 规划**。
- 🟡 简历优化/沟通建议 Web 弹窗未对接 → 后端端点仍在，前端对接待核实。
- 🟡 `boss_geo.py` 冗余 → **D2 已删**。
- 🟡 文档/代码漂移（命令数 / API 清单 / 依赖 / 版本号）→ **已由注册表 + pyproject 唯一来源根治**。

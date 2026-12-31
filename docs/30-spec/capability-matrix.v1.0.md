---
target_doc: 30-spec/capability-matrix.v1.0.md
category: spec
version: 1.0
status: ✅ 已生效
supersedes:
---

# 能力矩阵

> 状态：✅ 已生效
> 创建时间：2026-09-11
> 更新时间：2026-12-31
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。


> **唯一真相源**：[`core/capabilities.py`](../../core/capabilities.py)  
> **生成时间**：2026-12-31 10:20（V2 Web 能力补齐 4 条新增：resume_studio / profile_eval / apply_gate / target_roles）
> **能力数**：16（含 16 active）  
> **命令数**：22 active

---

## 一、能力 × 调用面可用性矩阵

| 域 | 能力 key | 名称 | Web | CLI | 需浏览器 | 状态 |
|---|---|---|:---:|:---:|:---:|---|
| 采集 | `collect` | 采集岗位 | ✅ | ✅ | ✅ | active |
| 分析 | `match_analyze` | 单 JD 匹配分析 | ✅ | ✅ | — | active |
| 分析 | `market_report` | 市场报告(md) | — | ✅ | — | active |
| 分析 | `resume_optimize` | 简历优化建议 | ✅ | — | — | active |
| 分析 | `resume_studio` | 多简历版本与通用/定向优化 | ✅ | — | — | active |
| 分析 | `profile_eval` | 岗位画像与周期评估报告 | ✅ | — | — | active |
| 分析 | `chat_suggestion` | 沟通话术建议 | ✅ | — | — | active |
| 行动 | `auto_apply` | 自动/批量投递 | ✅ | ✅ | ✅ | active |
| 行动 | `apply_gate` | 投递闸门(L2门槛/强制留痕) | ✅ | — | — | active |
| 行动 | `chat_auto_reply` | AI 自动回复+聊天监控 | ✅ | ✅ | ✅ | active |
| 数据 | `shortlist` | 候选池管理 | ✅ | ✅ | — | active |
| 数据 | `company_query` | 公司/已投递查询 | ✅ | — | — | active |
| 数据 | `target_roles` | 目标岗位与周期采集配置 | ✅ | — | ✅ | active |
| 配置 | `settings` | 设置(CORS/Key/城市) | ✅ | — | — | active |
| 系统 | `system` | 启停/心跳/重登 | ✅ | ✅ | ✅ | active |
| 独立 | `interview` | 面试刷题子服务 | — | — | — | active |

## 二、CLI 命令清单（22 条，按能力分组）

### 采集 · 采集岗位（`collect`）

| 命令 | 说明 | 端点 | 关键参数 |
|---|---|---|---|
| `lakejob search <keyword> --city <城市> [--welfare <福利>] [--count <数量>]` | 搜索BOSS直聘岗位。返回岗位列表含薪资/公司/城市/经验要求等。 | `POST /api/jobs/search` | `keyword`, `city`, `welfare`, `count` |
| `lakejob collect <keywords> --city <城市> [--count <数量>] [--no-details]` | 采集岗位（CLI 脚本模式 → Web API，不自开浏览器）：搜索后自动补齐 JD 全文。 | `POST /api/jobs/search + POST /api/jobs/fetch-details` | `keywords`, `city`, `count`, `no_details` |
| `lakejob jobs [--status pending|applied|replied] [--limit 50]` | 列出本地数据库中的岗位。 | `GET /api/jobs` | `status`, `limit` |
| `lakejob scan` | 扫描当前BOSS搜索结果页，提取所有可见岗位保存到数据库。用于手动调筛后捕获过滤结果。 | `POST /api/jobs/scan` | — |

### 分析 · 单 JD 匹配分析（`match_analyze`）

| 命令 | 说明 | 端点 | 关键参数 |
|---|---|---|---|
| `lakejob batch match-report [--limit 500] [--keyword-only] [--include-non-tech] [--search-kw <方向>]` | 生成简历-JD 匹配报告（读 SQLite + 可选 LLM，不操作浏览器）。 | `(读 SQLite via core.analyze/build_report, 无 HTTP)` | `limit`, `keyword_only`, `include_non_tech`, `only_new` 等 6 个 |
| `lakejob analyze <job_url> [--title <名称>] [--company <公司>] [--desc <JD>]` | AI 分析单个岗位与简历的匹配度。 | `POST /api/jobs/analyze` | `job_url`, `title`, `company`, `desc` |

### 分析 · 市场报告(md)（`market_report`）

| 命令 | 说明 | 端点 | 关键参数 |
|---|---|---|---|
| `lakejob batch market-report [--keywords <方向>] [--city <城市>] [--include-non-tech] [--only-new]` | 生成市场热词报告（读 SQLite，不操作浏览器）。 | `(读 SQLite via core.analyze/build_market_report, 无 HTTP)` | `keywords`, `city`, `limit`, `include_non_tech` 等 7 个 |

### 行动 · 自动/批量投递（`auto_apply`）

| 命令 | 说明 | 端点 | 关键参数 |
|---|---|---|---|
| `lakejob stats` | 投递转化漏斗统计：搜索→待投递→已投递→HR回复→面试。 | `GET /api/stats` | — |
| `lakejob apply <job_url>` | 投递单个岗位。 | `POST /api/jobs/apply` | `job_url` |
| `lakejob apply-batch [--status pending]` | 批量投递待投递岗位。 | `POST /api/jobs/apply-batch` | — |
| `lakejob scan-apply` | 扫描当前页面全部岗位 → 一键批量投递。相当于 scan + apply-batch 合一步完成。 | `POST /api/jobs/scan-and-apply` | — |

### 行动 · AI 自动回复+聊天监控（`chat_auto_reply`）

| 命令 | 说明 | 端点 | 关键参数 |
|---|---|---|---|
| `lakejob conversations` | 列出所有HR会话。 | `GET /api/conversations` | — |
| `lakejob chat <conv_id>` | 查看与某HR的聊天记录。 | `GET /api/conversations/{conv_id}/messages` | `conv_id` |
| `lakejob send <conv_id> --msg <消息内容>` | 向HR手动发送消息。 | `POST /api/conversations/{conv_id}/send` | `conv_id`, `msg` |

### 数据 · 候选池管理（`shortlist`）

| 命令 | 说明 | 端点 | 关键参数 |
|---|---|---|---|
| `lakejob shortlist <list|add|remove> [--job-url <URL>] [--title <名称>] [--company <公司>] [--id <ID>]` | 候选池管理：list / add / remove。 | `GET /api/shortlists` | `action`, `job_url`, `title`, `company` 等 5 个 |

### 系统 · 启停/心跳/重登（`system`）

| 命令 | 说明 | 端点 | 关键参数 |
|---|---|---|---|
| `lakejob status` | 查看浏览器状态和今日统计。 | `GET /api/status` | — |
| `lakejob doctor` | 诊断环境：Python版本、浏览器状态、登录态、AI配置等。 | `GET /api/doctor` | — |
| `lakejob login` | 重新扫码登录BOSS直聘。 | `POST /api/system/relogin` | — |
| `lakejob server [--start] [--stop] [--port 8010]` | 管理后台服务：--start 启动 / --stop 停止（精确杀 web.main 进程）；无参数 = 状态检查。 | `—` | `start`, `stop`, `port` |
| `lakejob restart [--port 8010]` | 杀旧进程 + 起新服务。 | `—` | `port` |

### 杂项

| 命令 | 说明 | 端点 |
|---|---|---|
| `lakejob version` | 查看版本号。 | `—` |
| `lakejob schema` | 输出工具描述（供 AI Agent 调用）。 | `—` |

## 三、已下架能力（dead_link）

✅ 当前无 dead_link 能力（P3 已下架 smart_send / company_preview；D2 server/restart 已撤回未下架）。

## 四、治理说明（§5.3 单一真相源）

- **命令清单**由  实时生成，本文件是其快照
- **Agent 运行时**：调  获取最新（不要硬编码）
- **CLI / Web 漂移修复**：本文件与  同源，命令数 / 名称 / 参数完全一致
- **新增能力**流程：在  加  + ，重跑生成脚本
- **下架能力**流程：保留  至少 1 个版本，再彻底删除

> 2026-09-11 重生成：恢复 server / restart 命令（22 命令），详见 commit 历史。

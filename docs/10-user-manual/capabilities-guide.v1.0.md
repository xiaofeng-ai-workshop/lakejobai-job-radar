---
target_doc: 10-user-manual/capabilities-guide.v1.0.md
category: guide
version: 1.0
status: ✅ 已生效
supersedes:
---

# 系统能力清单与使用方法

> 状态：✅ 已生效
> 创建时间：2026-12-30
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。


> 目标：一眼看清 lakejob 当前**到底能干嘛、怎么干**（CLI 命令 / Web 入口），以及哪些还**不完善 / 是已知边界**。
> 权威源：[`core/capabilities.py`](../../core/capabilities.py)（16 能力 / 22 命令注册表）。命令细节见 [能力矩阵](../30-spec/capability-matrix.v1.0.md)；架构见 [调用面架构](../30-spec/call-surface-architecture.v1.0.md)。
>
> **完善度图例**：✅ 完整可用 ｜ ⚠️ 部分可用（有前置条件或前端未完全对接）｜ 🔲 仅规划、零代码

---

## 一、能力总览（16 能力）

| 域 | 能力 | 完善度 | Web | CLI | 需浏览器 |
|---|---|---|:---:|:---:|:---:|
| 采集 | 采集岗位 `collect` | ✅ | ✅ | ✅ | ✅ |
| 分析 | 单 JD 匹配分析 `match_analyze` | ⚠️ / ✅ | ✅(按钮) | ✅ | — |
| 分析 | 市场热词报告 `market_report` | ✅(CLI) / ⚠️(Web 无入口) | — | ✅ | — |
| 分析 | 简历-岗位画像匹配 `profile_match` | 🔲 规划(选项A) | — | 🔲(规划) | — |
| 分析 | 简历优化建议 `resume_optimize` | ⚠️ | ✅(按钮) | — | — |
| 分析 | 多简历版本与通用/定向优化 `resume_studio` | ✅ | ✅(简历管理) | — | — |
| 分析 | 岗位画像与周期评估报告 `profile_eval` | ✅ | ✅(岗位画像/周期报告) | — | — |
| 分析 | 沟通话术建议 `chat_suggestion` | ⚠️ | ✅(按钮) | — | — |
| 行动 | 自动/批量投递 `auto_apply` | ✅ | ✅ | ✅ | ✅ |
| 行动 | 投递闸门(L2门槛/强制留痕) `apply_gate` | ✅ | ✅(服务端拦截+弹窗) | — | — |
| 行动 | AI 自动回复+聊天监控 `chat_auto_reply` | ✅ | ✅ | ✅ | ✅ |
| 数据 | 候选池管理 `shortlist` | ✅ | ✅ | ✅ | — |
| 数据 | 公司/已投递查询 `company_query` | ✅ | ✅ | — | — |
| 数据 | 目标岗位与周期采集配置 `target_roles` | ✅ | ✅(目标岗位页) | — | ✅ |
| 配置 | 设置 `settings` | ✅ | ✅ | — | — |
| 系统 | 启停/心跳/重登 `system` | ✅ | ✅ | ✅ | — |
| 独立 | 面试刷题子服务 `interview` | ⚠️ | — | — | — |

---

## 二、逐能力使用指南

### 采集 `collect`（✅ 完整）

把 BOSS 搜索结果入库 SQLite。已存在岗位覆盖更新；被过滤岗自动恢复 `pending`。**前置：Web 控制台浏览器已启动并登录**。

| 方式 | 命令 / 操作 | 说明 |
|---|---|---|
| CLI 搜索（仅卡片） | `lakejob search <关键词> --city <城市> [--welfare 双休,五险一金] [--count 60]` | 入库卡片，不抓 JD 全文 |
| **CLI 采集（推荐）** | `lakejob collect <关键词> --city <城市> [--count 20] [--no-details]` | 搜索 **+ 自动补齐 JD 全文**，一次性采完 |
| CLI 扫描当前页 | `lakejob scan` | 扫描 BOSS 网页当前已打开的搜索结果（手动调筛后用） |
| CLI 看库 | `lakejob jobs [--status pending\|applied\|replied] [--limit 50]` | 列出已入库岗位 |
| Web | 设置页启动浏览器 → 搜索页填关键词/城市/筛选 → 搜索 / 扫描 | 自动入库 |

> 默认值：`collect` 的 `keywords` **必填无默认**，`--city` 默认 `武汉`，`--count` 默认 **20**（每「城市×关键词」组合各采这么多）；`search` 的 `--count` 默认 **60**。
> ⚠️ Web 控制台与 CLI 采集**共用同一 Firefox profile，不能同时开浏览器**。

### 分析 · 单 JD 匹配分析 `match_analyze`

**① 批量简历-JD 匹配报告（✅ 完整，推荐）**

```bash
lakejob batch match-report [--search-kw <方向>] [--keyword-only] [--only-new] [--new-since-minutes 60]
```
- 读 SQLite + 可选 LLM，**不操作浏览器**。
- 统计部分**不需要 AI Key**；逐岗智能打分需要 Key，没配自动降级为「关键词覆盖率打分」（报告结构不变，分数粗一些）。
- `--keyword-only`：零成本纯关键词分析，不调 LLM。
- `--search-kw`：按 `search_kw` 隔离某方向（如 `AI项目经理`）；`none` = 分析全库。
- 报告落 `reports/简历-JD匹配报告·<方向>（<城市>）.md`。

**② 单岗位 AI 分析（⚠️ 需 AI Key）**

```bash
lakejob analyze <job_url> [--title <名称>] [--company <公司>] [--desc <JD>]
# Web：「AI 分析岗位」按钮（同样需配 AI Key，否则报错）
```
> 简历来源：DB `settings.resume_summary`（见下方「简历怎么灌」）。

### 分析 · 市场热词报告 `market_report`（✅ CLI / ⚠️ Web 无入口）

```bash
lakejob batch market-report [--keywords <方向>] [--city <城市>] [--include-non-tech] [--only-new] [--search-kw <方向>]
```
- 纯本地 JD 词频统计，**不需 AI Key、不操作浏览器**。
- 按 `search_kw` 隔离方向；宽词自动展开纳入窄词（`项目经理` ⊃ `AI项目经理`）。
- 报告落 `reports/市场热词报告·<方向>（<城市>）.md`。
- ⚠️ **Web 控制台无此入口**（设计如此，热词只在 CLI 出）。想在 Web 看某方向热词属新增能力，非 bug。

### 分析 · 简历优化 / 沟通建议 `resume_optimize` `chat_suggestion`（⚠️ 部分）

- Web：「设置」配好 AI Key 后，「AI 简历优化」「AI 沟通建议」按钮可用（JD 核心要求 + 差距 + 改写示例 / 冰破话题 + 避雷 + 跟进）。
- ⚠️ 后端端点齐全，但前端弹窗对接状态为历史遗留待核实项；无 CLI 命令。

**简历怎么灌进系统**（两能力的前置）：
```bash
# 方式 A（推荐）：Web 设置页「简历摘要」输入框粘贴保存
# 方式 B：Python 一行写库（无 CLI 导入命令）
cd D:/ai-workspace/lakejobai-job-radar
C:/Users/xiecf/AppData/Local/Programs/Python/Python312/python.exe -c "from boss_state import set_setting; set_setting('resume_summary', open(r'简历.txt', encoding='utf-8').read()); print('OK')"
```
> ⚠️ `core/analyze.py` 报错文案提到的 `--resume-file` 是**过时提示**，当前 CLI 没有该选项，别照着用。

### 行动 · 自动/批量投递 `auto_apply`（✅ 完整）

| 命令 | 说明 |
|---|---|
| `lakejob stats` | 投递漏斗：搜索→待投递→已投递→HR回复→面试 |
| `lakejob apply <job_url>` | 投递单个岗位 |
| `lakejob apply-batch [--status pending]` | 批量投递待投递岗 |
| `lakejob scan-apply` | 扫描当前页 + 一键批量投递 |
| Web | 搜索页一键投递 / 批量投递（每日上限默认 15，设置页可调） |

> 风控：内置随机延迟 + 每日上限，不要用 `while true` 循环投递。

### 行动 · AI 自动回复+聊天监控 `chat_auto_reply`（✅ 完整）

| 命令 | 说明 |
|---|---|
| `lakejob conversations` | 列出所有 HR 会话 |
| `lakejob chat <conv_id>` | 查看某会话聊天记录 |
| `lakejob send <conv_id> --msg <内容>` | 向 HR 手动发消息 |
| Web | 聊天回复页（可开 AI 自动回复，需 AI Key） |

### 数据 · 候选池 `shortlist`（✅ 完整）

```bash
lakejob shortlist list                         # 看候选池
lakejob shortlist add --job-url <url> --title <名称> --company <公司>
lakejob shortlist remove --id <ID>
```
Web：岗位列表页可收藏。

### 数据 · 公司/已投递查询 `company_query`（✅ Web）

Web 岗位列表页提供公司信息、已投递记录查询。**无 CLI 命令**（CLI 用 `jobs` / `stats` 覆盖同类需求）。

### 配置 · 设置 `settings`（✅ 完整）

Web 设置页：浏览器启停、AI 模型配置（DeepSeek/OpenRouter/MiMo/自定义）、每日投递上限、简历摘要、搜索关键词/默认城市、过滤词等。无 CLI 命令（但 `lakejob login` 等同重登）。

### 系统 · 启停/心跳/重登 `system`（✅ 完整）

| 命令 | 说明 |
|---|---|
| `lakejob status` | 浏览器状态 + 今日统计 |
| `lakejob doctor` | 环境诊断（Python/浏览器/登录态/AI 配置） |
| `lakejob login` | 重新扫码登录 |
| `lakejob server [--start]\|\|--stop] [--port 8010]` | 管理后台服务 |
| `lakejob restart [--port 8010]` | 杀旧进程 + 起新服务 |

### 独立 · 面试刷题 `interview`（⚠️ 子模块）

独立 FastAPI 子服务（`interview/`）：出题 / 批改 / embedding / 弱项分析。
- 出题需本地 **Ollama**（不是 API Key）；批改需 **DeepSeek Key**。
- 与主项目共享 `llm_client.py`（经 `sys.path.insert` 引入）。
- 成熟度和主链路解耦，属「锦上添花」能力。

---

## 三、已知边界与不完善项（坦诚列出）

| 级别 | 项 | 现状 / 影响 | 备注 |
|---|---|---|---|
| ⚠️ 设计边界 | **Web 控制台无市场热词分析** | 热词只在 CLI `batch market-report` 出；Web 想看需新增端点 | 文档 `web-console.md` 已确认设计如此 |
| ⚠️ 不便 | **CLI 无本地简历文件导入命令** | 简历只能 Web 设置页粘贴，或 Python 直写 `settings.resume_summary` | `analyze.py` 报错里的 `--resume-file` 是过时文案 |
| ⚠️ 疑似回归 | **前端搜索表单默认值未从 settings 回填** | 每次抓岗要手填关键词/城市，疑似 P5 重构丢失预填 | 待核实（数据层 `search_kw` 未被覆盖，仅 UI 预填丢失） |
| ⚠️ 待核实 | **简历优化 / 沟通建议前端弹窗对接** | 后端端点齐全，前端实际弹窗对接状态历史遗留待核实 | 不影响其他功能 |
| 🔲 规划 | **岗位画像聚类 `cluster.py`** | 仅 `docs/50-solution/llm-analysis-upgrade.v1.0.md` 方案，零代码 | 属规划资产 |
| 🔲 规划 | **简历-岗位画像匹配 `profile_match`** | 选项 A：简历↔单方向聚合画像角色契合（1 次 LLM，非逐 JD） | PRD+TRD 已出：`docs/40-requirement/resume-profile-match-prd.v1.0.md` · `TRD-简历岗位画像匹配.md` |
| ✅ 已修复 | **采集两个 500 bug（2026-09-15）** | `area_business` 参数缺失 + `limit` 被吞导致滚屏抓满 300 条；已修复，`collect` 默认改 20 | commit `f3ab2e2` |

---

## 四、能力 ↔ 命令快速索引

```
采集      : search · collect · scan · jobs
匹配分析  : analyze(单岗) · batch match-report(批量)
市场热词  : batch market-report
投递      : apply · apply-batch · scan-apply · stats
聊天      : conversations · chat · send
候选池    : shortlist
系统      : status · doctor · login · server · restart
元命令    : version · schema
```

完整 22 命令参数见 [能力矩阵](../30-spec/capability-matrix.v1.0.md)；Agent 调用约定见 [SKILL.md](../../SKILL.md) 与 [cli-agent.md](cli-agent.v1.0.md)。

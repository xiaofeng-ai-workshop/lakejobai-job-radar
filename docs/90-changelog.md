---
target_doc: 90-changelog.md
category: meta
version: 1.0
status: ✅ 已生效
supersedes:
---

# 更新日志

> 状态：✅ 已生效
> 创建时间：2026-09-11
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。


> 合并来源：`CHANGELOG.md`（版本发布日志 v4.0–v4.2）
> 　　　+ `CHANGES.md`（fork 优化变更 7 节：去重/翻页/公司信息/HR活跃/UI/CLI/DB）
> §5.4 文档归树合并（2026-09-11）

---

## 2026-12-30 — 启动脚本优先 venv 与诊断补齐浏览器二进制及登录态真校验

### 改动

- `start.bat`：优先使用项目 `.venv\Scripts\python.exe`（存在即用），统一通过所选解释器执行依赖检查、安装与服务启动；新增 Playwright Firefox 二进制检测，缺失时给出 `python -m playwright install firefox` 提示并退出，不自动下载
- 新增 `core/browser_check.py`：由当前解释器所装 Playwright 的 `browsers.json` 派生期望 Firefox revision 并检查本地二进制，供 `start.bat` 与 `/api/doctor` 共用，避免解释器版本分裂误判
- `/api/doctor`：改异步端点，新增 `browser_binary`（期望 revision 与安装提示）、`profile`（`.boss_profile/firefox_user_data` 存在性）、`python` 解释器来源（venv / 系统解释器）；`boss_login` 改为在 Playwright 专属线程调用 `check_logged_in()` 真校验（只读当前页，不导航、不采集），未启动浏览器时明确报「无法校验登录态」而非「未登录」

### 验证

- `pytest -q`：42 passed, 6 skipped；`LAKEJOB_WEB_TESTS=1 pytest -s tests/test_web_api.py`：6 passed
- `ruff check web core/browser_check.py tests/test_browser_check.py tests/test_web_api.py`：All checks passed!
- `/api/doctor` 实测返回 `browser_binary.ok=true (firefox-1589)`、`python.detail=3.14.10 (venv: python.exe)`、`boss_login.detail=浏览器未启动，无法校验登录态`
- `start.bat` 保持 UTF-8 无 BOM + CRLF；浏览器检测命令在 `.venv` 下退出码 0

---

## 2026-12-30 — 修复浏览器二次启动报 Playwright Sync API inside asyncio loop

### 根因

Playwright 同步 API 通过 greenlet 在专属线程里执行 `run_until_complete`，启动失败或实例未关闭时会在该线程残留 `_running_loop`；原 `web/deps.py:_run_pw` 只调用 `asyncio.set_event_loop(None)`（仅清 `_local._loop`），复用被污染的线程再次 `sync_playwright().start()` 即报错。该问题自历史基线继承，非本轮重构引入。

### 修复

- `web/deps.py`：新增 `reset_pw_executor()`，新建浏览器前淘汰旧单线程池并换新线程；不强清 `_running_loop`（会破坏旧实例的 `stop()`），同代浏览器所有操作仍在同一线程
- `web/routers/system.py`：`/api/system/start` 与 `/api/system/relogin` 在新建前先关闭旧实例并调用 `reset_pw_executor()`；`web/main.py` 的 `--auto-start` 统一改走 `_run_pw`
- `tests/test_web_api.py`：补回归测试，验证残留 running loop 的线程被重置后 `_run_pw` 恢复到干净线程

### 验证

- `LAKEJOB_WEB_TESTS=1 .venv/Scripts/python.exe -m pytest -s tests/test_web_api.py` 全通过；全量 pytest 41 passed / 5 skipped；`ruff check web tests/test_web_api.py` 零告警
- 隔离端到端冒烟：模拟线程污染 → `reset_pw_executor()` → 真实 Playwright driver `start/stop` → 同线程二次 `start/stop` 全部成功（未打开 Firefox、未触发采集）

## 2026-12-30 — 终端能力对比页面（T0–T4）

### 新增能力

- `core/capabilities.py` 增 `TERMINALS`、`CAVEATS` 与 `generate_capability_contract()`，能力矩阵、命令集、终端元信息与「声明 ≠ 实现」落差全部由注册表派生
- 新增只读端点 `GET /api/capabilities`（`web/routers/capabilities.py`），不申请浏览器、不写 SQLite；Agent 列由 CLI 派生并附专属契约说明
- Web 控制台侧边栏新增第 6 个标签「能力对比」：终端卡片、按域分组矩阵、「仅看终端差异 / 仅看需浏览器」筛选、点击展开命令与端点、落差清单
- 测试补齐：`tests/test_capabilities.py` 契约断言；`tests/test_web_api.py` 开放接口清单与只读端点冒烟护栏

### 文档同步

- 方案与配对任务清单：`docs/50-solution/terminal-capability-matrix-page.v1.0.md`、`docs/60-task/terminal-capability-matrix-page-tasks.v1.0.md`
- `docs/10-user-manual/capabilities.v1.0.md` 增页面与端点入口；`docs/_board.md` 刷新

### 依赖清单与静态检查口径

- `requirements.txt` 补齐代码直接引用的运行时依赖 `httpx>=0.24`、`numpy>=1.24`（此前只在 `pyproject.toml` 声明 `httpx`，`numpy` 两处均缺）
- 静态检查护栏统一为项目 `pyproject.toml` 已声明的 `ruff`；`pytest` 沿用 `[dev]` 声明
- 清理 `web/` 下 106 条既有告警：未用导入（含 P5 拆分残留的共享状态快照式导入）、导入排序与文件末尾换行；`web/deps.py` 的 `CITY_MAP` 删除 3 个取值完全一致的重复键，字典求值结果不变。现 `ruff check web/` 全量零告警

### 边界

- 本批不修复落差清单中已核实的 3 项缺陷（简历优化与沟通话术建议前端未接、CLI `search` 福利参数未透传），属后续独立批次
- `ruff check web/` 全量模式仍有既有未用导入告警，按「旧问题只提不删」未清理

## 2026-12-30 — 文档治理模式 B 全量整改

### 规范落地

- 新增根 `DOC-GOVERNANCE.md` 指针、`docs/30-spec/doc-governance.v1.0.md` 项目适配层、`docs/glossary.md`、`docs/90-changelog.md`（由 `dev/changelog.md` 迁移）
- 补齐 `30-spec/`、`40-requirement/` 的 `_template.md`；`docs/_board.md` 由脚本生成，旧 `docs/README.md` 删除，索引收敛为唯一看板
- 回写 `scripts/check-docs.py`、`scripts/archive-docs.py`、`scripts/spec-only-markers.txt` 与 `scripts/docgovernance/`，门禁 FAIL 清零

### 目录归位与命名

- 17 篇既有文档补五字段 front-matter、四态标签与创建/更新时间，文件名统一 ASCII kebab-case + 两段式版本号
- 旧 `architecture/` → `30-spec/`、`dev/` → `10-user-manual/`、`plans/` → `40-requirement/` 与 `50-solution/`、`usage/` → `10-user-manual/`；`dev/changelog.md` → 根 `90-changelog.md`
- 同步改写根 `README.md` / `SKILL.md` / `core/capabilities.py` / `core/config.py` / `tests/test_capabilities.py` 及全部文档互链，修复 4 处历史失效相对链接

### 四态裁定

- 3 篇未落地规划（简历岗位画像匹配 PRD/TRD、LLM 分析升级方案）标 `⏳ 待拍板`，保留在 `_board.md` 可见
- 3 篇架构决策记录、架构重组基线、能力盘点/矩阵、调用面架构、过滤规则及全部用户手册标 `✅ 已生效`；本批无归档动作

## 2026-09-15 — 采集链路修复 + 文档对齐（未发布）

### 🐛 修复（采集）

- `boss_firefox.search` 补 `area_business` 参数并映射 BOSS `areaBusiness`（区县筛选），修复所有搜索/采集请求 500（`jobs.py` 无条件透传了该参数，底层原无）
- `limit` 全链路打通：`web/routers/jobs.py` 透传 `req.limit` → 底层 `_scroll_all` 达到上限即停滚动，修复采集滚屏把 BOSS 结果**抓满 300 条**的异常（实测易触发风控）
- `cli/cli.py` `collect --count` 默认 **60 → 20**（对齐旧默认，降低单次采集量）

### 📝 文档

- 新增 `docs/10-user-manual/capabilities-guide.v1.0.md`：12 能力 + 22 命令的**使用方法 + 完善度标注 + 已知边界**（含 Web 无热词入口、CLI 无简历文件导入等不完善项）
- 修正 `web-console.md` / `cli-batch.md` / `能力盘点.md` 中 `collect --count` 默认 60 的文档漂移（对齐代码真实值 20）
- `能力盘点.md` §五 缺口补：Web 无市场热词入口、CLI 无简历文件导入、前端表单默认值回填疑似回归、两处采集 500 bug 已修

> 对应提交：`f3ab2e2`

---

## v4.2 — 安全加固 + 简历-JD 匹配报告 (2026-09-08)

### 🔒 安全加固（boss_app.py）

- CORS：`allow_origins=["*"]` 收紧为仅允许 `127.0.0.1` / `localhost`（任意端口）本机来源，防止浏览器中打开的任意网页跨域读取本地控制台（含设置数据、触发投递）
- `GET /api/settings` 不再回显明文 `ai_api_key`（置空返回，前端仅依赖 `ai_key_configured` 标志，保存逻辑不受影响）

### ✨ 新增 match_report.py — 简历-JD 匹配报告

独立 CLI 脚本：批量采集目标岗位 JD 全文入库 → 与 `resume_summary` 逐岗比对 → 匹配度排序 + 关键词缺口报告，输出 `~/AI/岗位日报/匹配报告_日期.md`。

- 复用 `BossScraper` 的搜索 + `fetch_detail` 详情采集（Web 控制台扫描仅存岗位卡片不含 JD 全文，此脚本补齐该环节）
- LLM 逐岗打分，结果缓存于 `.boss_profile/match_cache.json`，简历变更后缓存自动失效；未配置 AI Key 时自动降级为关键词覆盖率分析（`--keyword-only` 可强制零成本模式）
- 城市解析走 `boss_geo.resolve_city_code`（修复内置 `CITIES` 表仅覆盖山东城市的问题）
- 支持 `--resume-file` 从文本文件导入简历（截取前 3000 字存入 `resume_summary`）
- 报告含三部分：匹配度排名表 / 每岗位详情（技能、差距、建议、链接）/ 关键词缺口分析（JD 高频但简历未提及的技能按频次排序）

用法详见 README「📊 简历-JD 匹配报告」一节。

---

## v4.1 — 合并 PR #3 + AI 智能体后端补完 (2026-06-22)

合并上游 PR #3 (v4.0 from xun-x33) 后，补回 main 端历史 commit 527a6bc 引入的 3 个 AI 端点。

### ✨ 新增端点

- `POST /api/jobs/optimize-resume` — AI 简历优化（24h DB 缓存，支持 `force_refresh` 强制重新生成）
- `POST /api/jobs/chat-suggestion` — AI 沟通建议（24h DB 缓存，根据 HR 姓名/头衔/法人状态生成话术）
- `POST /api/jobs/analyze` — 输出补 `decision` / `reasons` / `risks` / `suggested_questions` 4 个字段

### 🗄️ 数据库迁移

`applications` 表新增 4 列（启动时自动 ALTER）：
- `optimize_result TEXT` / `optimize_at TIMESTAMP`
- `chat_suggestion_result TEXT` / `chat_suggestion_at TIMESTAMP`

### 📁 保留的 main 端独有文件

- `boss_company.py` — 公司画像聚合（被 `tests/test_smart_send.py` 引用）
- `boss_geo.py` — BOSS 城市/区/规模映射（待前端接入）
- `interview/config.py` — interview 子模块配置
- `start.bat` — Windows 一键启动

### ⚠ 已知未补回（PR 端用新方式实现或丢失）

- 简历优化 + 沟通建议的**前端弹窗 UI**：dashboard.html 被 PR 端整体重写，旧 UI 入口需重做
- HR 真实姓名/法人识别/法人直聘 tag：PR 端搜索流程已实现部分能力（前端字段名不同，未对齐）
- `send_resume` 按钮 `innerText` 兜底：PR 端使用不同的 selector 策略
- CLI 端的 `analyze` / 候选池增强：未对齐到 lakejob CLI

---

## v4.0 — 聊天页深度优化 + 搜索体验升级 (2026-06-16)

**128 commits · 2026-05-15 ~ 2026-06-16**

从首次 fork 至今，项目经历了从基础岗位采集工具到全功能 Web 控制台的全面进化。以下是按功能模块整理的完整更新记录。

---

### 🏗️ 架构 & 后端

- **Playwright 替代 Firefox 方案**：从 Selenium/Firefox 切换到 Playwright，反爬稳定性大幅提升
- **FastAPI Web 控制台**：REST API + WebSocket 实时推送，支持远程管理
- **SQLite WAL 模式**：会话/消息/岗位/设置全量持久化，支持并发读写
- **一键启动脚本** `start.bat`：检查依赖 → 启动浏览器 → 打开控制台，零配置
- **全局 print 时间戳**：monkey-patch `builtins.print`，所有日志自动加 `[HH:MM:SS]`
- **CLI 12 条命令**：search / apply / scan / stats / shortlist 等，支持 Agent 集成

### 💬 聊天页 (Chat)

- **聊天框同步遮罩**：点击会话时显示「正在对齐颗粒度...📡」模糊遮罩，等 sync 返回最新数据后才渲染，避免误看旧缓存
- **岗位信息精确提取**：从 BOSS DOM 的 `.position-name` / `.salary` / `.city` 精确提取岗位名、薪资、城市，替换之前猜测 class 名的方案
- **会话列表红点修复**：修复 `unread_delta` 硬编码为 0 导致红点不显示的问题
- **会话列表岗位名显示**：HR 名字右边显示 `岗位名 · 薪资 · 城市`
- **聊天头部去重**：移除重复人名和「更多」噪音，只显示岗位名+薪资+城市
- **在线状态实时更新**：对方离线后及时清空 `online_status`，不再永远显示「在线」
- **sync 接口 key 修复**：`boss_app.py` 的 sync 端点从旧的 `company/title` key 更新为 `jobTitle/salary/city`
- **清空聊天数据**：一键清空所有会话和消息记录

### 🔍 岗位搜索 (Search)

- **搜索筛选常驻显示**：薪资/学历/经验/规模/类型/区域全部可见，无需展开
- **区域筛选优化**：选中 >2 个区域时只显示前 2 个 + 省略号（如 `天河+白云... (5)`），容器随页面缩放自适应
- **搜索行自动换行**：`flex-wrap:wrap`，缩放时筛选框自动跳行不溢出
- **岗位名称黑名单过滤**：用户自定义过滤关键词，命中的岗位入库为 `filtered` 状态
- **搜索过滤统计**：搜索完成后分类展示过滤原因（薪资/学历/经验/规模/类型/福利/公司去重/HR不活跃）
- **福利标签筛选**：支持按福利关键词（如五险一金、双休）过滤
- **智能等待**：搜索从固定 `pause(3,5)` 改为智能等待，省时 10-30s
- **持续滚动**：`_scroll_all` 持续滚动直到无新内容加载，修复搜索只返回部分结果
- **搜索词/城市记忆**：localStorage 记住上次输入，刷新后自动恢复
- **岗位列表上限 1000 条**：超出自动淘汰最旧的 pending 记录

### 📊 投递记录 (Applications)

- **投递漏斗统计**：搜索页 funnel 卡片 + 投递记录页 stat 卡片，数据同源
- **HR回复/面试统计**：从投递记录页移到聊天页，统计逻辑统一为 24h
- **分页支持**：投递记录页分页，每页显示数量可调
- **本地候选池**：shortlists 表 + API + 前端收藏按钮 + CLI shortlist 命令

### 🤖 AI & 自动回复

- **智能招呼语**：真正调用 LLM 生成个性化招呼语（之前是空壳），失败自动回退到用户自定义模板
- **AI JD 分析**：POST /api/jobs/analyze + 前端弹窗，无简历时自动切换为 JD 分析模式
- **批量投递优化**：只调一次 LLM（之前每条都等），性能提升显著
- **deepseek-v4-pro 支持**：AI 配置新增模型选项

### 🎨 UI/UX

- **深色科技风 → Apple 极简风 → Linear 风格**：经历 4 次 UI 重设计，最终定稿为深色科技风 + 左侧边栏布局
- **统计卡片自适应**：5 个卡片同排，自动适配不同宽度
- **保存设置即时反馈**：按钮变 ✓ 已保存 (1.5s) / ✗ 保存失败
- **设置页重组**：HR不活跃/公司去重移到搜索页统一管理

### 🔒 安全 & 清理

- **移除硬编码密码**：interview/ 数据库配置改读环境变量
- **清理历史遗留**：删除 scraper.py、config.yaml、旧 CSS 残留
- **no-cache 头**：dashboard.html 响应加 `no-cache`，防止浏览器缓存旧版
- **.gitignore 完善**：排除 reports/.claude 等追踪文件

### 🐛 关键 Bug 修复

- 修复岗位类型 code 错误（1901/1903 而非 1/2）导致筛选不生效
- 修复搜索乱码 + 筛选条件全不生效
- 修复兼职/乱码岗位入库（title 黑名单 + 乱码兜底）
- 修复 `_run_pw` 不支持 kwargs 导致 search 7 个新字段被丢弃
- 修复「收到回复」计数虚增的两个根因
- 修复 BOSS 中央弹窗聊天框 selector 兜底
- 修复 send_resume 适配 BOSS 新弹窗

---

> 📝 完整 commit 历史：128 commits · `e5eff28` ~ `caf4b14`


---

## Fork 优化变更说明（CHANGES.md 历史内容，已并入 changelog）

> 优化基于 `lakejobai-job-radar` 原项目（https://github.com/lake121380-source/lakejobai-job-radar）

## 修改的核心问题

| # | 原问题 | 优化方案 |
|---|--------|----------|
| 1 | 已发过的公司信息会重复发送 | 按公司名去重（支持中缀/后缀变体），自动跳过 |
| 2 | 一键投递只能扫当前页 | 新增翻页扫描 + 多页批量投递（默认 5 页） |
| 3 | 岗位分析缺少公司信息 | 分析时自动抓取公司：行业/规模/成立时间/在招岗位等 |
| 4 | HR 长时间不上线也投递（浪费每日上限） | 新增 HR 活跃时间抓取 + 自动跳过长期不活跃的 HR |
| 5 | Web 端无法看到 HR 上次活跃时间 | 每个岗位卡片展示 HR 活跃状态 + 公司去重状态 |

---

## 1. 公司去重（避免重复发同一家公司）

### `boss_state.py` 新增
- `_normalize_company_name()` — 去除 "有限公司/集团/股份" 等后缀做模糊匹配
- `has_company_been_applied(company_name)` — 查该公司是否已发过（applied/replied 视为已发，pending/skipped/failed 不算）
- `list_applied_companies()` — 列出所有已发过公司

### `boss_automation.py` 修改
- `apply_to_job()` 新增参数 `company_name` 和 `dedup_company`：在投递前先查 DB，跳过已发过公司
- `apply_batch()` 现在支持传入 `List[dict]`，每条带 `company` 字段

### 新增 DB 表
- `companies` 表缓存公司信息（行业/规模/员工数/成立时间/在招岗位/福利等），24h 内复用

---

## 2. 翻页扫描 + 批量投递

### `boss_automation.py` 新增方法
- `go_to_next_page()` — 智能点击 BOSS「下一页」按钮（兜底：直接修改 URL 的 `&page=N`）
- `scan_and_apply_all_pages(max_pages, dedup_company, filter_inactive_hr)` — 多页扫描投递

### `boss_app.py` 新增/修改
- `POST /api/jobs/scan-and-apply` — 新增 `max_pages`、`dedup_company`、`filter_inactive_hr` 三个参数

---

## 3. 岗位分析时展示公司信息

### `boss_automation.py` 新增方法
- `fetch_company_info(company_name, company_id, use_cache, max_age_hours)` — 抓取公司信息
  - 优先用 BOSS 公开 API：`/wapi/zpgeek/company/info.json` + `/wapi/zpgeek/company/positions.json`
  - API 失败时兜底访问 `/gongsi/{id}.html` 解析 DOM
  - 结果缓存到 `companies` 表

### `boss_firefox.py` 增强
- `_extract_job_cards()` 额外抓取 `companyId` / `brandName`（从 `/gongsi/<id>.html` 链接 + `data-ka` 属性）

### `boss_app.py` 修改
- `POST /api/jobs/analyze` — 新增 `with_company_info` / `company_id` 字段；返回中带 `company_info`（行业/融资/规模/员工数/成立/在招岗位等）

### 新增端点
- `POST /api/company/info` — 主动抓取公司信息
- `GET /api/company/cache/{name}` — 只查缓存
- `POST /api/company/check-applied` — 检查某公司是否已发过
- `GET /api/companies/applied` — 列出所有已发过公司

---

## 4. HR 活跃时间抓取 + 过滤

### `boss_firefox.py` 新增
- `parse_hr_active(text)` — 解析 BOSS 的 "刚刚活跃 / 3日内活跃 / 本周活跃 / 30日内" 等文案
- `_extract_job_cards()` 额外抓 `hrActive` 文本
- `fetch_detail()` 详情页 HR 信息里多抓一份活跃时间

### `boss_automation.py` 修改
- `apply_to_job()` 新增参数 `hr_active_days` / `hr_active_label` / `filter_inactive_hr`
- 超过 `max_hr_inactive_days`（默认 7 天）未活跃的 HR → 自动跳过
- 详情页投递后回写 `hr_active_label` / `hr_active_days` 到 DB

### `boss_state.py` 新增列
- `applications.hr_active_label` — 原文（如 "3日内活跃"）
- `applications.hr_active_days` — 数字天数（-1 = 未知）

### 新增设置（默认值）
- `max_hr_inactive_days` = `7`
- `filter_inactive_hr` = `true`
- `dedup_company_by_default` = `true`

---

## 5. Web 端 UI 更新 (`static/dashboard.html`)

### 搜索栏新增
- ☑️ 「公司去重」复选框
- ☑️ 「跳过HR N 天未活跃」复选框 + 数字输入（默认 7）
- 按钮「翻5页一键投递」

### 岗位卡片新增
- ⏱ HR 活跃时间标签（绿/橙/红三色对应不同新鲜度）
- ⚠️ 「已发过」标签（命中数据库去重）

### 分析 Modal 新增
- 「🏢 公司信息」区块，展示行业/规模/成立/员工数/在招岗位等

### 设置 Tab 新增
- 「智能过滤」分组：HR 活跃阈值、跳过不活跃 HR、默认公司去重

---

## 6. CLI 新增命令 (`lakejob_cli/`)

| 命令 | 说明 |
|------|------|
| `lakejob scan-apply --max-pages 5 --no-dedup --no-filter-inactive` | 多页扫描投递 |
| `lakejob scan-apply-all --max-pages 5` | 翻页一键投递 |
| `lakejob company-info <公司名> [--no-cache]` | 抓取公司信息 |
| `lakejob company-check <公司名>` | 检查公司是否已发过 |
| `lakejob companies-applied` | 列出所有已发过公司 |

---

## 7. 数据库 schema 迁移

启动时会自动 `ALTER TABLE` 添加新列（兼容旧库）：
- `applications.company_id` (TEXT)
- `applications.brand_name` (TEXT)
- `applications.hr_active_label` (TEXT)
- `applications.hr_active_days` (INTEGER)

新增表 `companies`（公司信息缓存）。

---

## 测试情况

| 测试 | 结果 |
|------|------|
| 公司去重（精确/后缀变体/skipped 不算） | ✅ |
| 公司信息缓存 + 24h 复用 | ✅ |
| HR 活跃时间解析（10+ 场景） | ✅ |
| HR 活跃度过滤（边界 7/8 天） | ✅ |
| 设置读写 | ✅ |
| 模块导入 | ✅ |
| CLI 帮助 | ✅ |
| FastAPI Pydantic 模型 | ✅ |

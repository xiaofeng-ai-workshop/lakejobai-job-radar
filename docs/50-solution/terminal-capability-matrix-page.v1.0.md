---
target_doc: 50-solution/terminal-capability-matrix-page.v1.0.md
category: solution
version: 1.0
status: ⏳ 待拍板
supersedes:
product_version: 0.0.1
---

# 终端能力对比页面方案

> 状态：⏳ 待拍板
> 创建时间：2026-12-30
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。

## 背景与动机

当前项目按终端划分为 Web 控制台、CLI、AI Agent、独立面试子服务，另有一次性维护脚本。能力口径分散在 `core/capabilities.py` 注册表、`cli/schema.json`、`SKILL.md`、根 `README.md` 与 `docs/30-spec/capability-matrix.v1.0.md` 快照中，存在三个痛点：

1. **选型成本高**：用户与协作者需跨多处文档才能回答「哪个终端能干什么、哪些必须占用浏览器、哪些是 Web 独有」。
2. **声明与实现落差不可见**：实测发现 `resume_optimize` / `chat_suggestion` 后端路由存在但前端未对接；CLI `search` 的 `--welfare` 参数声明了却未透传；Web 无市场热词报告入口；CLI 无简历导入与设置写入。这类落差在静态快照里看不出来。
3. **Agent 契约无直观入口**：Agent 与 CLI 共用命令集，差异在发现机制与输出契约（`lakejob schema`、JSON 信封、错误码语义、安全边界），目前只能读 `SKILL.md` 文字。

机会：Web 控制台已有侧边栏与单页前端，新增一个只读「能力对比」标签，把注册表派生的能力矩阵与落差标注直接呈现，用最小成本建立统一选型入口。

## 方案

### 1. 目标与非目标

- **目标**：一页看清「能力 × 终端」可用性、浏览器依赖、命令/入口明细与已知落差，数据直接派生自注册表，不手抄。
- **非目标（本次不做）**：不修复已标注的实现落差；不新增权限体系、多语言、图表库或构建工具；不改变 `core/capabilities.py` 的能力条目语义；不做 Agent 自动调用页面的后端编排。

### 2. 单一真相源与接口契约

新增只读端点 `GET /api/capabilities`，建议独立 router `web/routers/capabilities.py` 并在 `web/main.py` 挂载（避免触碰 `web/routers/system.py` 中既有的快照式导入写法）。端点只调用 `core/capabilities.py` 的纯函数，不访问浏览器、不读写 SQLite、无副作用。

响应结构（JSON）：

| 字段 | 来源 | 说明 |
|---|---|---|
| `capabilities` | `generate_capability_matrix()` | 能力条目，含 `domain` / `key` / `title` / `surfaces` / `requires_browser` / `status` |
| `commands` | `generate_schema_dict()["commands"]` | 命令条目，含 `name` / `cli` / `endpoint` / `capability_key` / `status`，供点击展开 |
| `terminals` | 端点内常量元信息 | Web / CLI / AI Agent / 独立子服务四列的定位、入口、浏览器归属说明 |
| `caveats` | 端点内常量清单 | 「声明≠实现」标注，每条含 `capability_key` / `terminal` / `statement` / `evidence` / `impact` |

派生规则：

- **Agent 列由 CLI 派生**：`surfaces` 中 `cli` 可用即认为 Agent 可用，不重复计数；在 `terminals` 中单独给出 Agent 专属契约说明（`schema` 动态发现、JSON 信封、错误码语义 503/500/409/429/404、禁止死循环投递）。
- **独立子服务列**：仅 `surfaces` 含 `independent` 的能力标可用，注明独立数据库与需本地模型服务。
- **落差标注**：`caveats` 以代码证据为准（如 `web/routers/analyze.py` 有端点但 `dashboard.html` 无调用、`cli/cli.py` 未透传 `welfare`），修复后从清单删除，不靠前端写死文案。

### 3. 前端原型与交互

在 `web/static/dashboard.html` 侧边栏 `#sideNav` 增加第 6 项 `data-tab="capabilities"`「能力对比」，新增 `<div class="tab" id="tab-capabilities">`，并在 `switchTab` 的 `pageTitle` 映射中加入 `capabilities:'能力对比'`。沿用现有单文件 HTML + 原生 JS 风格，无构建、无 CDN。

页面结构（线框）：

```
┌ 能力对比 ───────────────────────────────────────────────┐
│ [终端卡片 × 4：Web / CLI / AI Agent / 独立子服务]         │
│ 筛选：[仅看终端差异] [仅看需浏览器] [全部]                 │
│ ────────────────────────────────────────────────────── │
│ 域   │ 能力 │ Web │ CLI │ Agent │ 独立 │ 浏览器 │ 说明    │
│ 采集 │ 采集岗位 │ ✅ │ ✅ │ ✅(派生) │ — │ 是 │ ▸ 展开    │
│ 分析 │ 简历优化 ⚠️ │ ⚠️ │ — │ — │ — │ 否 │ ▸ 展开    │
│ ...  │      │    │    │       │    │      │          │
│ ────────────────────────────────────────────────────── │
│ 已知落差清单（caveats 逐条列出证据与影响）                 │
└───────────────────────────────────────────────────────┘
```

交互约定：

- 按 `domain` 分组渲染矩阵；点击能力行展开 `commands` 中 `capability_key` 匹配的 `cli` 命令与 `endpoint`。
- 「仅看终端差异」过滤掉四列状态完全一致的能力；「仅看需浏览器」过滤 `requires_browser=true`。
- 加载中显示占位态；请求失败显示错误提示与重试按钮，不影响其他标签。

### 4. 原型验证与价值度量

| 指标 | 定义 | 目标 |
|---|---|---|
| 口径一致性 | 页面命令集合与 `lakejob schema` 返回值一致率 | 100% |
| 查询步数 | 回答「某能力能否在 CLI 使用」所需页面/文档跳转次数 | 由跨 4 处降到 1 页 |
| 落差可见性 | 已核实「声明≠实现」事项在页面可见比例 | 100% |
| 回归护栏 | 只读端点冒烟与前端标签切换无回归 | 测试全绿 |

验证方式：先以 `GET /api/capabilities` 返回结构做契约核对（不依赖前端），再在控制台页面完成标签切换、筛选、展开三项手工冒烟；确认可用后再考虑是否扩展。

### 5. 路线图

| 阶段 | 范围 | 对应任务 |
|---|---|---|
| M1（数据面） | 只读端点 + 契约测试 | T0、T1、T3 |
| M2（展示面） | 第 6 个标签 + 筛选与展开 | T2 |
| M3（收敛面，独立批次） | 逐项修复 caveats 中已核实落差，并同步注册表与页面 | 不在本方案范围 |

## 预期效果（验收长啥样）

1. 打开 Web 控制台可见「能力对比」标签，页面数据来自 `GET /api/capabilities`，无前端手抄能力清单。
2. 矩阵覆盖注册表全部能力域与能力项，四列终端口径与 `core/capabilities.py`、`lakejob schema` 一致；Agent 列明确标注由 CLI 派生并附专属契约说明。
3. 筛选「仅看终端差异」「仅看需浏览器」与点击展开命令明细均可用；已知落差逐条展示证据与影响。
4. `LAKEJOB_WEB_TESTS=1 python -m pytest -s tests/test_web_api.py` 与 `python -m ruff check --select F821 web/` 通过；文档门禁 `python scripts/check-docs.py --root . --docs docs` 的 FAIL 为 0。

## 任务拆解（只引用任务层，不内嵌任务表）

按 `docs/60-task/terminal-capability-matrix-page-tasks.v1.0.md` 的 T0–T4 执行；本方案获批前不实施任何代码改动。

## 风险与缓解

| 风险 | 缓解 |
|---|---|
| 注册表与页面双份维护导致漂移 | 端点直接派生 `core/capabilities.py`，前端不内置能力清单；测试断言端点与 `lakejob schema` 命令集合一致 |
| 落差标注随代码修复过期 | `caveats` 每条绑定代码证据，修复时同批删除对应条目并更新测试 |
| 触碰 `system.py` 既有快照导入引发状态读取问题 | 新建独立 router，不改 `web/routers/system.py` 与 `web/deps.py` |
| 前端单文件增大影响加载 | 复用现有 CSS 变量与结构，不引入外部依赖；只增一个标签容器与一段渲染逻辑 |
| 浏览器互斥约束 | 端点为纯只读 Python 函数，不申请 `browser_session`，与采集链路无资源竞争 |

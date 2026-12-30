---
target_doc: 60-task/terminal-capability-matrix-page-tasks.v1.0.md
category: task
version: 1.0
status: ⏳ 待拍板
supersedes:
product_version: 0.0.1
---

# 终端能力对比页面 · 任务清单

> 状态：⏳ 待拍板
> 创建时间：2026-12-30
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。
> 对应方案：`docs/50-solution/terminal-capability-matrix-page.v1.0.md`

## 任务表（唯一真相源）

| 编号 | 内容 | 完成标准 | 验证标准 |
|---|---|---|---|
| T0 | 定稿 `GET /api/capabilities` 响应契约与 `caveats` 清单：明确 `capabilities` / `commands` / `terminals` / `caveats` 四字段结构；逐条核实「声明≠实现」事项的代码证据（`web/routers/analyze.py`、`web/static/dashboard.html`、`cli/cli.py`） | 字段与 `core/capabilities.py` 派生函数输出一致；`caveats` 每条含 `capability_key` / `terminal` / `statement` / `evidence` / `impact`，无未经核实的条目 | 对照 `lakejob schema` 与前端/CLI 源码逐条核对，输出核对记录；契约不依赖浏览器与 SQLite |
| T1 | 新增独立只读 router `web/routers/capabilities.py`（含 `GET /api/capabilities`），在 `web/main.py` 挂载；不修改 `web/routers/system.py` 与 `web/deps.py` | 端点返回 T0 契约四字段；仅调用 `core/capabilities.py` 纯函数 + 模块常量；无浏览器申请、无数据库写入、无重复 `operation_id` | `LAKEJOB_WEB_TESTS=1 python -m pytest -s tests/test_web_api.py` 通过；`curl http://127.0.0.1:8010/api/capabilities` 返回结构与 `lakejob schema` 命令集一致 |
| T2 | 在 `web/static/dashboard.html` 新增第 6 个标签「能力对比」：侧边栏 `#sideNav` 增 `data-tab="capabilities"`、新增 `#tab-capabilities`、`switchTab` 标题映射与数据加载；实现按域分组矩阵、终端卡片、筛选（仅看终端差异 / 仅看需浏览器）、点击展开命令明细、落差清单与失败重试 | 复用现有 CSS 变量与原生 JS，无构建、无 CDN；前端不内置能力清单；Agent 列注明由 CLI 派生并附专属契约说明；不影响其余 5 个标签 | 启动控制台打开页面：切换标签、两种筛选、展开明细各一次，无 JS 报错；记录手工冒烟结果，验收后停掉临时服务 |
| T3 | 补测试与静态护栏：`tests/test_capabilities.py` 增加端点派生一致性断言；`tests/test_web_api.py` 将 `/api/capabilities` 加入 `READONLY_ENDPOINTS` | 断言覆盖能力条目数、命令集合与 `lakejob schema` 一致、Agent 列由 CLI 派生；只读端点冒烟包含新端点 | `python -m pytest tests/test_capabilities.py` 全绿；`LAKEJOB_WEB_TESTS=1 python -m pytest -s tests/test_web_api.py` 全绿；`python -m ruff check --select F821 web/` 零输出（未定义名检查，等价于 pyflakes 的 undefined name 护栏） |
| T4 | 文档同步与验收：`docs/90-changelog.md` 记本次变更；`docs/10-user-manual/capabilities.v1.0.md` 增「终端能力对比页面」入口；刷新 `docs/_board.md`；按自审清单比对方案「预期效果」 | 文档同步完成、门禁零 FAIL、工作区干净；方案预期效果逐条有证据 | `python scripts/check-docs.py --root . --docs docs` 退出码 0；`git status --short` 无未暂存改动 |

## 验收方式

逐条对应验证标准执行，并汇总四项证据：

1. T0 契约核对记录（含 `caveats` 逐条代码证据）。
2. T1/T3 自动化测试输出（pytest 与 ruff 未定义名检查）。
3. T2 页面手工冒烟结果（标签切换、筛选、展开均无报错）。
4. T4 文档门禁输出与工作区状态。

全部通过且与 `docs/50-solution/terminal-capability-matrix-page.v1.0.md` 的「预期效果」逐条比对一致，方可判定完成；本批不修复 `caveats` 中已核实的落差（属 M3 独立批次）。

---
target_doc: 00-quick-start/quick-start.v1.0.md
category: guide
version: 1.0
status: ✅ 已生效
supersedes:
---

# 快速开始

> 状态：✅ 已生效
> 创建时间：2026-12-30
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。

## 1. 这是什么

基于 Playwright + Firefox 的 BOSS 直聘个人求职辅助工具，提供 Web 控制台与命令行（Command Line Interface，简称 CLI）两套入口，共用本地 SQLite 与登录态。

## 2. 最短跑通路径

以下步骤均在仓库根执行；详细分步说明以既有手册为准，本文件不复制其内容：

1. 安装依赖与浏览器内核：见根 `README.md`「安装」节。
2. 启动控制台：`lakejob server --start --port 8010`（等价 `python -m web.main --port 8010`）。
3. 浏览器打开 `http://127.0.0.1:8010`，在「设置」页启动浏览器并扫码登录。
4. 环境自检：`lakejob doctor`、`lakejob schema`、`lakejob status`。
5. 采集与出报告：按 [`../10-user-manual/web-console.v1.0.md`](../10-user-manual/web-console.v1.0.md) 场景一执行，或按 [`../10-user-manual/cli-batch.v1.0.md`](../10-user-manual/cli-batch.v1.0.md) 用 `lakejob collect` + `lakejob batch match-report`。

## 3. 完成判据

- `lakejob doctor` 返回 `ok=true`
- `lakejob status` 返回 `browser_running: true`
- 成功采集岗位并生成至少一份本地 Markdown 报告

## 4. 权威入口

| 诉求 | 去哪读 |
|---|---|
| 安装、快速开始、架构总览 | 根 `README.md` |
| 新手分步操作 | [`../10-user-manual/web-console.v1.0.md`](../10-user-manual/web-console.v1.0.md) |
| 命令清单与能力矩阵 | [`../30-spec/capability-matrix.v1.0.md`](../30-spec/capability-matrix.v1.0.md)（运行时 `lakejob schema`） |
| 系统能力、完善度与已知边界 | [`../10-user-manual/capabilities-guide.v1.0.md`](../10-user-manual/capabilities-guide.v1.0.md) |
| 全部受管文档索引 | `docs/_board.md`（由脚本生成） |

---
target_doc: 10-user-manual/capabilities.v1.0.md
category: guide
version: 1.0
status: ✅ 已生效
supersedes:
---

# 项目能力边界（Capabilities）

> 状态：✅ 已生效
> 创建时间：2026-12-30
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。

## 1. 这是什么

本文件是治理口径下的能力边界指针；**能力清单的唯一真相源是 `core/capabilities.py`**（能力注册表与命令注册表），不在此手抄，避免多处漂移。

## 2. 能做什么

- 采集岗位与补齐职位描述（Job Description，简称 JD）全文入库
- 单岗位匹配分析、简历-JD 批量匹配报告、市场热词报告
- 单个 / 批量投递、聊天监控与 AI 自动回复、候选池管理
- 设置管理（AI Key、简历摘要、每日上限、提示词）、服务启停与诊断

各终端（Web 控制台 / CLI / AI Agent / 独立面试子服务）的可用性矩阵见 [`../30-spec/capability-matrix.v1.0.md`](../30-spec/capability-matrix.v1.0.md)；Web 控制台侧边栏第 6 个标签「能力对比」直接展示动态矩阵与已知落差，数据由只读端点 `GET /api/capabilities` 从 `core/capabilities.py` 派生，不手抄清单。

## 3. 不能做什么（边界）

- 仅用于个人账号求职辅助；不得批量注册、商业采集或规避风控
- Web 控制台无市场热词报告入口（仅 CLI 提供）
- CLI 无简历文件导入与设置写入命令（Web 独占）
- 浏览器登录态为单例，Web 控制台与 CLI 采集共用同一 Firefox profile，不得同时驱动

## 4. 已知局限

- 简历优化、沟通话术建议后端端点已就绪，但前端弹窗尚未对接
- CLI 的 `search` 命令声明了福利筛选参数，实际未透传到后端
- 岗位画像聚类仅停留在方案阶段，无实现代码

完善度分级、逐能力使用方法与已知边界明细以 [`../10-user-manual/capabilities-guide.v1.0.md`](capabilities-guide.v1.0.md) 为准；最新状态见 `docs/_board.md`（由脚本生成）。

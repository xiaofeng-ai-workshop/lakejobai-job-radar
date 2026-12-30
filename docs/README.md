# 文档导航

> §5.4 文档归树（2026-09-11）后，所有非营销/口播文档统一进 `docs/`。本文档是入口分流页。

---

## 你是哪种读者？

| 角色 / 场景 | 推荐入口 |
|---|---|
| 👤 **打算日常用 Web 控制台投简历** | [docs/usage/web-console.md](usage/web-console.md) |
| 🤖 **写 AI Agent / 实时脚本调用 CLI** | [docs/usage/cli-agent.md](usage/cli-agent.md) + [SKILL.md](../SKILL.md) |
| ⏰ **写定时任务 / 批处理 / cron** | [docs/usage/cli-batch.md](usage/cli-batch.md) |
| 🏗️ **想了解架构 / 改源码** | [docs/architecture/调用面架构.md](architecture/调用面架构.md) |
| 📋 **看能力清单 / 命令矩阵** | [docs/architecture/能力矩阵.md](architecture/能力矩阵.md) |
| 🧭 **看系统能力 + 怎么用（含不完善项）** | [docs/usage/capabilities.md](usage/capabilities.md) |
| 📜 **看版本变更历史** | [docs/dev/changelog.md](dev/changelog.md) |
| 🛠️ **参与开发 / 提 PR** | [docs/dev/contributing.md](dev/contributing.md) |
| 📝 **看过滤词草稿 / 规则** | [docs/dev/filter_rules.md](dev/filter_rules.md) |
| 🔮 **看规划中、未落地的能力** | [docs/plans/llm-analysis-upgrade.md](plans/llm-analysis-upgrade.md) |
| 📐 **简历↔岗位画像匹配（PRD+TRD）** | [docs/plans/PRD-简历岗位画像匹配.md](plans/PRD-简历岗位画像匹配.md) · [TRD](plans/TRD-简历岗位画像匹配.md) |
| 🎬 **看产品介绍稿 / 视频口播** | [SCRIPT.md](../SCRIPT.md)（不进 doc 树，保持原位） |

---

## 架构

- [docs/architecture/架构重组方案.md](architecture/架构重组方案.md) — 当前架构总纲 + P0~P5 决策记录
- [docs/architecture/调用面架构.md](architecture/调用面架构.md) — 调用面 / 适配器拆分梳理
- [docs/architecture/能力盘点.md](architecture/能力盘点.md) — 现有能力清单（重组前盘点）
- [docs/architecture/能力矩阵.md](architecture/能力矩阵.md) — 能力 × 调用面可用性矩阵（**由 `core/capabilities.py` 派生**）
- [docs/architecture/ADR/](architecture/ADR/) — 架构决策记录
  - [0001 浏览器单例归 Web](architecture/ADR/0001-浏览器单例归Web.md)
  - [0002 能力注册表与配置单一真相源](architecture/ADR/0002-能力注册表与配置单一真相源.md)
  - [0003 不设独立脚本适配器](architecture/ADR/0003-不设独立脚本适配器.md)

---

## 文档树

```
docs/
├── README.md                  ← 本文件（入口分流）
├── architecture/              ← 架构与决策
│   ├── 架构重组方案.md
│   ├── 调用面架构.md
│   ├── 能力盘点.md
│   ├── 能力矩阵.md            （由 core/capabilities.py 派生）
│   └── ADR/
├── usage/                     ← 三类读者用法
│   ├── web-console.md         （给人：Web 控制台日常）
│   ├── cli-agent.md           （给 Agent / 实时脚本）
│   ├── cli-batch.md           （给批处理 / 定时任务）
│   └── capabilities.md        （系统能力清单 + 使用方法 + 已知边界）
├── dev/                       ← 开发者资料
│   ├── changelog.md           （CHANGELOG + CHANGES 合并）
│   ├── contributing.md
│   └── filter_rules.md
└── plans/                     ← 规划中、未落地的能力
    └── llm-analysis-upgrade.md
```

## 文档版本与治理

- **CLI 命令清单**：唯一真相源是 `core/capabilities.py`，由其派生 `cli/schema.json`、`docs/architecture/能力矩阵.md`、SKILL.md/README.md 的命令段。
- **版本号**：`pyproject.toml` 唯一来源，README / SKILL / 后端 `core.config.get_version()` 统一读取。
- **死链下架**：决策见 ADR，下架标准见架构方案 §8「死链下架干净」项。
- **文档归树**：§5.4 动作清单已 P4 完成（机械部分 + 内容改写部分），后续新文档按本文档树结构追加。

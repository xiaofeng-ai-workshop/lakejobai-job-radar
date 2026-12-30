---
target_doc: glossary.md
category: guide
version: 1.0
status: ✅ 已生效
supersedes:
---

# 术语表

> 状态：✅ 已生效
> 创建时间：2026-12-30
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。

## 项目术语

| 术语 | 全称 / 含义 |
|---|---|
| JD | 职位描述（Job Description），指招聘岗位的完整说明文本 |
| CLI | 命令行界面（Command Line Interface），本项目入口为 `lakejob` |
| Web 控制台 | 本项目 `http://127.0.0.1:8010` 的单页前端，Firefox 登录态唯一 owner |
| ADR | 架构决策记录（Architecture Decision Record），归 `30-spec/` |
| 能力注册表 | `core/capabilities.py`，能力与 CLI 命令的唯一真相源 |
| 四态 | 文档生命周期状态：📝 草稿 / ⏳ 待拍板 / ✅ 已生效 / ⛔ 归档 |
| 看板 | `docs/_board.md`，由 `check-docs.py` 依 front-matter 自动生成的唯一权威索引 |

## 使用约定

- 缩写、代号、方案编号在文档与聊天回复中首次出现处展开，禁止无定义裸用。
- 通用治理术语以 `doc-governance` skill 12 册为准，本表只收项目本地化词条。

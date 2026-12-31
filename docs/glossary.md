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
| L1 / L2 / L3 | 三层评分：L1 简历质量分（`quality_score`，衡量简历表达与 ATS 水平）、L2 单 JD 匹配分（`match_score`，投递闸门唯一依据）、L3 方向画像契合分（`fit_score`，方向选型与周期评估） |
| ATS | 简历筛查系统（Applicant Tracking System），指招聘方用于解析与筛选简历的系统 |
| 四维明细 | L2 匹配分的标准化拆解：岗位关键词匹配、相关工作经历匹配、必备技能覆盖、优先条件覆盖，每维含命中（`hit`）、缺口（`gap`）与建议（`suggestion`） |
| `quality_delta` | 优化后简历质量分相对父版本的提升值，由 `quality_score - 原版 quality_score` 计算，不设冗余列 |
| `force_refresh` | 跳过缓存、强制重新调用大模型打分/优化的请求参数 |
| `target_role_id` | 目标岗位实体主键（`target_roles.id`），画像、匹配与周期差异对比均按此外键关联 |
| CLI | 命令行界面（Command Line Interface），本项目入口为 `lakejob` |
| Web 控制台 | 本项目 `http://127.0.0.1:8010` 的单页前端，Firefox 登录态唯一 owner |
| ADR | 架构决策记录（Architecture Decision Record），归 `30-spec/` |
| 能力注册表 | `core/capabilities.py`，能力与 CLI 命令的唯一真相源 |
| 四态 | 文档生命周期状态：📝 草稿 / ⏳ 待拍板 / ✅ 已生效 / ⛔ 归档 |
| 看板 | `docs/_board.md`，由 `check-docs.py` 依 front-matter 自动生成的唯一权威索引 |

## 使用约定

- 缩写、代号、方案编号在文档与聊天回复中首次出现处展开，禁止无定义裸用。
- 通用治理术语以 `doc-governance` skill 12 册为准，本表只收项目本地化词条。

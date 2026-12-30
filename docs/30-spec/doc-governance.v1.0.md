---
target_doc: 30-spec/doc-governance.v1.0.md
category: spec
version: 1.0
status: ✅ 已生效
supersedes:
---

# 文档治理 · 项目适配层

> 状态：✅ 已生效
> 创建时间：2026-12-30
> 更新时间：2026-12-30
> 关联规范：根 `DOC-GOVERNANCE.md` 指针；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读 12 册，本文件只写本项目本地化条款。

## 1. 唯一真相源与派生链

- 能力与 CLI 命令的唯一真相源是 `core/capabilities.py`；由其派生 `cli/schema.json`、`docs/30-spec/capability-matrix.v1.0.md`、`SKILL.md`、`README.md` 命令段及 `docs/10-user-manual/capabilities.v1.0.md`。禁止在前端、文档或脚本中手抄命令清单。
- 文档索引唯一权威为 `docs/_board.md`（由 `scripts/check-docs.py` 生成，不手编）；旧 `docs/README.md` 已删除。
- 变更与状态看板为 `docs/90-changelog.md`（category: meta）。

## 2. 目录落地与历史路径映射

本次治理将旧中文目录 `architecture/`、`dev/`、`plans/`、`usage/` 全部归位到规范 12 类目录。已建目录：`00-quick-start/`、`10-user-manual/`、`30-spec/`、`40-requirement/`、`50-solution/`、`60-task/`；根级约定名文件 `glossary.md`、`90-changelog.md`。未建可选目录缺失只产生 WARNING，不新建空目录。

历史中文文件名 → ASCII 版本化文件名映射（供查找旧引用）：

| 旧路径（相对 `docs/`） | 现路径 |
|---|---|
| `architecture/ADR/0001-浏览器单例归Web.md` | `30-spec/adr-0001-browser-singleton-web.v1.0.md` |
| `architecture/ADR/0002-能力注册表与配置单一真相源.md` | `30-spec/adr-0002-capability-registry-single-source.v1.0.md` |
| `architecture/ADR/0003-不设独立脚本适配器.md` | `30-spec/adr-0003-no-script-adapter.v1.0.md` |
| `architecture/架构重组方案.md` | `30-spec/architecture-reorg.v1.0.md` |
| `architecture/能力盘点.md` | `30-spec/capability-inventory.v1.0.md` |
| `architecture/能力矩阵.md` | `30-spec/capability-matrix.v1.0.md` |
| `architecture/调用面架构.md` | `30-spec/call-surface-architecture.v1.0.md` |
| `dev/changelog.md` | `90-changelog.md` |
| `dev/contributing.md` | `10-user-manual/contributing.v1.0.md` |
| `dev/filter_rules.md` | `30-spec/filter-rules.v1.0.md` |
| `plans/PRD-简历岗位画像匹配.md` | `40-requirement/resume-profile-match-prd.v1.0.md` |
| `plans/TRD-简历岗位画像匹配.md` | `50-solution/resume-profile-match-trd.v1.0.md` |
| `plans/llm-analysis-upgrade.md` | `50-solution/llm-analysis-upgrade.v1.0.md` |
| `usage/capabilities.md` | `10-user-manual/capabilities-guide.v1.0.md` |
| `usage/cli-agent.md` | `10-user-manual/cli-agent.v1.0.md` |
| `usage/cli-batch.md` | `10-user-manual/cli-batch.v1.0.md` |
| `usage/web-console.md` | `10-user-manual/web-console.v1.0.md` |

## 3. 四态裁定与归档口径

- 未落地规划（`40-requirement/resume-profile-match-prd.v1.0.md`、`50-solution/resume-profile-match-trd.v1.0.md`、`50-solution/llm-analysis-upgrade.v1.0.md`）标 `⏳ 待拍板`，保留在 `_board.md` 可见，不作为已交付能力依据。
- 已交付决策记录、重组基线快照、能力清单与用户手册标 `✅ 已生效`；能力清单类文档头部须指明 `core/capabilities.py` 为真值源，避免多份快照漂移。
- 归档触发与血缘按通用规范 §2.5–§2.7 执行；归档动作单独成一次提交，不混入业务提交。历史文档不符合现行内容门禁时不回填正文，直接归档留档。

## 4. 路径、编码与运行约定

- 脚本与文档中不存绝对路径；命令示例一律相对仓库根，需要覆盖时用环境变量。
- 项目使用 `.venv` 时，命令同时保留 `.\.venv\Scripts\python.exe <脚本>`（推荐）与 `python <脚本>` 两种写法。
- Windows 脚本编码：`.cmd` / `.bat` 为 CRLF + 纯 ASCII + 无 BOM；`.ps1` 为 UTF-8 with BOM。中文说明只放 Markdown。
- 用户默认终端为 PowerShell（5.1 不支持 `&&`），命令示例用 `;` 或拆多条。
- `.workbuddy/` 与 `.boss_profile/` 为工作数据与登录态目录，不纳入受管文档。

## 5. 协作边界与交付纪律

- 未经项目所有者显式命令，绝不主动触发 BOSS 数据采集动作（`collect` / `scan` / `search` / `fetch-details`）；排查采集链路缺陷时的小范围验证需在当次对话内说明目的与范围。
- 提交按业务线隔离，逐文件核对归属，只用精确路径暂存，禁 `git add .` / `git add -A`；同一文件混多条业务线按行级拆分。
- 提交前门禁：`python scripts/check-docs.py --root . --docs docs`，FAIL 须为 0。
- 文档、图表、聊天回复与记忆不写姓名、户号、门牌地址、电话、身份证号等敏感信息及可关联组合；产出前自查清除。
- 缩写、代号与方案编号首次出现处展开；说明文档用 Markdown + 受控尺寸图片，不产出大 HTML 文件。

## 6. 通用细则路由

12 册通用规范（分类、四态、版本血缘、检查项、看板、归档等）不在本文件复述，按 `doc-governance` skill 的 `SKILL.md` 路由表按需读取；本适配层与通用规范冲突时以通用规范为准，本地化差异以本文件为准。

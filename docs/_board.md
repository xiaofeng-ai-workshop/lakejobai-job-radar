# 文档看板（唯一权威索引 · 由 check-docs.py 据 front-matter 生成）

> 本文件是 `docs/` 的唯一权威索引，由校验脚本依各文档 front-matter 自动汇总，**不手编**。
> 旧 `docs/README.md` 已塌缩进本文件并删除，避免双索引漂移。
> 状态四态：`📝 草稿` / `⏳ 待拍板` / `✅ 已生效` / `⛔ 归档`（归档为唯一终态，两种读法：能按它做 / 别再按它做）。
> 归档件（`docs/archive/` 下）退出活跃流转、不纳入本表，按原分类与分组键列在文末「已归档能力索引」。
> `journal/` 旁路区（issue/meeting/retro）只增不改、不升版本，不纳入本表；`evidence/` 用完即弃、全量 gitignore，不参与校验。

## 受管文档

| 路径 | 类 | 状态 | target_doc |
|------|----|------|-----------|
| `00-quick-start/_template.md` | guide | 草稿 | `00-quick-start/xxx.v1.0.md` |
| `00-quick-start/quick-start.v1.0.md` | guide | 已生效 | `00-quick-start/quick-start.v1.0.md` |
| `10-user-manual/_template.md` | guide | 草稿 | `10-user-manual/xxx.v1.0.md` |
| `10-user-manual/capabilities-guide.v1.0.md` | guide | 已生效 | `10-user-manual/capabilities-guide.v1.0.md` |
| `10-user-manual/capabilities.v1.0.md` | guide | 已生效 | `10-user-manual/capabilities.v1.0.md` |
| `10-user-manual/cli-agent.v1.0.md` | guide | 已生效 | `10-user-manual/cli-agent.v1.0.md` |
| `10-user-manual/cli-batch.v1.0.md` | guide | 已生效 | `10-user-manual/cli-batch.v1.0.md` |
| `10-user-manual/contributing.v1.0.md` | guide | 已生效 | `10-user-manual/contributing.v1.0.md` |
| `10-user-manual/web-console.v1.0.md` | guide | 已生效 | `10-user-manual/web-console.v1.0.md` |
| `20-design/_template.md` | design | 草稿 | `20-design/xxx.v1.0.md` |
| `20-design/product-vision.v1.0.md` | design | 待拍板 | `20-design/product-vision.v1.0.md` |
| `30-spec/_template.md` | spec | 草稿 | `30-spec/xxx.v1.0.md` |
| `30-spec/adr-0001-browser-singleton-web.v1.0.md` | spec | 已生效 | `30-spec/adr-0001-browser-singleton-web.v1.0.md` |
| `30-spec/adr-0002-capability-registry-single-source.v1.0.md` | spec | 已生效 | `30-spec/adr-0002-capability-registry-single-source.v1.0.md` |
| `30-spec/adr-0003-no-script-adapter.v1.0.md` | spec | 已生效 | `30-spec/adr-0003-no-script-adapter.v1.0.md` |
| `30-spec/architecture-reorg.v1.0.md` | spec | 已生效 | `30-spec/architecture-reorg.v1.0.md` |
| `30-spec/call-surface-architecture.v1.0.md` | spec | 已生效 | `30-spec/call-surface-architecture.v1.0.md` |
| `30-spec/capability-inventory.v1.0.md` | spec | 已生效 | `30-spec/capability-inventory.v1.0.md` |
| `30-spec/capability-matrix.v1.0.md` | spec | 已生效 | `30-spec/capability-matrix.v1.0.md` |
| `30-spec/doc-governance.v1.0.md` | spec | 已生效 | `30-spec/doc-governance.v1.0.md` |
| `30-spec/filter-rules.v1.0.md` | spec | 已生效 | `30-spec/filter-rules.v1.0.md` |
| `30-spec/jd-split-and-scenario-tech-route.v1.0.md` | spec | 已生效 | `30-spec/jd-split-and-scenario-tech-route.v1.0.md` |
| `40-requirement/_template.md` | requirement | 草稿 | `40-requirement/xxx.v1.0.md` |
| `40-requirement/resume-profile-match-prd.v1.0.md` | requirement | 待拍板 | `40-requirement/resume-profile-match-prd.v1.0.md` |
| `40-requirement/web-capability-completion-prd.v1.0.md` | requirement | 已生效 | `40-requirement/web-capability-completion-prd.v1.0.md` |
| `50-solution/_template.md` | solution | 草稿 | `50-solution/xxx.v1.0.md` |
| `50-solution/llm-analysis-upgrade.v1.0.md` | solution | 待拍板 | `50-solution/llm-analysis-upgrade.v1.0.md` |
| `50-solution/resume-profile-match-trd.v1.0.md` | solution | 待拍板 | `50-solution/resume-profile-match-trd.v1.0.md` |
| `50-solution/terminal-capability-matrix-page.v1.0.md` | solution | 待拍板 | `50-solution/terminal-capability-matrix-page.v1.0.md` |
| `50-solution/web-capability-completion.v1.0.md` | solution | 已生效 | `50-solution/web-capability-completion.v1.0.md` |
| `60-task/_template.md` | task | 草稿 | `60-task/xxx.v1.0.md` |
| `60-task/terminal-capability-matrix-page-tasks.v1.0.md` | task | 待拍板 | `60-task/terminal-capability-matrix-page-tasks.v1.0.md` |
| `60-task/web-capability-completion-tasks.v1.0.md` | task | 已生效 | `60-task/web-capability-completion-tasks.v1.0.md` |
| `90-changelog.md` | meta | 已生效 | `90-changelog.md` |
| `glossary.md` | guide | 已生效 | `glossary.md` |

## 目录结构（规范口径 · 12 类 category）

| 目录 | category | 职责 | 必选 |
|------|----------|------|------|
| `00-quick-start/` | guide | 快速开始 | 必选 |
| `10-user-manual/` | guide | 用户手册 / runbook / 运维手册 | 必选 |
| `20-design/` | design | WHY/WHAT：愿景、路线图 | 可选 |
| `30-spec/` | spec | HOW：系统骨架、架构、ADR | 可选 |
| `40-requirement/` | requirement | 需求 / PRD | 可选 |
| `50-solution/` | solution | 功能技术方案 + 预期效果（只引任务） | 必选 |
| `60-task/` | task | 任务清单（内容/完成/验证三列，唯一真相源） | 必选 |
| `70-test/` | test | 测试计划 / 用例 / 报告 | 可选 |
| `reference/` | reference | 跨生命周期外部参考 | 可选 |
| `journal/issues/` | issue | Issue 记录（只增不改） | 可选 |
| `journal/meetings/` | meeting | 会议纪要（只增不改） | 可选 |
| `journal/retros/` | retro | 故障复盘（只增不改） | 可选 |
| `glossary.md` | guide | 术语表（根级约定名） | 必选 |
| `90-changelog.md` | meta | 变更 / 看板（根级约定名） | 必选 |
| `archive/<原分类目录>/<分组键>/` | — | 归档区（保留完整原相对路径，见下方已归档能力索引） | — |
| `evidence/` | — | 旁路区（用完即弃、gitignore、不参与校验） | — |

> 生成物 `_board.md` 不纳入校验。

## 已归档能力索引（由 check-docs.py 自 archive/ 自动生成）

> 归档件退出活跃流转、归档是终态；此处按分类与分组键列出，保证已完成能力仍可查。

| 原分类 | 分组键 | 归档路径 | 类 | 状态 |
|--------|--------|---------|----|------|

---
target_doc: 40-requirement/resume-profile-match-prd.v1.0.md
category: requirement
version: 1.0
status: ⏳ 待拍板
supersedes:
---

> 状态：⏳ 待拍板
> 创建时间：2026-12-30
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。
> 关联扩展：本 PRD 的「简历 ↔ 岗位画像」口径已纳入 [PRD — Web 端核心能力补齐](web-capability-completion-prd.v1.0.md) 与 [方案 — Web 端核心能力补齐](../50-solution/web-capability-completion.v1.0.md)，按 Web 优先落地；原 CLI 版选项 A 不再单独实施。

> ⚠️ **本文件为「未落地方案」**，仅供 review 与规划参考，**不反映当前已交付能力**。
> 架构重组 §5.4 文档归树（2026-09-11）后，规划类文档统一进 `docs/40-requirement/`；本文件加此横幅以避免与已交付文档混淆。
> 关联文档：[TRD-简历岗位画像匹配.md](../50-solution/resume-profile-match-trd.v1.0.md)（技术设计，含精确代码改动点）

# PRD — 简历 vs 岗位画像匹配（选项 A）

> **状态**：待评审 · 2026-09-17
> **选项**：A（只新增"简历 ↔ 岗位画像"匹配，不改现有 `match-report` / `market-report`）
> **提出背景**：用户在 2026-09-17 设计讨论中确认——"岗位报告应理解为岗位画像，简历匹配应跟岗位画像匹配，而非逐条具体 JD"

---

## 0. 背景与问题

### 0.1 现状（P5 重构后真实代码）
- **简历 vs 具体 JD**：`core/analyze.py:647 analyze_match()` 把简历与**每个具体 JD** 逐条 LLM 打分——
  `for job in jobs: _analyze_llm(job, resume)`（`analyze.py:701`），N 个岗 = **N 次 LLM 调用**。
- **岗位画像（已存在）**：`core/analyze.py:598 analyze_market()` 输出某方向的聚合画像——技能词频 `freq`、类别 `cats`、薪资分布、经验/学历分布。它就是"这个方向长什么样"，**当前只用于 `market-report`，不含简历**。

### 0.2 三个痛点
1. **冗余烧钱**：同方向 JD 八成雷同，却每条单独打分，N 次 LLM 成本高。
2. **不回答角色契合**：用户要的是"我适不适合 AI项目经理 这个方向"，而逐 JD 打分只答"我适合 JD #12345 吗"。
3. **受单 JD 噪声大**：小公司 JD 与大厂 JD 分差悬殊，结论不稳定，难以做方向级决策。

### 0.3 用户洞察（2026-09-17）
`market-report` 的产物本质就是**岗位画像**。简历应匹配画像，得**角色级契合度**（一次调用、稳定、可复用），而非逐条 JD。

---

## 1. 目标

- **G1** 新增"简历 ↔ 岗位画像"匹配能力，**一次 LLM 调用**出角色级契合度。
- **G2** 画像带**覆盖率权重**：按技能在岗位中的出现比例区分"必备"（高覆盖）vs"加分项"（低覆盖），比逐 JD 打分更能反映真实契合。
- **G3** 与现有 `match-report` 并存，用户按场景选用（方向级用画像匹配，具体投递用逐 JD）。

---

## 2. 非目标（明确边界）

| 项 | 说明 |
|---|---|
| ❌ 不改 `match-report` | 选项 A 只新增；逐 JD 打分行为完全保留 |
| ❌ 不做逐 JD 下钻报告 | 那是选项 B 范畴（先画像定级、再逐 JD 下钻） |
| ❌ 不引入 embedding / 聚类 | `docs/50-solution/llm-analysis-upgrade.v1.0.md` 第一阶段 `cluster.py` 是独立规划（JD 侧多画像聚类） |
| ❌ 不动 DB schema | 纯读 SQLite + 复用 `match_cache.json` |
| ❌ 本期不做 Web 端点 | CLI 为主；Web 入口（`/api/analyze/profile`）留待后续（见 TRD §9） |

---

## 3. 用户故事

- **US1（求职者）**：作为求职者，我想知道"以我的简历，适合投 AI项目经理 方向吗" → 跑
  `lakejob batch profile-match --search-kw AI项目经理`，一次得到角色契合度 + 缺失核心技能 + 建议。
- **US2（PMO 多方向评估）**：作为 PMO，我想低成本（1 次 LLM 而非 N 次）批量评估自己在多个方向
  （AI项目经理 / 项目经理 / FDE / AI测试）的适配度，做方向取舍。

---

## 4. 功能需求

| 编号 | 需求 | 说明 |
|---|---|---|
| **FR1** | 岗位画像聚合 | 给定方向，复用 `analyze_market` 的强相关样本，输出结构化画像：top 技能 + 各技能覆盖率 + 薪资带 + 经验/学历分布 |
| **FR2** | 角色匹配 | 简历文本 ↔ 画像，**一次 LLM 调用**，输出 `role_fit_score / covered_skills / missing_core_skills / advice / summary / decision` |
| **FR3** | 无 Key 降级 | 未配置 AI Key 时，用关键词覆盖率给出 `role_fit_score`（零成本，对齐现有 `_keyword_score` 模式） |
| **FR4** | 报告落盘 | `reports/` 下，文件名遵循现有命名规范（`年-月-日-方向（城市）[·软件向].md`，同名覆盖） |
| **FR5** | 隔离继承 | 默认按 `search_kw` 单方向隔离；宽词（项目经理）自动 ⊃ 窄词（AI项目经理），复用 `expand_search_kws` |

---

## 5. 验收标准（改动后 check 清单）

| 项 | 标准 | 验证方法 |
|---|---|---|
| LLM 调用数 | 同方向 N 个岗，`profile-match` 仅 **1 次** LLM（非 N） | stderr 计数 / 日志 |
| 输出完整性 | 含 `role_fit_score / covered / missing_core / advice / summary` | 读报告 |
| 无回归 | `match-report` 与 `market-report` 输出结构与改动前一致 | 三方各跑一份对比 |
| 降级 | 清空 `ai_api_key` → `profile-match` 仍出 `role_fit_score`（关键词模式） | 配置后重跑 |
| 缓存 | 同简历 + 同方向二次跑 **0 次** LLM（命中缓存） | 日志 |
| 缺简历 | 提示去 `settings.resume_summary` 配置，**不**出现过时 `--resume-file` 文案 | 手动 |
| 空画像 | 方向无 JD → 清晰报错，不崩 | 制造空方向 |
| 文件命名 | 同名覆盖，不 append | 跑两次 |

---

## 6. 成功指标

- **成本**：同方向 LLM 调用 N → 1（降一个数量级）。
- **稳定性**：角色级结论，不受单 JD 抖动。
- **复用率**：100% 复用现有 `analyze_market` / `fetch_jobs_with_jd` / `expand_search_kws`，零新采集依赖（纯读库，符合采集红线）。

---

## 7. 修订记录

- **v1 · 2026-09-17** · 选项 A 落地前 PRD，配套 TRD 待评审
  - 确认选项 A 范围：只新增"简历 ↔ 岗位画像"匹配，不改旧
  - 锚定当前代码（`core/analyze.py` 重构后位置），修正旧规划文档中对已删除 `match_report.py` 的引用
  - 验收清单对齐"改动后 check"诉求

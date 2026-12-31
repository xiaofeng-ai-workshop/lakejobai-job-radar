---
target_doc: 50-solution/resume-profile-match-trd.v1.0.md
category: solution
version: 1.0
status: ⏳ 待拍板
supersedes:
---

> 状态：⏳ 待拍板
> 创建时间：2026-12-30
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。
> 关联扩展：本 TRD 的画像聚合与一次调用角色匹配口径已纳入 [方案 — Web 端核心能力补齐](web-capability-completion.v1.0.md)（含 Web 端点、多简历与投递闸门），按该方案落地；原 CLI 版选项 A 不再单独实施。

> ⚠️ **本文件为「未落地方案」**，仅供 review 与规划参考，**不反映当前已交付能力**。
> 关联文档：[PRD-简历岗位画像匹配.md](../40-requirement/resume-profile-match-prd.v1.0.md)（产品需求与验收清单）
> 本文档含精确代码改动点，落地时按 §6 逐文件对照，改动后按 §8 验收。

# TRD — 简历 vs 岗位画像匹配（选项 A）

> **状态**：待评审 · 2026-09-17
> **选项**：A（只新增，不改现有 `match-report` / `market-report`）

---

## 0. 现状代码锚点（P5 重构后真实位置）

> 旧规划 `llm-analysis-upgrade.md` 仍引用已删除的 `match_report.py` / `cluster.py`，本文档一律锚定当前代码。

| 能力 | 位置 | 说明 |
|---|---|---|
| 画像数据源 | `core/analyze.py:598 analyze_market(limit, kws=None, tech_only=True, since_minutes=None, search_kws=None, direction=None)` | 返回 `(jobs, weak_jobs, noise_jobs, dir_weak_jobs, non_tech_jobs, freq.most_common(), cats)` |
| 画像结构 | `freq.most_common()` = `[(skill_lower, count), ...]`；`cats` = `skill_lower -> 类别` | `jobs` = 已过相关性+方向+软件向过滤的强相关样本（画像基底） |
| 统计辅助 | `_salary_stats(jobs)` (`analyze.py:180`)、`_dist_table(jobs, col, order)` (`analyze.py:204`) | 直接复用出薪资带 / 经验 / 学历分布 |
| 简历来源 | `get_setting("resume_summary")`（`analyze.py:312 _has_resume`） | **非** `--resume-file`（旧文案已失效，落地需修正报错提示） |
| LLM 接入 | `_llm_available()` (236)、`_analyze_llm` (245)、`_keyword_score` (289)、`keyword_gap` (316) | `keyword_gap` 是"简历 vs 全体JD技能"的雏形，可升级为基于画像覆盖率 |
| 报告生成 | `core/report.py:268 build_market_report(...)`、`core/report.py:162 build_report(...)` | 新增报告函数参考其结构 |
| CLI 入口 | `cli/cli.py:378 batch_group()`（Click group），`market-report`(424)/`match-report`(478) 子命令 | `_report_title_and_method`(382) 复用出文件名+采集方法章节 |
| 能力注册 | `core/capabilities.py`（`batch market-report` / `batch match-report` 已注册） | 新增 `profile-match` 同步注册 |

---

## 1. 架构（两层，CQRS 思路）

```
            库(含JD全文, .boss_profile/boss_state.db)
                      │
        ┌─────────────┴───────────────┐
        │ 层1: 岗位画像(聚合, 纯JD)      │  analyze_market → freq/cats/薪资/经验
        │   build_role_profile(direction)│  ← 新增, 本地统计, 不调LLM
        │   产出: 角色级画像(覆盖率加权)  │
        └─────────────┬───────────────┘
                      │ profile (top_skills+prevalence+薪资带+经验)
                      ▼
        ┌─────────────┴───────────────┐
        │ 层2: 简历 ↔ 画像(角色匹配)     │  match_resume_to_profile(resume, profile)
        │   resume ↔ profile           │  ← 新增, 1 次 LLM (非逐JD)
        │   产出: 角色契合度/缺失核心/建议 │
        └─────────────┬───────────────┘
                      ▼
        build_profile_match_report(...)  →  reports/年-月-日-方向（城市）[·软件向].md
```

> **与现有 `match-report` 的关系**：`match-report` = 层2 的"逐 JD 下钻"版（N 次 LLM）；本功能 = 层2 的"角色级"版（1 次 LLM）。两者并存，不动 `match-report`。

---

## 2. 新增函数（`core/analyze.py`）

### 2.1 `build_role_profile(direction, limit=500, tech_only=True, since_minutes=None, search_kws=None) -> dict`
- 内部调 `analyze_market(limit, [direction], tech_only, since_minutes, search_kws, direction)` 拿 `jobs + freq + cats`。
- `n = len(jobs)`；构造画像：
  ```python
  profile = {
      "direction": direction,
      "n_jobs": n,
      "top_skills": [
          {"skill": s, "category": cats.get(s), "count": c, "prevalence": round(c / n, 3)}
          for (s, c) in freq if c >= 2        # 下限去噪
      ][:30],
      "salary_band": _salary_stats(jobs),     # 或 None
      "exp_dist": _dist_table(jobs, "experience", [...]),
      "edu_dist": _dist_table(jobs, "education", [...]),
      "generated_at": datetime.now().isoformat(timespec="seconds"),
  }
  ```
- **纯本地统计，不调 LLM**。无 JD → 抛 `RuntimeError("方向 X 无含JD全文的岗位")`。

### 2.2 `match_resume_to_profile(resume, profile, use_llm=True) -> dict`
- 拼 prompt：简历文本 + `profile.top_skills`（带 `prevalence`）+ `salary_band` + `exp_dist`。
- `use_llm and _llm_available()` → **一次** LLM 调用（**非逐 JD**），输出：
  ```json
  {
    "role_fit_score": 78,
    "decision": "建议投入该方向",
    "covered_skills": ["项目管理", "敏捷"],
    "missing_core_skills": ["RAG", "LangChain"],
    "advice": "补齐 Agent 开发项目经历，强调跨部门协同",
    "summary": "整体契合度较高，技术栈侧需补大模型相关"
  }
  ```
  - `missing_core_skills` = `prevalence >= 0.3` 但简历未覆盖的技能（必备项）。
- 降级（`use_llm=False` 或 `_llm_available()` 为 False）→ 简历文本对 `top_skills` 覆盖率：
  `role_fit_score = 40 + 60 * 覆盖数 / 总数`；`missing_core` 同理。
- **缓存**：key = `sha1(direction + resume[:500] + sample_hash)`；`sample_hash = sha1("\n".join(sorted(job_url_list)))`（与 `llm-analysis-upgrade.md §2.6` 一致，数据未变不重算）。复用 `match_cache.json`（`analyze.py:21`）。

---

## 3. 数据流

```
settings.resume_summary  +  方向(如 "AI项目经理")
        │
        ▼
build_role_profile(direction)
        │  ── analyze_market(...) ── 库(含JD全文)
        ▼
profile = { top_skills+prevalence, salary_band, exp_dist, edu_dist }
        │
        ▼
match_resume_to_profile(resume, profile)   ── 1 次 LLM (缓存命中则 0)
        │
        ▼
build_profile_match_report(profile, match, ...)  →  reports/年-月-日-方向（城市）[·软件向].md
```

---

## 4. 接口契约

**输入命令**（镜像 `market-report` 的 `--search-kw` 语义）：
```bash
lakejob batch profile-match \
  --search-kw "AI项目经理" \     # 单方向隔离; 宽词自动 ⊃ 窄词(复用 expand_search_kws)
  [--city 武汉] \                # 仅用于报告文件名
  [--limit 500] \
  [--include-non-tech] \         # 默认只软件向
  [--only-new --new-since-minutes 60] \
  [--keyword-only] \             # 不调LLM, 零成本降级
  [--out 路径]
```

**输出报告章节**：
```markdown
# 简历-岗位画像匹配 · <方向>（<城市>）[·软件向]

## 采集方法                      (复用 _report_title_and_method)

## 一、岗位画像（方向概况）
- 样本 N 岗；薪资带；经验/学历分布
- TOP 技能（按覆盖率）：技能(覆盖率%) 列表

## 二、你的角色契合度
- role_fit_score / decision
- 已覆盖核心技能
- 缺失核心技能（必备项：覆盖率≥阈值但简历未含）
- 建议 / 总结
```

---

## 5. 缓存策略

- 复用 `match_cache.json`；新增 cache key = `sha1(direction + resume[:500] + sample_hash)`。
- `sample_hash` 同 `llm-analysis-upgrade.md §2.6`：`sha1("\n".join(sorted(job_url_list)))`。
- 命中 → 0 LLM 调用；样本变（增/删岗）→ 自动重算。

---

## 6. 代码改动点（精确，落地逐文件对照）

| 文件 | 改动 | 是否 breaking |
|---|---|---|
| `core/analyze.py` | 新增 `build_role_profile(...)`、`match_resume_to_profile(...)`；新增 profile cache key 函数（或复用 `_cache_key` 改签名） | 否（纯新增） |
| `core/report.py` | 新增 `build_profile_match_report(profile, match, tech_only, ...)`（参考 `build_market_report` 结构，`report.py:268`） | 否（纯新增） |
| `cli/cli.py` | `batch_group`（`cli.py:378`）下新增 `@batch_group.command("profile-match")` + `batch_profile_match_cmd(...)`；复用 `_report_title_and_method`（`cli.py:382`） | 否（纯新增） |
| `core/capabilities.py` | `capabilities` 列表追加 `Command("batch profile-match", "生成简历-岗位画像匹配报告...", "lakejob batch profile-match [--search-kw <方向>] [--keyword-only] ...")`；schema 同步 | 否（纯新增） |
| `docs/10-user-manual/capabilities-guide.v1.0.md` | 能力表补"简历-岗位画像匹配"，标注完善度（⚠️ 规划中，选项 A） | 否（文档） |

**明确不改**：`analyze_match` / `analyze_market` / `build_report` / `build_market_report` 现有行为；DB schema；Web 层（`web/`）。

---

## 7. 降级与边界

| 场景 | 行为 |
|---|---|
| 无 AI Key | `keyword-only` 降级（FR3），仍出 `role_fit_score` |
| 简历缺失 / 过短（<60 字） | 清晰报错，指向 `settings.resume_summary`；**修正旧 `--resume-file` 文案**（现状 `analyze_match:658` 仍提示过时文案，本功能不重复该错误） |
| 方向无 JD | `RuntimeError` 清晰提示，不崩 |
| 样本偏少（n<5） | 画像可用但 `prevalence` 噪声大，报告标注"样本偏少，覆盖率仅供参考" |
| LLM 调用失败 | 降级关键词模式（与 `_analyze_llm` 现有降级一致，`analyze.py:284`） |

---

## 8. 预期效果与验收标准 / 测试计划（对齐 PRD §5）

| 验证项 | 方法 |
|---|---|
| 单测 `build_role_profile` | mock `jobs`，断言 `prevalence = count/n`、薪资带结构、`c>=2` 下限生效 |
| 集成（LLM 次数） | 预备已知方向（如 AI项目经理，库内已有样本），跑 `profile-match`；grep stderr 确认 LLM 调用 **==1** |
| 集成（缓存） | 同简历+同方向二次跑，确认 **0** LLM 调用（命中缓存） |
| 集成（降级） | 清空 `ai_api_key` 后重跑，确认仍出 `role_fit_score`（关键词模式） |
| 回归 | 同环境各跑 `market-report` + `match-report` 一份，结构与改动前一致（git stash 对比或人工 diff） |
| 缺简历 | 清空 `resume_summary` 后跑，确认提示指向 `settings.resume_summary` |

---

## 9. 风险

| 风险 | 缓解 |
|---|---|
| 画像覆盖率被少数雷同 JD 抬高 | `top_skills` 设 `count>=2` 下限；样本偏少时报告标注 |
| LLM 角色拟合不稳定 | 固定 `temperature=0.2`；缓存 key 含 `resume+direction` |
| 与 `cluster.py` 规划重叠 | 明确分工：本功能 = 简历 ↔ **单方向聚合画像**（含简历，轻量）；`cluster.py` = JD 侧**多画像聚类**（纯 JD，重）；不冲突 |
| 用户后续想要 Web 入口 | 本期不做；后续加 `/api/analyze/profile` 复用 `core.analyze` 两函数即可，零重构 |

---

## 10. 与其他规划的关系

- **不替代** `docs/50-solution/llm-analysis-upgrade.v1.0.md`：那是 JD 侧聚类 + 多维匹配 + 求职策略层的大范畴。
- 本功能是该规划"第二阶段 匹配度核算"的**轻量前置版**：先交付"简历 ↔ 方向画像"角色契合，验证价值后，再决定是否做选项 B（逐 JD 下钻）或并入大规划。
- 待评审确认选项 A 后，再落地代码；落地后回填 §8 验收结果到本表。

---

## 11. 修订记录

- **v1 · 2026-09-17** · 选项 A 落地前 TRD，配套 PRD 待评审
  - 锚定 P5 重构后真实代码位置（修正旧规划对已删除 `match_report.py` 的引用）
  - 两层架构 + 精确代码改动点（`core/analyze.py` / `core/report.py` / `cli/cli.py` / `core/capabilities.py`）
  - 缓存策略复用 `match_cache.json` + `sample_hash` 约定

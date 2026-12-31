---
target_doc: 60-task/web-capability-completion-tasks.v1.0.md
category: task
version: 1.0
status: ✅ 已生效
supersedes:
---

# 任务清单 — Web 端核心能力补齐

> 状态：✅ 已生效
> 创建时间：2026-12-30
> 更新时间：2026-12-31（T0–T8 全部落地并验收通过）
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。
> 关联方案：[方案 — Web 端核心能力补齐](../50-solution/web-capability-completion.v1.0.md)
> 术语：`L1/L2/L3`、`ATS`、`quality_delta`、`force_refresh` 等定义见 [术语表](../glossary.md)

## 任务表（唯一真相源）

| 编号 | 内容 | 完成标准 | 验证标准 |
|------|------|----------|----------|
| T0 | 数据库与设置底座：新增 `resumes` / `target_roles` / `role_profiles` 三表（主键统一 `target_role_id`，`target_roles` 含 `collect_frequency` / `collect_time` / `eval_cycle`），`applications` 扩 `match_score` / `match_breakdown_json` / `match_at` / `resume_id` / `force_applied` / `force_reason` / `target_role_id` / `collected_at`，`settings` 增 `apply_threshold=80`、`eval_cycle_default=weekly`、`collect_frequency_default=daily`、`collect_time_default=09:00`、`force_apply_enabled=true` | 启动旧库自动兼容迁移，不重建原数据；读写 helper 与单测齐备 | 用匿名样例库跑迁移前后对比，`applications` 原有记录数不变；`pytest -q` 通过 |
| T1 | 多简历版本与附件上传：附件白名单（PDF/DOCX/TXT）与大小限制、本地存储 `.boss_profile/resumes/`、纯文本解析、`text_hash`、`quality_score` / `parent_resume_id` / `source_kind`、版本增删改查、设默认通用简历、`GET /api/resumes/stats` 四项统计（口径见方案 §3.1） | 上传附件能解析纯文本并建版本；解析失败明确报错；附件目录进 `.gitignore` | 上传匿名样例 PDF/DOCX/TXT 各一份，断言解析文本非空与 `text_hash` 一致；非法扩展名被拒绝；统计四项与方案 §3.1 口径及库内样例一致 |
| T2 | 通用优化与定向优化：三页签 + 三步引导 + 空态占位；通用模式单栏「简历文本 + 附件」输出 L1 质量评分报告、ATS 兼容、逐句改写、成果量化；定向模式双栏「简历内容 ↔ 职位要求」两侧均可文本+附件（JD 附件走 `POST /api/jd/upload`），L2 由服务端按四维固定权重（30/30/25/15）加权合成，输出四维明细（关键词/相关经历/必备技能/优先条件的命中、缺口、建议）；「另存为新版本」按父子版本计算 `quality_delta` 并绑定目标 | 两种模式均输出结构化结果；另存新版本自动绑定目标并保留旧版本 | 对固定匿名样例请求两模式，断言 L1/L2 与四维字段完整且 L2 等于加权和；职位侧附件与手工 JD 均可参与打分；`force_refresh` 命中/失效缓存行为正确 |
| T3 | 岗位画像快照：复用 `analyze_market` 聚合强相关 JD，生成 `role_profiles`（按 `target_role_id` 关联，含 TOP 技能+覆盖率、薪资带、经验/学历、样本数、周期标签、简历契合度 L3 `fit_score`） | 同一目标可生成多份快照；样本偏少有标注；契合度缓存 key 含样本哈希 | 用只读样例库生成两份快照，断言 `prevalence=count/n` 与 `count>=2` 去噪生效；同简历同样本二次生成 0 次大模型调用 |
| T4 | 单 JD 匹配入库与复评：按绑定简历版本算 `match_score` 与 `match_breakdown_json` 落库；简历版本或 JD 文本变化自动失效旧缓存；提供目标级复评入口 | 新简历版本保存后分自动刷新；缓存 key 含 `resume_id`、`text_hash(resume)` 与 `text_hash(jd)` | 切换两份简历版本分别复评，断言分数随版本变化且缓存不串味；四维明细结构与输入一致 |
| T5 | 服务端投递闸门：`/api/jobs/apply` 与 `apply-batch` 前置门槛校验；低于门槛返回差距与优化入口；`force=true` 需原因并写 `force_applied=1`；`force_apply_enabled=false` 时前端隐藏按钮且服务端返回 403 | 批量投递与手动单投均无法绕过闸门；强制投递可追溯 | 构造低于/高于门槛的岗位各一条，断言低分被拒、`force=true` 成功且留痕；关闭开关后 `force=true` 被拒；批量投递返回达标/跳过计数 |
| T6 | 多目标岗位与定时采集：目标 CRUD、简历绑定、进程内串行调度器、采集频率四档（每日/每周/每两周/每月，可指定时刻，默认每日 09:00）、浏览器会话锁与登录态检查、手动单次采集入口；**显式启用目标 = 周期采集授权，忙时跳过本轮、停机不补跑、采集后只打分入队不自动投递** | 到期目标串行执行；忙时跳过不抢占；采集结果带 `target_role_id` 与 `collected_at` | 用 mock 调度器与 sessions 验证到期触发、忙时跳过与频率四档持久化；**不主动触发真实 BOSS 采集**，手工验证由项目所有者在明确命令下执行 |
| T7 | 周期评估与变化报告：五档周期（每周/每两周/每月/每季度/每年，默认每周）配置、到期生成快照、与上一份差异对比、周期报告导出 | 五档均可配置且独立按目标生效；差异含新增/消失技能、覆盖率变化、薪资带迁移 | 构造两份样例快照，断言差异对比输出结构化结果；五档配置持久化与默认值正确 |
| T8 | 页面联调与回归：侧栏四项新导航、简历管理「通用优化 / 定向优化 / 我的简历」三页签与双栏、目标岗位页（含「存为目标岗位」配置弹窗与频率档位）、岗位列表页「匹配分 + 绑定简历」两列、搜索页匹配分徽章与四维明细与批量文案、岗位画像页、周期报告页、设置页门槛与周期与强制投递开关；同步更新 `core/capabilities.py` 与 `docs/30-spec/capability-matrix.v1.0.md`（ADR-0002 单一真相源）；原型改动引导浮层仅作演示层不落地 | 页面元素与方案 §5 及已确认原型一致；无控制台报错；能力对比页体现本批增量；既有文档同步 | 浏览器打开各页面冒烟（不触发真实采集）；`pytest -q`、`LAKEJOB_WEB_TESTS=1 pytest -s tests/test_web_api.py`、`ruff check web/`、`python scripts/check-docs.py --root . --docs docs` 全绿 |

## 验收方式

1. 逐条按「验证标准」执行并留存输出（测试命令结果、接口返回、页面冒烟记录）。
2. 全库文档门禁 `python scripts/check-docs.py --root . --docs docs` 的 FAIL 须为 0。
3. 对照方案 §9「预期效果」逐场景复核；全部通过后，将本任务清单与方案状态由 `⏳ 待拍板` 翻为 `✅ 已生效`。
4. 采集红线：T6 及所有涉及真实岗位采集的验证，须由项目所有者显式下令后执行，不得在自动测试中触发；用户显式启用目标岗位即视为对该目标授予周期采集授权，停用即撤回。

## 验收记录（2026-12-31）

| 项 | 证据 |
|---|---|
| 单元 + 接口测试 | `pytest -q` → 71 passed, 6 skipped（新增 `tests/test_web_v2_backend.py` 13 例 + `tests/test_web_v2_api.py` 7 例 + 复盘修复 `tests/test_web_v2_fixes.py` 6 例） |
| 静态检查 | `ruff check web/` → All checks passed（`core/analyze.py`、`core/report.py` 为既有历史告警，未在本批改动范围内） |
| 页面冒烟 | 无头 Firefox 隔离实例（临时库 `.tmp/smoke_profile`，不触碰真实数据、不触发真实采集）：48/48 项通过，无控制台报错；覆盖侧栏 4 项新导航、简历三页签与下拉带入、目标岗位卡片与编辑/清空覆盖、画像/报告页、设置门槛与强制投递开关读写、匹配徽章/四维明细/闸门弹窗、强制投递按钮随开关显隐 |
| 复盘修复复验 | 无头 Firefox 隔离实例（临时库，不触发真实采集）：25/25 项通过、无控制台报错；覆盖简历管理横幅/步骤条/字数、我的简历搜索+五筛选+匹配分列+查看/导出、岗位列表评估与补全JD并评估、批量按钮达标/低分文案、设置页留痕入口 |
| 文档门禁 | `python scripts/check-docs.py --root . --docs docs` → FAIL 0 |
| 能力矩阵 | `core/capabilities.py` 能力 12 → 16（新增 `resume_studio` / `profile_eval` / `apply_gate` / `target_roles`），`capability-matrix.v1.0.md` 由注册表重生成；`capabilities` 相关单测同步 |
| 采集红线 | 验证过程未触发任何真实 BOSS 采集；定时采集仅由显式启用的目标授权，手工验证由项目所有者另行下令执行 |

## 复盘修复记录（2026-12-31）

> 背景：初版验收后复盘发现 2 个 blocking 断点与 3 个 important/缩水项；均已修复并复验。

| 缺陷 | 根因 | 修复 | 证据 |
|---|---|---|---|
| 翻页扫描投递绕过投递闸门（blocking） | `/api/jobs/scan-and-apply` 直通 `automation.scan_and_apply_all_pages`，未经 `web/gate.py` | 路由注入 `gate` 与 `on_scanned` 回调：每页卡片先入库，逐条过 `verify_apply_gate`（未评估/低分不投）；自动化层新增两个可选参数（默认不传保持兼容）；结果返回 `total_blocked` 与 `blocked` 明细，前端展示拦截数 | `tests/test_web_v2_fixes.py::test_scan_and_apply_route_uses_gate` |
| JD 正文断链，L2 打分与画像无输入（blocking） | 搜索/采集只落卡片信息，`description` 为空；`/api/jobs/fetch-details` 前端无入口；`analyze_market` 只取含 JD 岗位 | 采集入库后先补 JD（单次上限 15 条）再打分；前端「评估匹配分」遇缺 JD 自动补抓详情再评；岗位列表新增「评估/复评」与「补全JD并评估」按钮；`collect_target` 返回 `jd_filled` | `test_collect_target_fills_jd_then_scores`、冒烟 25/25 |
| 画像未按城市聚合（important） | `analyze_market` 无城市参数，`build_snapshot` 只传关键词 | `analyze_market` 新增 `city` 参数（空/「全国」不过滤；过滤后无样本抛出明确错误）；`build_snapshot` 传入目标城市 | `test_analyze_market_filters_by_city`、`test_build_snapshot_passes_city` |
| 登录失效无感知，空转消耗采集窗口（important） | `collect_target` 只判浏览器是否就绪/忙，不读 `last_search_issue` | 识别登录失效/安全验证/验证码/频繁/限流关键词时暂停该目标（`collect_enabled=0`）并返回 `login_required`；手动采集路由返回 400 提示重新登录并重新启用 | `test_collect_target_pauses_on_login_issue` |
| 页面缩水（方案 §5） | 落地时未做全 | 我的简历加搜索框、五个筛选标签、匹配分列（该简历最高 L2 分）、查看弹窗、导出；简历管理加能力横幅、三步步骤条、字数上限提示；搜索页批量按钮文案按达标/低分/未评估计数；设置页加留痕查看入口 | 隔离冒烟 25/25 项、截图 |

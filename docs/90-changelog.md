---
target_doc: 90-changelog.md
category: meta
version: 1.0
status: ✅ 已生效
supersedes:
---

# 更新日志

> 状态：✅ 已生效
> 创建时间：2026-09-11
> 更新时间：2026-12-31
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。


> 合并来源：`CHANGELOG.md`（版本发布日志 v4.0–v4.2）
> 　　　+ `CHANGES.md`（fork 优化变更 7 节：去重/翻页/公司信息/HR活跃/UI/CLI/DB）
> §5.4 文档归树合并（2026-09-11）

---

## 2026-12-31 — 岗位关闭检测：详情页状态识别 + 投递前拦截（方案 3）+ 限额回访（方案 2）

### 实测（登录态，10 个 3 个月前采集的老岗位）

- 在线岗位：`.job-banner .job-primary .info-primary .job-status > span` 文本 = 「招聘中」
- 已关闭岗位：同位置文本 = 「职位已关闭」（JD 正文 / 技能标签 / HR 仍在页面里，不能靠正文是否为空判断）
- 链接失效：HTTP 404 + title「您访问的页面不存在-BOSS直聘」；10 条样本 = 4 条已关闭、3 条 404、2 条在线、1 条导航中断

### 改动

- `core/job_status.py`（新增）：`parse_job_status(状态文本, http_status, title)` → `active` / `closed` / `gone` / `''`
- `boss_state.py`：`applications` 增列 `job_status` / `status_checked_at` / `closed_at`（兼容迁移）；`set_job_status`（首次关闭记 `closed_at`，恢复在招清空）；`list_jobs_for_status_recheck`（未关闭 + 投递相关状态 + 从未查或超 3 天未查，最久未查优先）
- `boss_firefox.py`：`_JOB_STATUS_JS` + `detect_job_status`；`fetch_detail` 返回 `job_status`，并识别跳 `/web/user/` 为 `login_required`（直接返回，不解析登录页）
- 方案 3（投递前校验）：`boss_automation.apply_to_job` 打开详情页后读状态，`closed`/`gone` 返回 `{success: false, closed: true, job_status, message}` 并落库，不找按钮不点击；`active` 顺带刷新；`web/routers/apply.py` 单投把 `closed` 转 HTTP 409 `{code: job_closed, message, job_status}`
- 方案 2（回访核实）：`web/target_jobs.recheck_job_status` 每批 ≤10、每日上限 30、非手动至少间隔 1 小时（day/count/at 记 settings）；手动路由 `POST /api/jobs/recheck-status`（只跳过间隔、每日上限仍生效）；`web/scheduler.py` 每轮 tick 末尾调用（无待回访岗位零开销，无结果不追加）
- 状态顺带回写：`/api/jobs/fetch-details` 与 `collect_target` 补 JD 时写 `job_status`（无正文也写，覆盖 404 岗位）；`_search_job_payload` 透出 `job_status` / `status_checked_at` / `closed_at`
- 前端 `dashboard.html`：搜索卡片与投递记录页显示「已关闭 / 链接失效」灰标；已关闭岗位不显示投递/评估按钮、不计入「一键投递」；投递被 `job_closed` 拦截时卡片即时标灰；投递记录页加「检测岗位状态」按钮

### 验证

- 新增 `tests/test_job_status.py` 8 例；`tests/test_jd_split.py` 增加 `.job-status` 选择器守护；全量 `pytest -q` 110 passed / 6 skipped；`ruff check` 改动文件全过；`dashboard.html` 保持 LF
- 隔离端到端（副本库 + 复制 profile 独立启动）：回访 5 条 → 在招 3、已关闭 1、链接失效 1，写库 `job_status` / `closed_at` 正确，计数器 5/30
- 方案 3 实机对已关闭岗位调 `apply_to_job`：页面弹出「账号异常」安全提示，被 `check_page_safety` 拦下未投递（`closed` 分支由单测覆盖；已停止继续访问）
- 未改真实库、未真实投递

---

## 2026-12-31 — 画像技能增强：词典 195→414 词、别名归一、平台标签去噪、覆盖度分档与分组、样本提示

### 改动

- **词典扩容**（`core/analyze.py` `SKILL_MAP_V2`）：9 类 195 → 414 词，补 AI 应用/大模型工具链/数据/云原生/测试/产品/行业词
- **别名归一**（`SKILL_ALIASES` + `normalize_skill`）：K8s→Kubernetes、Golang→Go、llm/大语言模型→大模型、智能体→Agent、提示词→Prompt、SpringCloud→Spring Cloud 等，同概念只计一次；词频键改为规范写法（`PMP` 不再显示成 `pmp`）
- **平台标签去噪**（`is_skill_tag`）：剔除福利/办公方式/硬性条件类标签（五险一金、双休、接受居家办公、驾驶证、无销售性质、直播不多于4小时、计算机相关专业…）；词典外的真实需求标签照常计数（类别「招聘标签」）；只影响统计、不改库里 `jd_keywords`
- **覆盖度分档 + 分组**（`core/profile.py`、`web/static/dashboard.html`）：技能带 `tier`（≥50% 必备 / ≥25% 常见 / 其余加分），`TOP_SKILLS` 20→24，报告与页面按类别分组（词典顺序、招聘标签殿后）
- **样本提示**（`sample_hint`）：<20 条写「不构成结论」，20–199 条写「建议达到 200 条以上时再下结论」，≥200 条不提示；前端徽标同步
- **文档**：技术梳理文档 §1.1 / §1.2（新增第 19 项）/ §5 流程图与 L3 输入示例、报告示例 / §7 / §8（词典召回、样本量、经验分布失真）/ §9；方案文档流程 C 与 §5.6

### 验证

- `tests/test_profile_skills.py` 新增 9 例；全量 `pytest -q` 101 passed / 6 skipped；`ruff check web/` 全过
- 真实库只读重跑目标「项目经理，软件，AI（武汉）」：样本 50 条，技能从 20 项平铺改为 5 组（项目管理/大模型/部署/商务/软技能/招聘标签），分档如 项目管理 70% 必备、PMP 34% 常见、大模型 22% 加分；报告标注「样本 50 条，建议达到 200 条以上时再下结论」
- 未做采集、未写真实库

---

## 2026-12-31 — 详情页 DOM 实机核对：选择器与 HR 抽取按真实页面修正

### 改动

- **实机核对**：登录态复制 profile 离线打开真实详情页（临时目录，不干扰 Web 控制台的浏览器），确认结构：`h3 职位描述` → `ul.job-keyword-list li`（技能标签）→ `div.job-sec-text`（JD 正文）→ `.job-boss-info`（`h2.name` 姓名 + `span.boss-active-time` 活跃 + `.boss-info-attr` = `公司名 · 头衔`）；公司介绍区也带 `.job-sec-text`（且有 `fold-text`）
- **`_JD_BLOCK_JS`**：正文选择器加「排除 `.job-detail-company` / `.fold-text`」；标签候选去掉 `.job-tags`（福利标签：员工旅游/带薪年假等，不能当技能标签）；保留 `.job-keyword-list li` 等
- **`_HR_INFO_JS`（新增类常量）**：HR 抽取从行扫描改为 `.job-boss-info` 区块优先（`h2.name` 只取文本节点、`.boss-info-attr` 按 `·` 切出头衔），旧页面行扫描仅作兜底（要求整行精确匹配，不再 `in` 匹配把含 HR 的正文行当标题）；修复「`.boss-info-attr` 长度 ≤15 时把 `公司名 · hr` 当姓名」的错位
- **正文标题口径**：`clean_jd_text` / `extract_jd_from_lines` 只丢与页面区块名重复的「职位描述」行；「岗位职责：」「任职要求：」等小节标题保留（`_PAGE_TITLE_HEADINGS` 与旧数据标签判定用的 `_HEADING_ONLY` 分开）
- **行兜底去标签**：选择器失效走行规则时，正文按标签集合剔除夹在「职位描述」与「岗位职责：」之间的标签整行
- **文档**：技术梳理文档 §1.2 第 3/4 行、§2.3 规则与示例、新增 §2.6 实机核对记录（含端到端结果表）、§7 改动表、§8 缺口表、§9 验收数字；方案文档 JD 拆分口径补选择器已核对

### 验证

- 真实详情页端到端 `fetch_detail`：`jd_text` 345 字（以「岗位职责：」开头、含「任职要求：」，无标签行/HR 行/活跃状态/公司介绍/竞争力分析/安全提示），`jd_keywords` = 页面 4 个标签，`hr_name` / `hr_title=hr` / `hr_active_label=刚刚活跃`（天数 0）
- 离线用实机保存的 HTML 复验选择器：`.job-sec-text` 命中 2 个（正文 + 公司介绍 fold-text，已排除）；`.job-keyword-list li` 命中 4 个
- `tests/test_jd_split.py` 新增 2 例（行兜底去标签行、真实 DOM 类名守护）→ 13 例；全量 `pytest -q` 92 passed / 6 skipped；文档门禁 FAIL 0

---

## 2026-12-31 — 旧数据回洗：旧 JD 清尾 + 补 `jd_keywords`

### 改动

- **回洗函数**：`core/jd_text.py` 新增 `clean_legacy_jd`（旧 `description` 按「头部标签行 + 正文 + 尾部 HR/猎头残留」拆分）：`_strip_legacy_tail` 从末尾「·」/活跃状态/资质行向左裁掉 `姓名 / 刚刚活跃 / 公司 / · / 职位`、猎头 `认证资质 / 人力资源服务许可证 / 姓名 / 公司 / · / 猎头顾问`、`在线` 尾与拆行姓名；`_looks_like_tag` 剥离头部标签（拒绝带虚词/标点/编号/标题的短句）；关键词标签优先、无标签时词典兜底；整条只有标签无正文时保留原 `description`
- **清洗规则修正**：`clean_jd_text` 起点定位只认头部 ≤ 6 行内且上方无正文长行的短标题（修复正文中段出现「职位要求：」把前文截掉的丢字）；标题集合补 `工作职责` 等，停词补 `认证资质` / `人力资源服务许可证` / `劳务派遣经营许可证`，`_compact` 加 NFKC 归一以匹配页面康熙部首替代表记
- **回洗脚本**：新增 `scripts/clean-legacy-jd.py`（默认预览；`--apply` 写库前用 SQLite backup API 备份为 `<db>.bak-<YYYYmmdd-HHMMSS>.db`；已有 `jd_keywords` 默认跳过保证幂等；`--force` 重跑；只改 `description` 与 `jd_keywords` 两列，不动打分/简历/缓存）
- **真实库执行**：`.boss_profile/boss_state.db` 有正文的旧岗位 353 条全部处理；`description` 改写 352 条、`jd_keywords` 写入 350 条（3 条正文过短且无词典命中，1 条仅标签无正文保留原 `description`）；正文尾部残留 0；重复执行变更 0
- **文档**：技术梳理文档 §1.2 增第 18 项「旧数据回洗」、§2.3 规则更新、新增 §2.5 回洗口径与执行结果、方案文档 JD 拆分口径与 changelog 同步

### 验证

- `tests/test_jd_legacy_clean.py` 新增 8 例；`tests/test_jd_split.py` 11 例未回退
- 真实库回洗后抽检：`356` / `7` / `340` / `343` 正文无 HR 尾、关键词为 JSON 数组；全库无「刚刚活跃 / · / 认证资质 / 猎头顾问」残留
- 备份：`.boss_profile/boss_state.bak-20261231-134835.db`（回洗前快照，回滚可直接用该文件替换）

---

## 2026-12-31 — JD 正文/技能标签拆分入库 + 四场景技术梳理文档

### 改动

- **JD 拆分（新抓生效）**：新增 `core/jd_text.py`（`clean_jd_text` 停词清洗、`extract_jd_from_lines` 行兜底、`normalize_keywords` / `fallback_keywords` / `finalize_keywords` / `parse_keywords` / `keywords_json`）；`boss_firefox.fetch_detail` 改为「区块选择器优先（`_JD_BLOCK_JS`）+ 行规则兜底」，返回 `jd_text` 与 `jd_keywords`，`description` 只存清洗后的正文；停词由 4 个扩到 23 个（公司介绍/工作地址/相似职位/招聘者等尾部区块）
- **落库**：`applications` 增列 `jd_keywords TEXT DEFAULT ''`（兼容迁移，JSON 数组文本）；`add_application` / `update_application_from_job` 支持列表转 JSON、空值不覆盖旧值；采集补 JD（`web/target_jobs.py`）与补 JD 路由（`web/routers/jobs.py`）同步回写
- **消费**：`core/matcher.py` 新增 `jd_hash(正文, 技能标签)`，`compute_match_breakdown` 有标签时在提示词加「技能标签」一行；L2 缓存 key 改用 `jd_hash`（标签变化即失效），`web/target_jobs.py` 与 `web/routers/resumes.py` 同步；`core/analyze.analyze_market` 技能词频并入 `jd_keywords`（同岗位去重；词典外标签归「招聘标签」类）
- **文档**：新增 `docs/30-spec/jd-split-and-scenario-tech-route.v1.0.md`（技术清单：是否用分词、各技术用在哪/何时触发/代码位置；JD 拆分规则与示例；四场景 Mermaid 技术路线 + LLM 输入示例 + 不发送内容；已知缺口与验收判据）；方案文档补 JD 拆分口径与交叉链接

### 验证

- `pytest -q` → 82 passed, 6 skipped（新增 `tests/test_jd_split.py` 11 例：清洗/停词、关键词归一与兜底、假页面 fetch_detail、库迁移与不覆盖、L2 提示词与缓存键、画像词频合并）
- `ruff check core/jd_text.py core/matcher.py web/target_jobs.py web/routers/resumes.py web/routers/jobs.py tests/test_jd_split.py` 全过（`core/analyze.py` 4 条、`boss_state.py` 既有历史告警未动）
- `scripts/check-docs.py` FAIL 0 项
- 历史数据口径：只对新抓/补抓生效，旧岗位不回洗；真实详情页 DOM 类名待授权实机核对（取不到时自动退回行规则 + 词典兜底）

---

## 2026-12-31 — 复盘修复：封堵闸门绕过、打通 JD→打分/画像链路、补齐页面缩水

### 改动

- **闸门覆盖翻页投递**：`boss_automation.scan_and_apply_all_pages` 新增 `gate` / `on_scanned` 回调参数（默认不传保持兼容）；`POST /api/jobs/scan-and-apply` 注入入库回调与 `verify_apply_gate` 校验，被拦截计入 `total_blocked` 并回传 `blocked` 明细；前端「翻5页」结果条展示拦截数
- **JD 链路打通**：`collect_target` 入库后对空 JD 岗位先补抓详情（上限 15 条）再打分，返回 `jd_filled`；前端「评估匹配分」遇缺 JD 自动调 `/api/jobs/fetch-details` 再重评；岗位列表新增「评估/复评」与「补全JD并评估」（补 JD + `score-batch`）按钮
- **画像按城市聚合**：`analyze_market` 新增 `city` 参数（空/「全国」不过滤；过滤后无样本抛明确错误）；`build_snapshot` 传入目标城市
- **登录失效暂停**：`collect_target` 识别 `last_search_issue` 的登录/安全验证/限流关键词后暂停该目标（`collect_enabled=0`）并返回 `login_required`，手动采集返回 400 提示重登
- **页面缩水补齐**：我的简历加搜索框、五个筛选标签、匹配分列（该简历评估过的岗位最高 L2 分，`GET /api/resumes` 新增 `best_match_score`）、查看弹窗与导出（新增 `GET /api/resumes/{id}` 与 `/download`）；简历管理加能力横幅、三步步骤条、字数上限提示；搜索页批量按钮文案改为「仅投达标 N 条，低分 M 条」；设置页加留痕查看入口
- 方案流程 B 与 PRD 验收口径对齐实现（采集先补 JD 再打分；闸门覆盖 `scan-and-apply`）

### 验证

- `pytest -q` → 71 passed, 6 skipped（新增 `tests/test_web_v2_fixes.py` 6 例：闸门覆盖、补 JD 打分、城市过滤、登录暂停、简历详情/下载/最高分）
- 隔离实例无头 Firefox 冒烟 25/25 项通过、无控制台报错；原型重建后 49/49 通过
- `ruff check web/` All checks passed（`core/analyze.py` 4 条为既有历史告警）；`check-docs.py` FAIL 0 项

---

## 2026-12-31 — 原型改为以落地页为底本（真实页面脚本 + 演示数据垫片）

### 改动

- `.tmp/prototype/`（不入库）：`build_prototype.py` 重写，底本由手写演示标记改为已落地的 `web/static/dashboard.html`，原样保留真实 DOM 与脚本；新增 `proto_mock.js` 拦截 `/api/*` 与 WebSocket 返回演示数据（写操作只改内存演示库），`proto_overlay.js` 提供工具条、改动清单、标签/说明与引导浮层
- 改动清单与 12 步引导按落地实际重写，底部列出 2 条「设计稿 → 落地差异」（一键投递文案未改、设置页简历摘要未做入口）；能力对比内嵌 `core/capabilities.py` 实时派生的 16 条能力
- 联调修复 2 个页面显示缺陷：`我的简历` 三项统计卡由 `setVal`（对 `div` 无效）改为写 `textContent`；搜索页岗位卡片在简历名称缓存未加载时补拉一次并重绘，避免显示 `#id`

### 验证

- 原型无头 Firefox 冒烟 49/49 项通过、无控制台报错（隔离演示数据，未触发真实采集）；`pytest -q` → 65 passed, 6 skipped；`ruff check web/` 全过；`check-docs.py` FAIL 0 项

---

## 2026-12-31 — Web 端核心能力补齐落地（简历资产 · 匹配闸门 · 目标岗位周期采集 · 画像与周期报告）

### 改动

- 数据层 `boss_state.py`：新增 `resumes` / `target_roles` / `role_profiles` 三表，`applications` 扩匹配分/四维明细/绑定简历/强制投递/采集时间列（旧库自动兼容迁移）；默认设置增投递门槛 80、采集频率每日 09:00、评估周期每周、强制投递开关
- 新增 `core/resume_files.py`（附件白名单 PDF/DOCX/TXT 与解析）、`core/matcher.py`（L1 简历质量分 / L2 单 JD 四维加权匹配 / L3 方向契合度，内容哈希缓存）、`core/profile.py`（画像快照与相邻差异对比）、`core/scheduler.py`（三态窗口调度纯函数，宽限期 60 分钟 = 停机不补跑）
- 新增 `web/target_jobs.py`（采集入库后只打分不投递、复评与画像评估）、`web/scheduler.py`（进程内串行调度，忙时跳过本轮）、`web/gate.py`（服务端投递闸门：未评估/低于门槛拦截、强制投递需原因且受开关约束并留痕）
- 路由：新增 `web/routers/resumes.py` / `targets.py` / `profiles.py`；`apply.py` 单投与批量投递接入闸门；`jobs.py` 搜索结果补匹配分与四维明细字段；`settings.py` 暴露 V2 设置项
- 页面 `web/static/dashboard.html`：侧栏新增简历管理 / 目标岗位 / 岗位画像 / 周期报告；简历管理三页签（通用优化 / 定向优化 / 我的简历）与双栏；目标岗位页（含「存为目标岗位」与编辑/启停/立即采集一次/复评/生成快照/周期报告）；岗位搜索页匹配分徽章、四维明细与低分「定向优化 / 强制投递」；岗位列表增「匹配分 + 绑定简历」两列与强制投递留痕标记；岗位画像页与周期报告页（导出 Markdown）；设置页「投递策略与周期评估」区块；强制投递按钮随开关隐藏
- 能力注册表 `core/capabilities.py` 由 12 条增至 16 条（新增 `resume_studio` / `profile_eval` / `apply_gate` / `target_roles`），`docs/30-spec/capability-matrix.v1.0.md` 按注册表重生成，能力对比页体现本批增量
- PRD / 方案 / 任务清单 T0–T8 状态翻为 ✅ 已生效；`docs/60-task/web-capability-completion-tasks.v1.0.md` 追加验收记录

### 验证

- `pytest -q` → 65 passed, 6 skipped；`ruff check web/` 全过；`python scripts/check-docs.py --root . --docs docs` FAIL 0
- 隔离实例（临时库 + 无头 Firefox）页面冒烟 48/48 项通过、无控制台报错；未触碰真实数据、未触发真实采集

---

## 2026-12-30 — 按评审清单补齐方案、任务表与原型改动引导浮层

### 改动

- PRD / 方案 / 任务表补齐评审缺口：采集授权与忙时跳过（停机不补跑）、采集后只打分入队不自动投递、目标主键统一 `target_role_id`、L2 四维加权合成（30/30/25/15）、四项统计与采集频率档位、JD 附件独立端点、强制投递开关关闭行为、能力矩阵同步
- 方案新增 §5.4 岗位列表页并顺延后续小节；任务表 T0–T8 同步口径，`docs/glossary.md` 补 `L1/L2/L3`、`ATS`、`quality_delta`、`force_refresh`、`target_role_id` 等词条；愿景测试数改为不固化数值
- 原型基于现有 `dashboard.html` 重生成：导航/清单顺序与方案一致、岗位列表补「绑定简历」列、统计卡口径自洽、新增「存为目标岗位」配置弹窗与频率档位，并加**改动引导浮层**（自动切页、高亮元素、逐项说明改动与原因，仅原型演示层不落地）

### 验证

- 文档门禁 FAIL 0 项；原型导航与页面、改动清单与引导步骤一一对应；脚本语法通过；未改实现代码、未触发真实采集

---

## 2026-12-30 — 建立产品愿景并按现有页面重做带改动标注的原型

### 改动

- 新增 `20-design/product-vision.v1.0.md`：明确本产品「个人账号岗位雷达 + 投递决策闭环」定位，从「能投」升级到「投得准 / 简历资产化 / 市场可观测」，定义目标指标、产品原则、V1–V4 路线与明确不做清单（不照搬通用简历站功能）
- PRD 与方案补关联愿景；方案 §5 明确「在现有 `dashboard.html` 上做增量扩展，沿用现有深色主题、侧栏与组件样式」，参考界面只借鉴信息组织与度量口径
- 原型重做：以真实 `dashboard.html` 为底本保留 6 项原导航与全部原页面，新增 4 项导航与 4 个页面，在现有页面上逐处标注「新增 / 改动 / 沿用」，顶部工具条可切换标注显隐并查看 12 项改动清单

### 验证

- 文档门禁 FAIL 0 项；原型 10 个导航项与 10 个 tab 一一对应、改动清单 12 条、无真实 API 调用、脚本语法通过
- 本批仅文档与原型，未改实现代码、未触发真实采集

---

## 2026-12-30 — 借鉴参考界面完善匹配模型与页面原型（方案补充，版本不动）

### 改动

- `40-requirement/web-capability-completion-prd.v1.0.md`、`50-solution/web-capability-completion.v1.0.md`、`60-task/web-capability-completion-tasks.v1.0.md` 就地补充：三层评分（L1 简历质量分 / L2 单 JD 匹配分 / L3 方向画像契合分）、四维匹配明细（岗位关键词 / 相关经历 / 必备技能 / 优先条件）、定向优化双向文本+附件输入、通用/定向/我的简历三页签与统计看板口径
- 方案新增 §3.1 匹配模型；数据模型补 `quality_score` / `parent_resume_id` / `source_kind` / `match_breakdown_json` / `jd_text` / `jd_file_path`；接口补 `GET /api/resumes/stats` 与 `optimize` 双模式参数
- 追加可交互高保真原型（`.tmp/prototype/web-capability-prototype.html`，不入库），覆盖三页签、目标岗位、搜索闸门、画像与周期报告

### 验证

- 文档门禁 FAIL 0 项、页面脚本语法通过；本批仅文档与原型，未改实现代码、未触发真实采集

---

## 2026-12-30 — Web 端核心能力补齐方案与任务清单落盘（⏳ 待拍板）

### 改动

- 新增 `40-requirement/web-capability-completion-prd.v1.0.md`：Web 端能力补齐总 PRD，固化已拍板决策（单 JD 分做投递闸门 + 画像分做方向选型、默认 80 分、多简历版本 + 每目标上传附件简历、Web 进程内定时采集、默认每周且五档可配置）、FR1–FR7 与验收口径
- 新增 `50-solution/web-capability-completion.v1.0.md`：细致方案，含三层架构、端到端流程 A/B/C、岗位状态机、逐页界面体现、数据模型、接口契约、附件隐私边界、预期效果与风险缓解
- 新增 `60-task/web-capability-completion-tasks.v1.0.md`：T0–T8 任务清单（内容 / 完成标准 / 验证标准三列），明确采集红线与验收方式
- 既有 `40-requirement/resume-profile-match-prd.v1.0.md` 与 `50-solution/resume-profile-match-trd.v1.0.md` 补充关联说明，指向新总方案；两份仍为 ⏳ 待拍板，原 CLI 版选项 A 不再单独实施

### 验证

- 文档门禁 `python scripts/check-docs.py --root . --docs docs`：FAIL 0 项，看板已刷新
- 本批仅文档，未改动实现代码、未触发真实采集

---

## 2026-12-30 — 启动脚本优先 venv 与诊断补齐浏览器二进制及登录态真校验

### 改动

- `start.bat`：优先使用项目 `.venv\Scripts\python.exe`（存在即用），统一通过所选解释器执行依赖检查、安装与服务启动；新增 Playwright Firefox 二进制检测，缺失时给出 `python -m playwright install firefox` 提示并退出，不自动下载
- 新增 `core/browser_check.py`：由当前解释器所装 Playwright 的 `browsers.json` 派生期望 Firefox revision 并检查本地二进制，供 `start.bat` 与 `/api/doctor` 共用，避免解释器版本分裂误判
- `/api/doctor`：改异步端点，新增 `browser_binary`（期望 revision 与安装提示）、`profile`（`.boss_profile/firefox_user_data` 存在性）、`python` 解释器来源（venv / 系统解释器）；`boss_login` 改为在 Playwright 专属线程调用 `check_logged_in()` 真校验（只读当前页，不导航、不采集），未启动浏览器时明确报「无法校验登录态」而非「未登录」

### 验证

- `pytest -q`：42 passed, 6 skipped；`LAKEJOB_WEB_TESTS=1 pytest -s tests/test_web_api.py`：6 passed
- `ruff check web core/browser_check.py tests/test_browser_check.py tests/test_web_api.py`：All checks passed!
- `/api/doctor` 实测返回 `browser_binary.ok=true (firefox-1589)`、`python.detail=3.14.10 (venv: python.exe)`、`boss_login.detail=浏览器未启动，无法校验登录态`
- `start.bat` 保持 UTF-8 无 BOM + CRLF；浏览器检测命令在 `.venv` 下退出码 0

---

## 2026-12-30 — 修复浏览器二次启动报 Playwright Sync API inside asyncio loop

### 根因

Playwright 同步 API 通过 greenlet 在专属线程里执行 `run_until_complete`，启动失败或实例未关闭时会在该线程残留 `_running_loop`；原 `web/deps.py:_run_pw` 只调用 `asyncio.set_event_loop(None)`（仅清 `_local._loop`），复用被污染的线程再次 `sync_playwright().start()` 即报错。该问题自历史基线继承，非本轮重构引入。

### 修复

- `web/deps.py`：新增 `reset_pw_executor()`，新建浏览器前淘汰旧单线程池并换新线程；不强清 `_running_loop`（会破坏旧实例的 `stop()`），同代浏览器所有操作仍在同一线程
- `web/routers/system.py`：`/api/system/start` 与 `/api/system/relogin` 在新建前先关闭旧实例并调用 `reset_pw_executor()`；`web/main.py` 的 `--auto-start` 统一改走 `_run_pw`
- `tests/test_web_api.py`：补回归测试，验证残留 running loop 的线程被重置后 `_run_pw` 恢复到干净线程

### 验证

- `LAKEJOB_WEB_TESTS=1 .venv/Scripts/python.exe -m pytest -s tests/test_web_api.py` 全通过；全量 pytest 41 passed / 5 skipped；`ruff check web tests/test_web_api.py` 零告警
- 隔离端到端冒烟：模拟线程污染 → `reset_pw_executor()` → 真实 Playwright driver `start/stop` → 同线程二次 `start/stop` 全部成功（未打开 Firefox、未触发采集）

## 2026-12-30 — 终端能力对比页面（T0–T4）

### 新增能力

- `core/capabilities.py` 增 `TERMINALS`、`CAVEATS` 与 `generate_capability_contract()`，能力矩阵、命令集、终端元信息与「声明 ≠ 实现」落差全部由注册表派生
- 新增只读端点 `GET /api/capabilities`（`web/routers/capabilities.py`），不申请浏览器、不写 SQLite；Agent 列由 CLI 派生并附专属契约说明
- Web 控制台侧边栏新增第 6 个标签「能力对比」：终端卡片、按域分组矩阵、「仅看终端差异 / 仅看需浏览器」筛选、点击展开命令与端点、落差清单
- 测试补齐：`tests/test_capabilities.py` 契约断言；`tests/test_web_api.py` 开放接口清单与只读端点冒烟护栏

### 文档同步

- 方案与配对任务清单：`docs/50-solution/terminal-capability-matrix-page.v1.0.md`、`docs/60-task/terminal-capability-matrix-page-tasks.v1.0.md`
- `docs/10-user-manual/capabilities.v1.0.md` 增页面与端点入口；`docs/_board.md` 刷新

### 依赖清单与静态检查口径

- `requirements.txt` 补齐代码直接引用的运行时依赖 `httpx>=0.24`、`numpy>=1.24`（此前只在 `pyproject.toml` 声明 `httpx`，`numpy` 两处均缺）
- 静态检查护栏统一为项目 `pyproject.toml` 已声明的 `ruff`；`pytest` 沿用 `[dev]` 声明
- 清理 `web/` 下 106 条既有告警：未用导入（含 P5 拆分残留的共享状态快照式导入）、导入排序与文件末尾换行；`web/deps.py` 的 `CITY_MAP` 删除 3 个取值完全一致的重复键，字典求值结果不变。现 `ruff check web/` 全量零告警

### 边界

- 本批不修复落差清单中已核实的 3 项缺陷（简历优化与沟通话术建议前端未接、CLI `search` 福利参数未透传），属后续独立批次
- `ruff check web/` 全量模式仍有既有未用导入告警，按「旧问题只提不删」未清理

## 2026-12-30 — 文档治理模式 B 全量整改

### 规范落地

- 新增根 `DOC-GOVERNANCE.md` 指针、`docs/30-spec/doc-governance.v1.0.md` 项目适配层、`docs/glossary.md`、`docs/90-changelog.md`（由 `dev/changelog.md` 迁移）
- 补齐 `30-spec/`、`40-requirement/` 的 `_template.md`；`docs/_board.md` 由脚本生成，旧 `docs/README.md` 删除，索引收敛为唯一看板
- 回写 `scripts/check-docs.py`、`scripts/archive-docs.py`、`scripts/spec-only-markers.txt` 与 `scripts/docgovernance/`，门禁 FAIL 清零

### 目录归位与命名

- 17 篇既有文档补五字段 front-matter、四态标签与创建/更新时间，文件名统一 ASCII kebab-case + 两段式版本号
- 旧 `architecture/` → `30-spec/`、`dev/` → `10-user-manual/`、`plans/` → `40-requirement/` 与 `50-solution/`、`usage/` → `10-user-manual/`；`dev/changelog.md` → 根 `90-changelog.md`
- 同步改写根 `README.md` / `SKILL.md` / `core/capabilities.py` / `core/config.py` / `tests/test_capabilities.py` 及全部文档互链，修复 4 处历史失效相对链接

### 四态裁定

- 3 篇未落地规划（简历岗位画像匹配 PRD/TRD、LLM 分析升级方案）标 `⏳ 待拍板`，保留在 `_board.md` 可见
- 3 篇架构决策记录、架构重组基线、能力盘点/矩阵、调用面架构、过滤规则及全部用户手册标 `✅ 已生效`；本批无归档动作

## 2026-09-15 — 采集链路修复 + 文档对齐（未发布）

### 🐛 修复（采集）

- `boss_firefox.search` 补 `area_business` 参数并映射 BOSS `areaBusiness`（区县筛选），修复所有搜索/采集请求 500（`jobs.py` 无条件透传了该参数，底层原无）
- `limit` 全链路打通：`web/routers/jobs.py` 透传 `req.limit` → 底层 `_scroll_all` 达到上限即停滚动，修复采集滚屏把 BOSS 结果**抓满 300 条**的异常（实测易触发风控）
- `cli/cli.py` `collect --count` 默认 **60 → 20**（对齐旧默认，降低单次采集量）

### 📝 文档

- 新增 `docs/10-user-manual/capabilities-guide.v1.0.md`：12 能力 + 22 命令的**使用方法 + 完善度标注 + 已知边界**（含 Web 无热词入口、CLI 无简历文件导入等不完善项）
- 修正 `web-console.md` / `cli-batch.md` / `能力盘点.md` 中 `collect --count` 默认 60 的文档漂移（对齐代码真实值 20）
- `能力盘点.md` §五 缺口补：Web 无市场热词入口、CLI 无简历文件导入、前端表单默认值回填疑似回归、两处采集 500 bug 已修

> 对应提交：`f3ab2e2`

---

## v4.2 — 安全加固 + 简历-JD 匹配报告 (2026-09-08)

### 🔒 安全加固（boss_app.py）

- CORS：`allow_origins=["*"]` 收紧为仅允许 `127.0.0.1` / `localhost`（任意端口）本机来源，防止浏览器中打开的任意网页跨域读取本地控制台（含设置数据、触发投递）
- `GET /api/settings` 不再回显明文 `ai_api_key`（置空返回，前端仅依赖 `ai_key_configured` 标志，保存逻辑不受影响）

### ✨ 新增 match_report.py — 简历-JD 匹配报告

独立 CLI 脚本：批量采集目标岗位 JD 全文入库 → 与 `resume_summary` 逐岗比对 → 匹配度排序 + 关键词缺口报告，输出 `~/AI/岗位日报/匹配报告_日期.md`。

- 复用 `BossScraper` 的搜索 + `fetch_detail` 详情采集（Web 控制台扫描仅存岗位卡片不含 JD 全文，此脚本补齐该环节）
- LLM 逐岗打分，结果缓存于 `.boss_profile/match_cache.json`，简历变更后缓存自动失效；未配置 AI Key 时自动降级为关键词覆盖率分析（`--keyword-only` 可强制零成本模式）
- 城市解析走 `boss_geo.resolve_city_code`（修复内置 `CITIES` 表仅覆盖山东城市的问题）
- 支持 `--resume-file` 从文本文件导入简历（截取前 3000 字存入 `resume_summary`）
- 报告含三部分：匹配度排名表 / 每岗位详情（技能、差距、建议、链接）/ 关键词缺口分析（JD 高频但简历未提及的技能按频次排序）

用法详见 README「📊 简历-JD 匹配报告」一节。

---

## v4.1 — 合并 PR #3 + AI 智能体后端补完 (2026-06-22)

合并上游 PR #3 (v4.0 from xun-x33) 后，补回 main 端历史 commit 527a6bc 引入的 3 个 AI 端点。

### ✨ 新增端点

- `POST /api/jobs/optimize-resume` — AI 简历优化（24h DB 缓存，支持 `force_refresh` 强制重新生成）
- `POST /api/jobs/chat-suggestion` — AI 沟通建议（24h DB 缓存，根据 HR 姓名/头衔/法人状态生成话术）
- `POST /api/jobs/analyze` — 输出补 `decision` / `reasons` / `risks` / `suggested_questions` 4 个字段

### 🗄️ 数据库迁移

`applications` 表新增 4 列（启动时自动 ALTER）：
- `optimize_result TEXT` / `optimize_at TIMESTAMP`
- `chat_suggestion_result TEXT` / `chat_suggestion_at TIMESTAMP`

### 📁 保留的 main 端独有文件

- `boss_company.py` — 公司画像聚合（被 `tests/test_smart_send.py` 引用）
- `boss_geo.py` — BOSS 城市/区/规模映射（待前端接入）
- `interview/config.py` — interview 子模块配置
- `start.bat` — Windows 一键启动

### ⚠ 已知未补回（PR 端用新方式实现或丢失）

- 简历优化 + 沟通建议的**前端弹窗 UI**：dashboard.html 被 PR 端整体重写，旧 UI 入口需重做
- HR 真实姓名/法人识别/法人直聘 tag：PR 端搜索流程已实现部分能力（前端字段名不同，未对齐）
- `send_resume` 按钮 `innerText` 兜底：PR 端使用不同的 selector 策略
- CLI 端的 `analyze` / 候选池增强：未对齐到 lakejob CLI

---

## v4.0 — 聊天页深度优化 + 搜索体验升级 (2026-06-16)

**128 commits · 2026-05-15 ~ 2026-06-16**

从首次 fork 至今，项目经历了从基础岗位采集工具到全功能 Web 控制台的全面进化。以下是按功能模块整理的完整更新记录。

---

### 🏗️ 架构 & 后端

- **Playwright 替代 Firefox 方案**：从 Selenium/Firefox 切换到 Playwright，反爬稳定性大幅提升
- **FastAPI Web 控制台**：REST API + WebSocket 实时推送，支持远程管理
- **SQLite WAL 模式**：会话/消息/岗位/设置全量持久化，支持并发读写
- **一键启动脚本** `start.bat`：检查依赖 → 启动浏览器 → 打开控制台，零配置
- **全局 print 时间戳**：monkey-patch `builtins.print`，所有日志自动加 `[HH:MM:SS]`
- **CLI 12 条命令**：search / apply / scan / stats / shortlist 等，支持 Agent 集成

### 💬 聊天页 (Chat)

- **聊天框同步遮罩**：点击会话时显示「正在对齐颗粒度...📡」模糊遮罩，等 sync 返回最新数据后才渲染，避免误看旧缓存
- **岗位信息精确提取**：从 BOSS DOM 的 `.position-name` / `.salary` / `.city` 精确提取岗位名、薪资、城市，替换之前猜测 class 名的方案
- **会话列表红点修复**：修复 `unread_delta` 硬编码为 0 导致红点不显示的问题
- **会话列表岗位名显示**：HR 名字右边显示 `岗位名 · 薪资 · 城市`
- **聊天头部去重**：移除重复人名和「更多」噪音，只显示岗位名+薪资+城市
- **在线状态实时更新**：对方离线后及时清空 `online_status`，不再永远显示「在线」
- **sync 接口 key 修复**：`boss_app.py` 的 sync 端点从旧的 `company/title` key 更新为 `jobTitle/salary/city`
- **清空聊天数据**：一键清空所有会话和消息记录

### 🔍 岗位搜索 (Search)

- **搜索筛选常驻显示**：薪资/学历/经验/规模/类型/区域全部可见，无需展开
- **区域筛选优化**：选中 >2 个区域时只显示前 2 个 + 省略号（如 `天河+白云... (5)`），容器随页面缩放自适应
- **搜索行自动换行**：`flex-wrap:wrap`，缩放时筛选框自动跳行不溢出
- **岗位名称黑名单过滤**：用户自定义过滤关键词，命中的岗位入库为 `filtered` 状态
- **搜索过滤统计**：搜索完成后分类展示过滤原因（薪资/学历/经验/规模/类型/福利/公司去重/HR不活跃）
- **福利标签筛选**：支持按福利关键词（如五险一金、双休）过滤
- **智能等待**：搜索从固定 `pause(3,5)` 改为智能等待，省时 10-30s
- **持续滚动**：`_scroll_all` 持续滚动直到无新内容加载，修复搜索只返回部分结果
- **搜索词/城市记忆**：localStorage 记住上次输入，刷新后自动恢复
- **岗位列表上限 1000 条**：超出自动淘汰最旧的 pending 记录

### 📊 投递记录 (Applications)

- **投递漏斗统计**：搜索页 funnel 卡片 + 投递记录页 stat 卡片，数据同源
- **HR回复/面试统计**：从投递记录页移到聊天页，统计逻辑统一为 24h
- **分页支持**：投递记录页分页，每页显示数量可调
- **本地候选池**：shortlists 表 + API + 前端收藏按钮 + CLI shortlist 命令

### 🤖 AI & 自动回复

- **智能招呼语**：真正调用 LLM 生成个性化招呼语（之前是空壳），失败自动回退到用户自定义模板
- **AI JD 分析**：POST /api/jobs/analyze + 前端弹窗，无简历时自动切换为 JD 分析模式
- **批量投递优化**：只调一次 LLM（之前每条都等），性能提升显著
- **deepseek-v4-pro 支持**：AI 配置新增模型选项

### 🎨 UI/UX

- **深色科技风 → Apple 极简风 → Linear 风格**：经历 4 次 UI 重设计，最终定稿为深色科技风 + 左侧边栏布局
- **统计卡片自适应**：5 个卡片同排，自动适配不同宽度
- **保存设置即时反馈**：按钮变 ✓ 已保存 (1.5s) / ✗ 保存失败
- **设置页重组**：HR不活跃/公司去重移到搜索页统一管理

### 🔒 安全 & 清理

- **移除硬编码密码**：interview/ 数据库配置改读环境变量
- **清理历史遗留**：删除 scraper.py、config.yaml、旧 CSS 残留
- **no-cache 头**：dashboard.html 响应加 `no-cache`，防止浏览器缓存旧版
- **.gitignore 完善**：排除 reports/.claude 等追踪文件

### 🐛 关键 Bug 修复

- 修复岗位类型 code 错误（1901/1903 而非 1/2）导致筛选不生效
- 修复搜索乱码 + 筛选条件全不生效
- 修复兼职/乱码岗位入库（title 黑名单 + 乱码兜底）
- 修复 `_run_pw` 不支持 kwargs 导致 search 7 个新字段被丢弃
- 修复「收到回复」计数虚增的两个根因
- 修复 BOSS 中央弹窗聊天框 selector 兜底
- 修复 send_resume 适配 BOSS 新弹窗

---

> 📝 完整 commit 历史：128 commits · `e5eff28` ~ `caf4b14`


---

## Fork 优化变更说明（CHANGES.md 历史内容，已并入 changelog）

> 优化基于 `lakejobai-job-radar` 原项目（https://github.com/lake121380-source/lakejobai-job-radar）

## 修改的核心问题

| # | 原问题 | 优化方案 |
|---|--------|----------|
| 1 | 已发过的公司信息会重复发送 | 按公司名去重（支持中缀/后缀变体），自动跳过 |
| 2 | 一键投递只能扫当前页 | 新增翻页扫描 + 多页批量投递（默认 5 页） |
| 3 | 岗位分析缺少公司信息 | 分析时自动抓取公司：行业/规模/成立时间/在招岗位等 |
| 4 | HR 长时间不上线也投递（浪费每日上限） | 新增 HR 活跃时间抓取 + 自动跳过长期不活跃的 HR |
| 5 | Web 端无法看到 HR 上次活跃时间 | 每个岗位卡片展示 HR 活跃状态 + 公司去重状态 |

---

## 1. 公司去重（避免重复发同一家公司）

### `boss_state.py` 新增
- `_normalize_company_name()` — 去除 "有限公司/集团/股份" 等后缀做模糊匹配
- `has_company_been_applied(company_name)` — 查该公司是否已发过（applied/replied 视为已发，pending/skipped/failed 不算）
- `list_applied_companies()` — 列出所有已发过公司

### `boss_automation.py` 修改
- `apply_to_job()` 新增参数 `company_name` 和 `dedup_company`：在投递前先查 DB，跳过已发过公司
- `apply_batch()` 现在支持传入 `List[dict]`，每条带 `company` 字段

### 新增 DB 表
- `companies` 表缓存公司信息（行业/规模/员工数/成立时间/在招岗位/福利等），24h 内复用

---

## 2. 翻页扫描 + 批量投递

### `boss_automation.py` 新增方法
- `go_to_next_page()` — 智能点击 BOSS「下一页」按钮（兜底：直接修改 URL 的 `&page=N`）
- `scan_and_apply_all_pages(max_pages, dedup_company, filter_inactive_hr)` — 多页扫描投递

### `boss_app.py` 新增/修改
- `POST /api/jobs/scan-and-apply` — 新增 `max_pages`、`dedup_company`、`filter_inactive_hr` 三个参数

---

## 3. 岗位分析时展示公司信息

### `boss_automation.py` 新增方法
- `fetch_company_info(company_name, company_id, use_cache, max_age_hours)` — 抓取公司信息
  - 优先用 BOSS 公开 API：`/wapi/zpgeek/company/info.json` + `/wapi/zpgeek/company/positions.json`
  - API 失败时兜底访问 `/gongsi/{id}.html` 解析 DOM
  - 结果缓存到 `companies` 表

### `boss_firefox.py` 增强
- `_extract_job_cards()` 额外抓取 `companyId` / `brandName`（从 `/gongsi/<id>.html` 链接 + `data-ka` 属性）

### `boss_app.py` 修改
- `POST /api/jobs/analyze` — 新增 `with_company_info` / `company_id` 字段；返回中带 `company_info`（行业/融资/规模/员工数/成立/在招岗位等）

### 新增端点
- `POST /api/company/info` — 主动抓取公司信息
- `GET /api/company/cache/{name}` — 只查缓存
- `POST /api/company/check-applied` — 检查某公司是否已发过
- `GET /api/companies/applied` — 列出所有已发过公司

---

## 4. HR 活跃时间抓取 + 过滤

### `boss_firefox.py` 新增
- `parse_hr_active(text)` — 解析 BOSS 的 "刚刚活跃 / 3日内活跃 / 本周活跃 / 30日内" 等文案
- `_extract_job_cards()` 额外抓 `hrActive` 文本
- `fetch_detail()` 详情页 HR 信息里多抓一份活跃时间

### `boss_automation.py` 修改
- `apply_to_job()` 新增参数 `hr_active_days` / `hr_active_label` / `filter_inactive_hr`
- 超过 `max_hr_inactive_days`（默认 7 天）未活跃的 HR → 自动跳过
- 详情页投递后回写 `hr_active_label` / `hr_active_days` 到 DB

### `boss_state.py` 新增列
- `applications.hr_active_label` — 原文（如 "3日内活跃"）
- `applications.hr_active_days` — 数字天数（-1 = 未知）

### 新增设置（默认值）
- `max_hr_inactive_days` = `7`
- `filter_inactive_hr` = `true`
- `dedup_company_by_default` = `true`

---

## 5. Web 端 UI 更新 (`static/dashboard.html`)

### 搜索栏新增
- ☑️ 「公司去重」复选框
- ☑️ 「跳过HR N 天未活跃」复选框 + 数字输入（默认 7）
- 按钮「翻5页一键投递」

### 岗位卡片新增
- ⏱ HR 活跃时间标签（绿/橙/红三色对应不同新鲜度）
- ⚠️ 「已发过」标签（命中数据库去重）

### 分析 Modal 新增
- 「🏢 公司信息」区块，展示行业/规模/成立/员工数/在招岗位等

### 设置 Tab 新增
- 「智能过滤」分组：HR 活跃阈值、跳过不活跃 HR、默认公司去重

---

## 6. CLI 新增命令 (`lakejob_cli/`)

| 命令 | 说明 |
|------|------|
| `lakejob scan-apply --max-pages 5 --no-dedup --no-filter-inactive` | 多页扫描投递 |
| `lakejob scan-apply-all --max-pages 5` | 翻页一键投递 |
| `lakejob company-info <公司名> [--no-cache]` | 抓取公司信息 |
| `lakejob company-check <公司名>` | 检查公司是否已发过 |
| `lakejob companies-applied` | 列出所有已发过公司 |

---

## 7. 数据库 schema 迁移

启动时会自动 `ALTER TABLE` 添加新列（兼容旧库）：
- `applications.company_id` (TEXT)
- `applications.brand_name` (TEXT)
- `applications.hr_active_label` (TEXT)
- `applications.hr_active_days` (INTEGER)

新增表 `companies`（公司信息缓存）。

---

## 测试情况

| 测试 | 结果 |
|------|------|
| 公司去重（精确/后缀变体/skipped 不算） | ✅ |
| 公司信息缓存 + 24h 复用 | ✅ |
| HR 活跃时间解析（10+ 场景） | ✅ |
| HR 活跃度过滤（边界 7/8 天） | ✅ |
| 设置读写 | ✅ |
| 模块导入 | ✅ |
| CLI 帮助 | ✅ |
| FastAPI Pydantic 模型 | ✅ |

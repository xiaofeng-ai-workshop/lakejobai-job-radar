---
target_doc: 30-spec/jd-split-and-scenario-tech-route.v1.0.md
category: spec
version: 1.0
status: ✅ 已生效
supersedes:
---

# 技术梳理 — JD 拆分入库与四场景技术链路（含技术清单与 LLM 输入示例）

> 状态：✅ 已生效
> 创建时间：2026-12-31
> 更新时间：2026-12-31
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。
> 关联需求：[PRD — Web 端核心能力补齐](../40-requirement/web-capability-completion-prd.v1.0.md)
> 关联方案：[方案 — Web 端核心能力补齐](../50-solution/web-capability-completion.v1.0.md)
> 关联任务：[任务清单 — Web 端核心能力补齐](../60-task/web-capability-completion-tasks.v1.0.md)

## 0. 本文回答什么

本文把「JD 怎么入库、怎么拆成正文/关键词/HR、四个业务场景各自用到哪些技术、什么时候调大模型、发给大模型什么内容」一次写清，并给出当前代码口径下的输入示例。

- **JD**：职位描述（Job Description），本文特指 BOSS 直聘详情页里的岗位职责与任职要求正文。
- **LLM**：大语言模型（Large Language Model），本项目指通过 OpenAI 兼容接口调用的对话模型。
- **L1 / L2 / L3**：三层评分。L1 = 简历质量分（通用优化）；L2 = 单 JD 匹配分（定向优化 / 投递闸门依据）；L3 = 方向画像契合分。
- **历史数据口径**：新抓 / 新补抓按新规则拆分；**旧库已用一次性脚本 `scripts/clean-legacy-jd.py` 回洗**（`applications.description` 清掉尾部 HR/公司/资质残留、头部标签剥离进 `jd_keywords`，无标签时用技能词典兜底），旧岗位不重抓，规则与执行口径见 §2.4 / §2.5。

## 1. 技术清单（用了哪些、用在哪、何时触发）

### 1.1 先说结论：有没有用中文分词？

**没有用分词库**（没引入 jieba / pkuseg 之类）。所有“从中文里找词”的地方都是下面三种做法之一，各有明确触发时机：

| 场景 | 做法（不是分词） | 触发时机 | 代码位置 |
|---|---|---|---|
| 技能词识别（画像词频、关键词兜底、技能差距） | 拿内置词典 `SKILL_MAP_V2`（9 大类 414 词）逐词去正文里找：纯英文/数字词用正则词边界 `(?<![A-Za-z0-9+#])词(?![A-Za-z0-9+#])` 并忽略大小写；中文词用子串包含；别名表 `SKILL_ALIASES` 把变体归到规范名（`K8s→Kubernetes`、`Golang→Go`、`llm/大语言模型→大模型`、`智能体→Agent`、`提示词→Prompt`…），同一概念只计一次 | 生成画像快照、跑市场/匹配报告、给新抓 JD 兜底提取关键词时 | `core/analyze.py` `SKILL_MAP_V2` / `SKILL_ALIASES` / `_term_hit` / `parse_skills2` |
| 标题相关性（搜「AI项目经理」时标题算不算相关） | 去掉修饰词（ai / 智能 / 人工智能）取核心词根，按 `/` 和空白切开，要求长度 ≥ 2，再按「等价变体表」匹配标题子串（如 项目经理 ≈ 项目管理） | 画像/报告筛选样本时 | `core/analyze.py` `is_relevant` |
| 方向过滤（AI 项目经理方向剔除售前/产品经理等） | 每个方向配置三条正则：`keep` 例外 → `exclude` 排除 → `require` 必要词；都不命中算弱相关 | 画像/报告按方向过滤时 | `core/analyze.py` `KW_FILTER_RULES` / `direction_filter` |

**这样做的代价与补丁**：词典外的技能词（新框架、冷门工具）正文里不会被统计到。两个补丁：① 平台标签 `jd_keywords`（详情页「职位标签」区）进画像词频，词典外标签也能计数（类别记「招聘标签」）；② 2026-12-31 画像增强——词典 195→414 词、加别名表归一、平台标签先用规则剔掉福利/办公方式/硬性条件类噪声（见 §1.2 第 19 项）。

**仍没做的**：没有引入分词库，也没有让模型抽新词。所以「词典外 + 平台又没打标签」的新技能，画像依然看不到（见 §8 缺口表）。样本量同样是硬约束：<20 条不构成结论，20–199 条建议补到 200 条以上（见 §5）。

### 1.2 全部技术一览

| # | 技术 / 方法 | 用在哪一步 | 触发时机（什么时候跑） | 具体实现要点 | 代码位置 |
|---|---|---|---|---|---|
| 1 | 浏览器自动化 Playwright（同步接口 + 线程池串行） | 搜索岗位、打开详情页补 JD、投递 | 用户点「搜索 / 补 JD / 投递」或定时采集到期时 | 详情页 `goto(load)` 超时 45 秒；操作间拟人停顿；全部浏览器动作进同一线程池 | `boss_firefox.py`、`web/deps.py` `_run_pw` |
| 2 | 浏览器单例 + 会话锁 `browser_session` | 搜索、补 JD、投递、定时采集互斥 | 任一次浏览器操作开始/结束时 | 已占用抛 `BrowserBusy`（采集类直接跳过本轮，不排队）；超每日上限抛 `BrowserDailyLimit` | `core/scrape.py`、`web/target_jobs.py` |
| 3 | DOM 选择器提取 | 详情页取 JD 正文容器、技能标签容器、HR 区 | 每次 `fetch_detail` | 正文 `.job-sec-text`（排除公司介绍区 `.job-detail-company` 及其 `.fold-text`，取 ≥ 50 字的第一个）；标签 `ul.job-keyword-list li`（≤ 24 字、最多 20 个；`.job-tags` 是福利标签不算）；HR 取 `.job-boss-info` 内 `h2.name`（只取文本节点，排除活跃状态）/`.boss-active-time`/`.boss-info-attr`（`公司名 · 头衔` 切出头衔）。DOM 结构于 2026-12-31 实机核对（§2.6） | `boss_firefox.py` `_JD_BLOCK_JS` / `_HR_INFO_JS` / `fetch_detail` |
| 4 | 行规则 + 停词截断 | 清洗 JD 正文、选择器失败时的整页兜底 | 每次 `fetch_detail` 拿到文本后 | 从「职位描述 / 岗位职责 / 职位要求」行开始收集，遇停词行（公司介绍、工作地址、相似职位、招聘者等）截断；页面区块标题「职位描述」丢弃，「岗位职责」「任职要求」等小节标题保留 | `core/jd_text.py` `clean_jd_text` / `extract_jd_from_lines` |
| 5 | 词典匹配（见 §1.1） | 关键词兜底、画像技能词频 | 标签区为空时提取关键词；画像快照计算时 | 词典 9 大类 414 词；ASCII 词正则边界、中文词子串；别名表把 K8s / Golang / llm / 智能体 等变体归到规范名，同一概念只计一次 | `core/analyze.py` `SKILL_MAP_V2` / `SKILL_ALIASES` / `_term_hit` / `parse_skills2` |
| 6 | 正则表达式 | 薪资解析、HR 活跃度解析、乱码过滤、方向过滤 | 画像统计薪资时；详情页解析 HR 后；搜索入库过滤标题时；方向过滤时 | 薪资 `(\d+)-(\d+)K`（要求 1≤下限、上限≤300 且下限<上限）；活跃度按「刚刚 / N日 / 本周 / 30日 / 半年…」多模式取天数；乱码 `\?{3,}\|\uFFFD{2,}` | `core/analyze.py` `_parse_salary_k`、`boss_firefox.py` `parse_hr_active`、`core/text_filter.py` `GARBLE_RE` |
| 7 | 规则过滤（字符串/集合判断） | 噪声岗位剔除、非软件行业剔除、画像城市过滤 | 搜索入库时（垃圾标题、已投公司、不活跃 HR）；画像聚合时 | 标题黑名单 `DEFAULT_NOISE_WORDS` + 用户自定义；行业词只在标题/公司名生效；软件向看「标题 + 正文前 500 字 + 公司名」是否含软件领域词；城市用子串匹配（空或「全国」不过滤） | `core/analyze.py` `is_tech_job` / `_is_noise` / `analyze_market`、`web/target_jobs.py` |
| 8 | SQLite 存储 + 增量迁移 | 岗位、简历、目标岗位、画像快照落库 | 服务启动 `init_db`；每次写入/查询 | `CREATE TABLE IF NOT EXISTS` + 逐列 `ALTER TABLE ADD COLUMN`（重复报错即忽略）；JSON 字段（`jd_keywords` / `skills_json` / `match_breakdown_json` 等）以 JSON 文本存 `TEXT` 列 | `boss_state.py` |
| 9 | 内容哈希缓存（sha256） | L2 匹配分、L3 画像契合度的缓存判定 | 每次算分/复评前先算 key 对比旧值 | L2 key = sha256(`job_url\|resume_id\|简历哈希\|JD 哈希`)；JD 哈希 = sha256(`正文\|技能标签逗号串`)；L3 key = sha256(`target_role_id\|简历哈希\|样本哈希`)，样本哈希含技能 JSON + 薪资 JSON + 样本数 | `core/matcher.py` `match_cache_key` / `jd_hash` / `fit_cache_key` / `sample_hash` |
| 10 | 服务端固定权重加权求和 | L1 / L2 总分合成 | 模型返回四维分之后 | L1：结构 / 表达 / 量化 / ATS 各 25%；L2：关键词 30%、相关经历 30%、必备技能 25%、优先条件 15%；单维先钳到 0–100，总分 `round(…, 1)`，不采信模型给的总分 | `core/matcher.py` `QUALITY_WEIGHTS` / `MATCH_DIMENSIONS` / `synthesize_match_score` |
| 11 | 大模型调用（OpenAI 兼容 `/chat/completions`） | 只用于 L1、L2、L3 三处 | 用户点「通用优化 / 定向优化 / 评估匹配分 / 生成画像」且未命中缓存时 | `httpx.post`，`timeout=120` 秒，`stream=false`；temperature：L1 0.4、L2 0.3、L3 0.3；返回文本去代码围栏后 `json.loads`；**无自动重试**，失败向上抛（路由转 502 或记录后跳过）；密钥/地址/模型从 settings 读 | `interview/llm_client.py` `llm_chat_deepseek`、`core/matcher.py` `_llm_json` |
| 12 | 统计聚合（纯本地，不调模型） | 画像快照、周期报告 | 生成画像 / 到期评估时 | 技能按岗位去重计次（`Counter`）；覆盖度 = 出现次数 ÷ 样本数；只保留出现 ≥ 2 次的技能取前 24；每条技能带类别与覆盖度分档（≥50% 必备 / ≥25% 常见 / 其余加分）；报告与页面按类别分组（词典类别顺序，招聘标签殿后）；薪资取上下限中位数并分 4 档；经验/学历取分布前 8；样本 < 20 标「低样本」且报告写「不构成结论」，20–199 条写「建议达到 200 条以上时再下结论」 | `core/analyze.py`、`core/profile.py` |
| 13 | 规则 diff（阈值对比） | 周期报告（相邻两次快照） | 每次生成新画像快照后 | 技能覆盖率变化 ≥ 10 个百分点才列；薪资中位数变化 ≥ 2K 算显著；「新增技能 ≥ 2 或覆盖率变化 ≥ 2 项或薪资变化 ≥ 2K」→ 给出「建议重新定向优化」 | `core/profile.py` `diff_profiles` |
| 14 | 进程内轻量调度（asyncio 循环） | 定时采集 + 周期评估 | Web 服务启动后每 60 秒 tick 一次 | 四态窗口：未到期 / 到期且在 60 分钟宽限内 / 已错过；已错过只推进时间戳不补跑；忙时跳过本轮也推进时间戳；只处理 `collect_enabled=1` 的目标 | `web/scheduler.py`、`core/scheduler.py` |
| 15 | 附件解析 | 上传简历 / JD 附件 | 用户上传 `.pdf` / `.docx` / `.txt`（≤ 5MB）时 | PDF 用 `pypdf`，DOCX 用 `python-docx`，TXT 按 UTF-8 解码；解析失败统一报错不静默 | `core/resume_files.py` |
| 16 | Web 框架与前端 | 页面与接口 | 页面加载、按钮点击 | FastAPI 路由 + Pydantic 请求模型；前端原生 JavaScript `fetch`，未用前端框架；SSE/WebSocket 仅用于进度推送 | `web/main.py`、`web/routers/*.py`、`web/static/dashboard.html` |
| 17 | 质量门禁 | 提交前 | 手工/提交前跑 | pytest 单测 + ruff 静态检查 + 文档门禁 `scripts/check-docs.py` | `tests/`、`scripts/check-docs.py` |
| 18 | 旧数据回洗（规则拆分，纯本地） | 旧库 `description` 拆回正文 + 关键词 | 手工执行 `scripts/clean-legacy-jd.py`（预览默认，`--apply` 才写库） | 从尾部按锚点（末尾「·」行 / 活跃状态行 / 资质行）向左裁剪 HR/猎头残留；头部连续短行按规则判为页面标签并剥离；剩余行按 §2.3 清洗；关键词标签优先、词典兜底；写库前用 SQLite backup API 备份，已有 `jd_keywords` 的默认跳过（幂等） | `core/jd_text.py` `clean_legacy_jd`、`scripts/clean-legacy-jd.py` |
| 19 | 平台标签噪声过滤 + 别名归一 | 画像技能词频（平台标签那部分） | 每次算画像快照词频时 | 先按词表/正则剔掉福利、办公方式、硬性条件类标签（五险一金、双休、接受居家办公、驾驶证、无销售性质、直播不多于4小时、计算机相关专业…，见 `_TAG_NOISE_WORDS` / `_TAG_NOISE_PATTERNS`）；再把别名/大小写归一到词典写法（`normalize_skill`），与正文命中合并去重；词典外的真实需求标签照常计数（类别「招聘标签」）；**只影响统计，不改库里 `jd_keywords`** | `core/analyze.py` `is_skill_tag` / `normalize_skill` / `_keyword_category` |

### 1.3 明确没用的技术

- **中文分词库**（jieba 等）：无。画像词频的召回靠「词典 414 词 + 别名表 + 平台标签」，2026-12-31 增强时也没引入分词或模型抽词。
- **向量化 / Embedding / 向量数据库**：简历匹配与画像都无；匹配全靠「一段提示词 + 四维打分」，画像全靠词频统计。
- **消息队列 / 独立爬虫服务 / 定时任务框架（Celery 等）**：无；调度是 Web 进程内 asyncio 循环。

## 2. JD 入库与拆分（本次改造）

### 2.1 路线图

```mermaid
flowchart TD
    A["搜索列表页卡片<br/>标题/公司/薪资/城市/经验/学历/HR<br/>（无 JD 正文）"] --> B["入库 applications<br/>description 为空"]
    B --> C{"何时补 JD？"}
    C -->|"定时采集后自动"| D["fetch_detail 打开详情页<br/>单次上限 15 条"]
    C -->|"用户点 补全JD / 评估"| E["POST /api/jobs/fetch-details"]
    D --> F["DOM 选择器取正文容器 + 标签容器"]
    E --> F
    F --> G{"选择器拿到 ≥50 字正文？"}
    G -->|"是"| H["clean_jd_text 清洗"]
    G -->|"否"| I["整页行规则兜底<br/>从 职位描述 行开始 + 停词截断"]
    H --> J["jd_text 正文"]
    I --> J
    F --> K["标签区原始标签"]
    K --> L{"标签归一化后有值？"}
    L -->|"是"| M["jd_keywords"]
    L -->|"否"| N["词典兜底 fallback_keywords<br/>按正文首次出现顺序取 ≤15 个"]
    N --> M
    J --> O["写库 applications"]
    M --> O
    O --> P["description = jd_text<br/>jd_keywords = JSON 数组文本"]
    P --> Q["消费：L2 提示词附 技能标签 一行<br/>画像词频并入 jd_keywords"]
```

### 2.2 拆成四块：正文 / 关键词 / HR / 丢弃

| 块 | 字段 | 示例 | 说明 |
|---|---|---|---|
| 正文 | `applications.description`（采集返回里同时叫 `jd_text`） | `1. 负责 Python 后端服务开发；2. 熟悉 FastAPI、K8s …` | 只保留岗位职责与要求 |
| 关键词 | `applications.jd_keywords`（新增列，JSON 数组文本） | `["Python", "FastAPI", "K8s"]` | 优先取详情页标签区，取不到用词典兜底 |
| HR | `hr_name` / `hr_title` / `hr_active_label`（已有列） | `王女士` / `HR` / `今日活跃` | 不进正文，已有独立字段 |
| 丢弃 | 不落库 | 公司介绍、工商信息、工作地址、公司环境、相似职位、招聘者、BOSS 安全提示、举报 | 停在第一个命中的停词行 |

### 2.3 清洗规则（`core/jd_text.py`）

1. **起点**：整页文本模式下从第一个含「职位描述 / 岗位职责 / 职位要求」的行开始（只认前 6 行内、去掉空白与冒号后 ≤ 12 字的标题行，且其上方不能已有正文样长行——正文中段的小标题不截前文）；区块容器文本没有标题行时整段保留。
2. **终点**：任一行（NFKC 归一、去掉空白与冒号后）以停词开头即截断。停词清单：公司介绍、公司简介、工商信息、BOSS 安全提示、安全提示、竞争力分析、工作地址、上班地址、公司地址、办公地址、公司信息、企业信息、企业简介、相似职位、推荐职位、相关职位、看过该职位的人还看了、公司环境、公司主页、面试评价、职位发布者、招聘者、举报、认证资质、人力资源服务许可证、劳务派遣经营许可证。NFKC 归一是为了统一页面里的康熙部首替代字（如 `⼯作职责` → `工作职责`）。
3. **标题行**：只丢弃与页面区块名重复的「职位描述」行；「岗位职责：」「任职要求：」等小节标题保留，模型能据此区分职责与要求（`_PAGE_TITLE_HEADINGS` 与 `_HEADING_ONLY` 分开；后者只用于旧数据标签判定，不当标签）。
4. **正文中间提到停词不误伤**：例如“需要配合公司介绍类内容策划”只有行首命中才算停词。

示例（清洗前 → 清洗后）：

```text
清洗前（整页行文本）                      清洗后（description / jd_text）
──────────────────────────────           ──────────────────────────────
高级后端工程师 20-30K                      岗位职责：
职位描述                                   1. 负责 Python 后端服务开发；
岗位职责：                                 2. 熟悉 FastAPI、K8s；
1. 负责 Python 后端服务开发；              任职要求：
2. 熟悉 FastAPI、K8s；                     1. 三年以上服务端经验。
任职要求：                                 2. 有 Agent 项目经验优先。
1. 三年以上服务端经验。
2. 有 Agent 项目经验优先。
公司介绍              ← 停词，截断
某某科技有限公司成立于 2010 年…
工作地址
北京市朝阳区某某大厦
相似职位
推荐岗位：Java 开发
```

### 2.4 关键词规则

- **来源优先级**：① 详情页标签区文字（归一化后）；② 标签为空时用 `SKILL_MAP_V2` 词典从正文提取（见 §1.1，不是分词），按首次出现顺序，最多 15 个。
- **归一化**：去首尾空白与项目符号、长度 ≤ 24 字、忽略大小写去重、最多 20 个；命中停词或纯标题行的丢弃。
- **写库**：`jd_keywords = json.dumps([...], ensure_ascii=False)`；空则写空串。更新岗位时**空值不覆盖旧值**（与其它字段一致）。
- **旧数据**：已回洗（§2.5）。旧岗位 `jd_keywords` 基本都有值；回洗后仍为空的（正文过短且无词典命中）在 L2 提示词里不带「技能标签」行，其它逻辑相同。

### 2.5 旧数据回洗（`scripts/clean-legacy-jd.py`）

旧数据是改造前按整页行规则抓的，`description` 形态为「头部页面标签行 + JD 正文 + 尾部 HR/猎头残留」三段，例如：

```text
实施交付经验                        ← 头部页面标签行（剥离进 jd_keywords）
PMP
计算机相关专业
1、负责机器人产品的需求分析与方案设计；   ← JD 正文（保留）
2、熟悉 Python 与 FastAPI。
沈女士                              ← 尾部 HR 卡片（截掉）
刚刚活跃
灵智云创
·
HRM
```

另一类是猎头岗：`认证资质 / 人力资源服务许可证 / 姓名 / 公司 / · / 猎头顾问`，以及没有「·」行的 `姓名 / 在线`、姓名被拆成两行（`李` / `萍`）的形态。

**回洗规则**（`core/jd_text.py` `clean_legacy_jd(raw, company, hr_name, hr_title)`，纯规则、不调模型、不启动浏览器）：

1. **尾部截断**：以末尾「·」行（及其后 ≤ 2 行职位短行）为锚点向左吃：`·`、活跃状态行（刚刚活跃 / 3日内活跃 / 在线）、资质行（认证资质 / 人力资源服务许可证 / 劳务派遣经营许可证）、紧邻的公司行与姓名行（带先生/女士/小姐后缀，或吃过活跃/公司/资质后紧邻的 2–4 字中文姓名）；再兜底吃 `BOSS直聘严禁…` / `举报`。旧数据的 `company` / `hr_name` 字段常错位（如写成 `5-10年`、`·`），所以以位置结构为主、字段只做辅助；`company` 只对无「·」或长公司名（截断带 `...`）时比对。
2. **头部标签剥离**：最前面连续、满足「长度 ≤ 24、无句读标点（含 `｜`）、无编号、非正文动词开头、不含虚词（在/或/的）、NFKC 后不是标题行、不含停词」的行判为页面标签 → 归一化后进 `jd_keywords`；其余行进正文。正文首句若是无标点长句（如 `B/S架构Web应用的开发`、`项目地点在云贵川或华中区域等`）会被虚词规则挡回正文，不当标签。
3. **正文清洗**：剩余行按 §2.3 去标题、停词截断。
4. **关键词兜底**：头部标签归一化后为空时，用 `SKILL_MAP_V2` 词典从正文按首次出现顺序提取（≤ 15 个）。
5. **仅标签无正文**：整条只有标签行（如旧抓取只抓到标签区）时返回空正文 + 标签关键词，**保留原 `description` 不清空**，只补 `jd_keywords`。
6. **写库**：`description` 写清洗后正文、`jd_keywords` 写 JSON 数组文本；只改这两列，不动打分、简历、缓存等其它字段（JD 文本变了，下次打分按新 `jd_hash` 重新计算）。

**执行方式**：

```text
python scripts/clean-legacy-jd.py                      # 预览（默认，不写库），打印统计 + 前 8 条样例
python scripts/clean-legacy-jd.py --apply              # 写库；默认先备份到 <db>.bak-<YYYYmmdd-HHMMSS>.db
python scripts/clean-legacy-jd.py --apply --force      # 已有关键词的记录也重洗（默认跳过，幂等）
python scripts/clean-legacy-jd.py --db path/to.db --dry-run
```

**本次执行结果**（2026-12-31，真实库 `.boss_profile/boss_state.db`）：库中有正文的旧岗位 353 条全部处理；`description` 改写 352 条，`jd_keywords` 写入 350 条（其余 3 条正文过短且无词典命中，关键词为空；1 条仅标签无正文保留原 `description`）；回洗后正文中「活跃 / · / 认证资质 / 猎头顾问」等尾部残留 0 条；重复执行无变更。

### 2.5 兼容口径

- 采集接口返回新增 `jd_text`、`jd_keywords`；`description` 保留为 `jd_text` 的兼容别名。
- 画像样本门槛仍按 `length(description) > 50`；L2 打分仍要求正文 ≥ 20 字（`< 20` 记 `no_jd` 跳过）。
- L2 缓存 key 中的 JD 哈希改为 `jd_hash(正文, 技能标签)`，标签变化也会触发重评。

### 2.6 真实详情页 DOM 核对（2026-12-31 实机）

登录态下打开一张真实岗位详情页（示例链接 `https://www.zhipin.com/job_detail/deb639875595445c03x-29i-FVpY.html`），页面结构如下（匿名化，只留类名）：

```html
<div class="detail-content-header"><h3>职位描述</h3></div>
<ul class="job-keyword-list"><li>…技能标签…</li></ul>
<div class="job-sec-text">岗位职责：<br>…正文…<br>任职要求：<br>…</div>
<div class="job-boss-info">
  <div class="detail-figure"><img …></div>
  <h2 class="name">某女士<i class="icon-vip"></i><span class="boss-active-time">刚刚活跃</span></h2>
  <div class="boss-info-attr">某公司<em class="vdot">·</em>hr</div>
</div>
<div class="job-detail-section prop-item">竞争力分析 …</div>
<div class="job-detail-section security-box">BOSS 安全提示 …</div>
<div class="job-detail-section job-detail-company">公司介绍 …
  <div class="job-sec-text fold-text">公司简介正文</div>
</div>
```

**核对结论与对应改动**：

1. 正文 `.job-sec-text` 命中（首个为 JD，第二个在公司介绍区、带 `fold-text`）→ 选择器加「排除公司介绍容器 / `.fold-text`」；标签 `ul.job-keyword-list li` 命中 4 个；标签行在页面文本里位于「职位描述」与「岗位职责：」之间，行兜底会把标签带进正文，故兜底时按标签集合剔除整行。
2. HR 区 `.job-boss-info`：`h2.name` 的有效文本节点是姓名（活跃状态在子 `span` 里），`.boss-info-attr` 是 `公司名 · 头衔`（头衔实测为小写 `hr`）。原实现用「行文本含 HR 就取上一行」在真实页面上会把 `某公司 · hr` 当姓名、且整行长度 ≤ 15 时把公司名当姓名，已改为 `_HR_INFO_JS` 选择器优先 + 旧页面行扫描兜底。
3. `.job-tags` 是福利标签（员工旅游/带薪年假…），不能当技能标签，已从标签候选里去掉。
4. 未登录时详情页会跳登录页（`/web/user/`）或安全验证页，正文拿不到；`fetch_detail` 已识别 `/web/user/` 跳转返回 `login_required`（不把登录页当岗位页解析），采集入口的搜索步骤有 `login_required` 暂停逻辑。

**端到端核对结果**（复制的登录态 profile，真实联网打开该详情页调用 `fetch_detail`）：

| 产出 | 实际值 |
|---|---|
| `jd_text` | 345 字，以「岗位职责：」开头，含「任职要求：」，不含标签行/HR 行/活跃状态/公司介绍/竞争力分析/安全提示 |
| `jd_keywords` | 页面标签区 4 个标签（原样，未走词典兜底） |
| `hr_name` / `hr_title` / `hr_active_label` | 姓名正确、`hr`、`刚刚活跃`（`hr_active_days=0`） |
| `description` | 等于 `jd_text` |

### 2.7 岗位关闭状态检测（2026-12-31 实机核对）

同一批 10 个 3 个月前采集的老岗位实机访问结果：

| 页面现象 | 判定值 | 说明 |
|---|---|---|
| `.job-banner .job-primary .info-primary .job-status > span` 文本「招聘中」 | `active` | 在招 |
| 同位置文本「职位已关闭」 | `closed` | 详情页正文、技能标签、HR 信息仍在页面里（不能靠正文是否为空判断） |
| HTTP 404 + title「您访问的页面不存在-BOSS直聘」 | `gone` | 链接失效；无 `.job-status`、无正文 |

10 条样本：4 条已关闭、3 条 404、2 条在线、1 条导航中断。落库列 `applications.job_status` / `status_checked_at` / `closed_at`。

- **写入时机（三处）**：① 投递前校验（方案 3，`apply_to_job` 打开详情页后先读状态，`closed`/`gone` 直接返回并标库，不点击按钮；单投路由转 409 `job_closed`）；② 补 JD 顺带（`/api/jobs/fetch-details`、采集补 JD，无正文也写，覆盖 404 岗位）；③ 限额回访（方案 2，`recheck_job_status`：每批 10 条、每日上限 30 条、非手动至少间隔 1 小时；候选 = 未关闭 + `pending/applied/replied/interview` + 从未查或超 3 天未查）。
- **回访触发**：调度器每轮 tick 末尾（受间隔 / 上限约束，无候选零开销），或投递记录页「检测岗位状态」按钮（`POST /api/jobs/recheck-status`，只跳过间隔、每日上限仍生效）。
- **界面口径**：搜索卡片与投递记录页显示「已关闭 / 链接失效」灰标；已关闭岗位不显示投递 / 评估按钮、不计入「一键投递」。

## 3. 场景一：通用简历优化（L1 简历质量分）

**触发**：简历页「通用优化」→ `POST /api/resumes/optimize`（`mode=general`）。

```mermaid
flowchart LR
    A["简历正文<br/>（文本粘贴或附件解析）"] --> B{"长度 ≥ 20 字？"}
    B -->|"否"| X["报错：简历文本过短"]
    B -->|"是"| C["截取前 6000 字<br/>拼 L1 提示词"]
    C --> D["LLM 调用 1 次<br/>temperature=0.4"]
    D --> E["JSON 解析出四个维度分<br/>+ 优化建议 + optimized_text"]
    E --> F["服务端加权：四维各 25%<br/>round 1 位 → quality_score"]
    F --> G["写回 resumes.quality_score<br/>quality_report_json"]
    G --> H["可选：另存为新简历版本<br/>kind=general, source_kind=optimized"]
```

- **用到的技术**：LLM 调用（1 次）、服务端固定权重加权、无缓存（每次点都重算）、JSON 文本存储。
- **发给 LLM 的内容**：只发简历正文（≤ 6000 字）+ 格式要求，不带岗位 JD、不带画像。
- **示例 user prompt**（当前代码原文，简历为示例文本）：

```text
你是资深简历审计官。请按通用维度为以下简历打分并给出优化报告。

## 简历正文
王某某｜5 年 Python 后端开发经验
- 负责订单系统服务端开发，使用 FastAPI、MySQL、Redis；
- 参与 K8s 容器化迁移，接口平均响应时间从 300ms 降到 120ms；
- 熟悉 Agent 工具链搭建与 RAG 检索。

## 输出格式（严格JSON）
{
  "quality_score": 82,
  "dimensions": {
    "structure": {"score": 80, "comment": "结构完整度评价"},
    "clarity": {"score": 82, "comment": "表达清晰度评价"},
    "quantification": {"score": 75, "comment": "成果量化评价"},
    "ats": {"score": 88, "comment": "简历筛查系统兼容性评价"}
  },
  "ats": ["ATS 兼容性要点1", "要点2"],
  "rewrites": [{"original": "原句", "rewritten": "改写后", "why": "改写理由"}],
  "quantified": [{"before": "负责了什么", "after": "做成了什么（含数字占位，不编造真实数据）"}],
  "keywords": ["建议显化的关键词"],
  "action_items": ["立刻修改的最高优先级事项"],
  "summary": "一句话结论",
  "optimized_text": "按上述建议改写后的完整简历文本（不编造经历与数据，缺失数字用占位符）"
}

原则：不编造经历与数据；量化示例用占位符提示用户补真实数字；用简体中文。
```

- **system prompt**：`你是求职简历优化专家，只输出严格JSON，用简体中文。`
- **返回落库**：`quality_score`（四维加权）、`dimensions`、`optimized_text`；`optimized_text` 为空时回退用原简历文本。

## 4. 场景二：定向优化 / 评估匹配分（L2 单 JD 匹配分）

**触发**：岗位卡片「评估 / 复评」→ `POST /api/jobs/score`、批量「补全 JD 并评估」→ `POST /api/jobs/score-batch`、定向优化 → `POST /api/resumes/optimize`（`mode=targeted`）、采集后自动打分（每批前 30 条有 JD 的岗位）。

```mermaid
flowchart TD
    A["岗位 applications：description 正文 + jd_keywords 标签"] --> D
    B["简历版本：目标绑定简历 → 未绑定取默认通用简历"] --> D
    C["岗位标题 / 公司名"] --> D
    D["取 JD 正文（<20 字 → 跳过 no_jd）<br/>简历正文（<20 字 → 跳过 empty_resume_text）"] --> E["算缓存 key<br/>sha256(job_url|resume_id|简历哈希|jd_hash(正文,标签))"]
    E --> F{"已有 match_score<br/>且 key 一致且 resume_id 一致<br/>且非强刷？"}
    F -->|"是"| G["直接用 match_breakdown_json<br/>0 次 LLM 调用"]
    F -->|"否"| H["拼 L2 提示词<br/>JD 前 4000 字 + 简历前 6000 字<br/>+ 公司/职位/技能标签一行"]
    H --> I["LLM 调用 1 次<br/>temperature=0.3"]
    I --> J["服务端四维加权：关键词30 经历30 技能25 优先15<br/>→ match_score"]
    J --> K["写 applications<br/>match_score / match_breakdown_json / match_at<br/>match_cache_key / resume_id"]
    K --> L["投递闸门：match_score ≥ 门槛（默认 80）才放行<br/>低于 → 409 below_threshold，需强制投递留痕"]
```

- **用到的技术**：sha256 内容哈希缓存、LLM 调用（0 或 1 次）、服务端固定权重加权、正则/字符串取正文、SQLite 读写。
- **发给 LLM 的内容**：公司名、职位名、技能标签一行（有则带）、JD 正文（≤ 4000 字）、简历正文（≤ 6000 字）。
- **不发给 LLM 的内容**：HR 信息、公司介绍、地址、相似职位、其它岗位、画像快照、历史投递记录。
- **示例 user prompt**（含本次新增的「技能标签」行）：

```text
你是求职匹配分析专家。对照以下简历与岗位要求，按四个维度分别给出 0-100 分、命中点、缺口与优化建议。

## 岗位信息
- 公司: 示例科技有限公司
- 职位: 高级后端开发工程师
- 技能标签: Python、FastAPI、K8s、Agent

## 职位要求（JD）
1. 负责 Python 后端服务开发，熟悉 FastAPI、K8s；
2. 三年以上服务端经验，有 Agent 项目经验优先。

## 求职者简历
王某某｜5 年 Python 后端开发经验
- 负责订单系统服务端开发，使用 FastAPI、MySQL、Redis；
- 参与 K8s 容器化迁移，接口平均响应时间从 300ms 降到 120ms；
- 熟悉 Agent 工具链搭建与 RAG 检索。

## 输出格式（严格JSON）
{
  "dimensions": {
    "keywords": {"score": 80, "hit": ["命中词"], "gap": ["缺失词"], "suggestion": "优化建议"},
    "experience": {"score": 75, "hit": ["相关经历"], "gap": ["经历缺口"], "suggestion": "优化建议"},
    "skills": {"score": 85, "hit": ["已覆盖技能"], "gap": ["必备技能缺口"], "suggestion": "优化建议"},
    "priority": {"score": 70, "hit": ["覆盖的加分项"], "gap": ["未覆盖加分项"], "suggestion": "优化建议"}
  },
  "summary": "一句话匹配结论",
  "rewrite_example": "一段针对本岗位的改写示例"
}

原则：不编造经历；分数与 hit/gap 必须相互一致；用简体中文。
```

- **system prompt**：`你是求职匹配分析专家，只输出严格JSON，用简体中文。`
- **结果示例**：`match_score = 80×0.30 + 75×0.30 + 85×0.25 + 70×0.15 = 78.25 → 78.3`（服务端算，不取模型总分）；四维明细、`summary`、`rewrite_example` 一起存 `match_breakdown_json`。
- **旧岗位**：已回洗（§2.5），多数有 `jd_keywords`；仍为空时提示词里没有「技能标签」那一行，其它完全一致。

## 5. 场景三：岗位画像快照 + 方向契合度（L3）

**触发**：目标岗位页「生成画像快照」→ `POST /api/profiles/generate`；或定时评估到期时（`web/scheduler.py` → `target_jobs.evaluate_target`）。

```mermaid
flowchart TD
    A["目标岗位：keyword / city / eval_cycle"] --> B["analyze_market<br/>limit=300, tech_only=True, city 过滤"]
    B --> C1["取含 JD 岗位（description > 50 字）"]
    C1 --> C2["标题黑名单 → 噪音剔除"]
    C2 --> C3["相关性：search_kw 命中 或 标题含词根"]
    C3 --> C4["方向过滤：require / exclude / keep 正则"]
    C4 --> C5["软件向过滤：行业词黑名单 + 领域词"]
    C5 --> D["技能词频：正文 parse_skills2（414 词 + 别名归一）<br/>+ jd_keywords 先剔福利/条件噪声再归一并入<br/>同一岗位去重后计数"]
    D --> E["快照：技能 top24（次数≥2）+ 覆盖率 + 分档（必备/常见/加分）+ 类别<br/>薪资中位数/分档 + 经验/学历分布 + 样本数"]
    E --> F{"样本 < 20？"}
    F -->|"是"| G["low_sample=1，报告写「不构成结论」"]
    F -->|"否"| H["正常快照（20–199 条写「建议 ≥200 条」）"]
    G --> I["写 role_profiles 快照"]
    H --> I
    I --> J{"有绑定简历 且 样本哈希/简历哈希未变？"}
    J -->|"缓存命中"| K["沿用旧 fit_score"]
    J -->|"否"| L["L3：只发画像摘要 + 简历<br/>LLM 1 次 → fit_score / strengths / gaps"]
    K --> M["渲染 report_markdown"]
    L --> M
```

- **用到的技术**：SQL 取数、字符串/正则过滤、词典匹配词频（414 词 + 别名归一，`Counter`）、平台标签噪声过滤、覆盖度分档与按类别分组、统计聚合、sha256 缓存、L3 LLM 调用 0 或 1 次。**仍然没用分词库**（理由见 §1.1）。
- **画像本身不调 LLM**：全部是本地统计。
- **L3 发给 LLM 的内容**：目标关键词、城市、样本数、TOP 技能覆盖率 JSON、薪资带 JSON、经验分布 JSON、学历分布 JSON、简历正文（≤ 5000 字）。**不发 JD 原文**。
- **示例 user prompt（L3）**：

```text
你是求职方向顾问。评估这份简历与目标方向画像的契合度。

## 目标方向
- 关键词: 后端开发
- 城市: 北京
- 样本数: 64
- TOP 技能覆盖率: [{"skill": "Python", "count": 41, "prevalence": 0.641, "category": "技术-开发", "tier": "必备"}, {"skill": "Kubernetes", "count": 22, "prevalence": 0.344, "category": "技术-部署/架构", "tier": "常见"}]
- 薪资带: {"n": 58, "n_total": 64, "lo_med": 22, "hi_med": 32, "dist": {"≤15K": 2, "15-25K": 30, "25-35K": 20, ">35K": 6}}
- 经验分布: [{"label": "3-5年", "count": 28, "ratio": 0.438}]
- 学历分布: [{"label": "本科", "count": 52, "ratio": 0.813}]

## 简历
王某某｜5 年 Python 后端开发经验，熟悉 FastAPI、K8s、Agent 工具链。

## 输出格式（严格JSON）
{
  "fit_score": 78,
  "strengths": ["契合点"],
  "gaps": ["与市场主流要求的差距"],
  "suggestion": "是否建议重做定向优化的判断依据"
}
用简体中文。
```

## 6. 场景四：周期评估报告

**触发**：每次画像快照生成后自动算差异（`evaluate_target`）；列表查看 `GET /api/eval-reports`。

```mermaid
flowchart LR
    A["本次快照 role_profiles"] --> C["diff_profiles（纯规则）"]
    B["同目标上一次快照"] --> C
    C --> D1["技能新增 / 消失"]
    C --> D2["覆盖率变化 ≥10 个百分点"]
    C --> D3["薪资中位数变化 ≥2K"]
    C --> D4["经验 / 学历分布变化 ≥10 个百分点"]
    D1 --> E{"新增≥2 或 覆盖率变化≥2 项<br/>或 薪资变化≥2K？"}
    D2 --> E
    D3 --> E
    D4 --> F
    E -->|"是"| G["significant=true<br/>建议重新定向优化"]
    E -->|"否"| H["变化在正常波动范围"]
    G --> I["render_report_markdown 拼 Markdown"]
    H --> I
    F --> I
```

- **用到的技术**：JSON 解析、集合差集、阈值比较、Markdown 字符串拼接。**不调 LLM**。
- **报告示例**（`report_markdown` 渲染结果）：

```markdown
# 岗位画像周期报告 — 后端开发（北京）

- 快照时间：2026-12-31 09:00:12
- 评估周期：weekly
- 样本数：64
- 样本提示：样本 64 条，建议达到 200 条以上时再下结论
- 薪资带中位数：22-32K（可解析 58 条）

## TOP 技能覆盖率

> 样本 64 条，建议达到 200 条以上时再下结论

### 技术-开发
- Python：41 条（覆盖率 64.1%，必备）
- Go：12 条（覆盖率 18.8%，加分）

### 技术-部署/架构
- Kubernetes：22 条（覆盖率 34.4%，常见）

## 与上次快照差异
- 结论：市场要求出现显著变化，建议重新做定向简历优化
- 新增技能：Agent、RAG
- 覆盖率变化：Kubernetes 22.0% → 34.4%
- 薪资带迁移：下限 +2.0K，上限 +3.0K
```

## 7. 本次改造的代码改动点

| 文件 | 改动 |
|---|---|
| `core/jd_text.py`（新增） | 纯函数：`clean_jd_text` 清洗正文、`extract_jd_from_lines` 行兜底、`normalize_keywords` / `fallback_keywords` / `finalize_keywords` / `parse_keywords` / `keywords_json` 管理技能标签 |
| `boss_firefox.py` | `fetch_detail` 新增 `_JD_BLOCK_JS` 区块/标签选择器与 `_HR_INFO_JS` HR 抽取（均为类常量，实机核对过真实 DOM，见 §2.6）；返回 `jd_text`、`jd_keywords`，`description` 为 `jd_text` 别名；整页兜底改用 `extract_jd_from_lines`（停词扩到 23 个，并剔除夹带的标签行） |
| `boss_state.py` | `applications` 增列 `jd_keywords TEXT DEFAULT ''`（兼容迁移）；`add_application` / `update_application_from_job` 写入逻辑（列表转 JSON 文本、空值不覆盖旧值） |
| `core/matcher.py` | 新增 `jd_hash(正文, 技能标签)`；`compute_match_breakdown` 新增可选参数 `jd_keywords`，有值时提示词加「技能标签」一行 |
| `web/target_jobs.py` | 打分时传 `jd_keywords` 并参与缓存 key；补 JD 后回写 `jd_keywords` |
| `web/routers/jobs.py` | `/api/jobs/fetch-details` 回写 `jd_keywords`，正文优先取 `jd_text` |
| `web/routers/resumes.py` | 定向优化读岗位 `jd_keywords`，传 L2 并参与缓存 key |
| `core/analyze.py` | `analyze_market` 技能词频并入 `jd_keywords`（与正文重复时只计一次；词典外标签归「招聘标签」类） |
| `core/analyze.py`（画像增强） | 词典 195→414 词（仍 9 类）；新增别名表 `SKILL_ALIASES` 与 `normalize_skill`，同一概念只计一次；新增 `is_skill_tag` 剔福利/条件类噪声标签；词频键改为规范写法（`PMP` 不再是小写 `pmp`） |
| `core/profile.py` | 快照技能加 `tier`（必备/常见/加分）；`TOP_SKILLS` 20→24；新增 `group_skills` 按类别分组；`sample_hint` 样本提示（<20 不构成结论、20–199 建议 ≥200 条）；`render_report_markdown` 按类别分组输出并带分档与样本提示 |
| `web/static/dashboard.html` | 画像卡片技能条按类别分组、显示分档小标签；样本徽标改为「样本不足，不做结论 / 建议 ≥200 条更稳」 |
| `tests/test_profile_skills.py`（新增） | 9 例：词典规模与别名可解析、别名归一、同概念只计一次、标签噪声过滤、别名标签合并词频、快照分档、分组顺序、报告分组与样本提示 |
| `tests/test_jd_split.py`（新增） | 13 例：清洗/停词与标题保留、关键词归一与兜底、假页面 `fetch_detail`（含标签行剔除）、库迁移与不覆盖、L2 提示词与缓存键、画像词频合并、真实 DOM 类名守护 |
| `core/jd_text.py`（回洗补充） | `clean_legacy_jd` 及 `_strip_legacy_tail` / `_looks_like_tag`（旧数据尾部裁剪与头部标签剥离）；`clean_jd_text` 起点定位只认头部短标题（正文中段「职位要求：」不截前文）；停词补资质行、NFKC 归一 |
| `scripts/clean-legacy-jd.py`（新增） | 旧库回洗脚本：预览默认、`--apply` 写库并备份、默认跳过已清洗（幂等）、`--force` 重跑、输出 `CLEAN_RESULT` JSON 汇总 |
| `tests/test_jd_legacy_clean.py`（新增） | 8 例：HR/猎头/在线尾裁剪、中段标题不截前文、仅标签无正文、拆行姓名、标签判定、资质行停词、脚本预览→写库→备份→幂等 |
| `core/job_status.py`（新增） | `parse_job_status` 纯函数：状态文本 / HTTP 404 / title「页面不存在」→ `active` / `closed` / `gone` / `''` |
| `boss_firefox.py`（关闭检测） | `_JOB_STATUS_JS` + `detect_job_status`；`fetch_detail` 返回 `job_status`，识别 `/web/user/` 跳登录为 `login_required` |
| `boss_automation.py`（关闭检测） | `apply_to_job` 投递前读状态：`closed`/`gone` 标库并返回 `{success: false, closed: true, job_status}`；`active` 顺带刷新 |
| `boss_state.py`（关闭检测） | `applications` 增列 `job_status` / `status_checked_at` / `closed_at`；`set_job_status`（首次关闭记 `closed_at`，恢复在招清空）；`list_jobs_for_status_recheck` |
| `web/target_jobs.py`（关闭检测） | `recheck_job_status`（方案 2：每批 ≤10、每日 ≤30、非手动间隔 1 小时）；`collect_target` 补 JD 顺带写状态 |
| `web/routers/jobs.py` / `web/routers/apply.py` / `web/scheduler.py`（关闭检测） | 新增 `POST /api/jobs/recheck-status`；`fetch-details` 回写状态；单投 `job_closed` → 409；调度每轮 tick 末尾跑回访 |
| `web/static/dashboard.html`（关闭检测） | 「已关闭 / 链接失效」灰标、已关闭不显示投递按钮、`job_closed` 即时标灰、「检测岗位状态」按钮 |
| `tests/test_job_status.py`（新增） | 8 例：状态解析、`closed_at` 置位/清空、回访候选筛选、假页面检测、投递拦截已关闭、回访写库与每日上限、登录失效停止、调度追加、payload 字段 |

## 8. 已知缺口与边界（未做 / 已核对项）

| 项 | 现状 | 影响 | 处理建议 |
|---|---|---|---|
| 补 JD 数量跟不上采集 | 采集入库上限 60，单次补 JD 上限 15、打分上限 30 | 单批新岗位里超出部分的 JD 暂空、无分数 | 用「补全 JD 并评估」按钮或等下一轮采集；后续可调高上限 |
| 目标岗位的 `jd_text` | 采集时不会把岗位 `jd_text` 写入 `target_roles.jd_text` | 定向优化选「目标岗位」带入的 JD 可能为空，需选具体岗位或手工粘贴 | 后续在采集入库时同步首个/最近一条 JD |
| 搜索页单条结果 | 不自动补 JD，只存卡片信息 | 搜索后直接点投递会被闸门 `not_evaluated` 拦住 | 点「评估 / 复评」自动补 JD 再打分 |
| 画像样本范围 | 全库含 JD 的岗位按方向/城市过滤，不是「本目标采集批次」 | 同一城市多个目标会共用样本 | 属当前口径；如需按目标隔离再加 `target_role_id` 过滤 |
| 详情页 DOM 选择器 | 已实机核对（§2.6）：`.job-sec-text` / `.job-keyword-list li` / `.job-boss-info` 命中并端到端跑通；未命中仍会退回行规则 + 词典兜底 | 页面若改版导致类名变化，自动退回兜底（行兜底会同时带标签行与 HR 行风险，已做标签剔除） | 改版后重跑一次实机核对并更新 `_JD_BLOCK_JS` / `_HR_INFO_JS` 与守护测试 |
| 未登录时的详情页 | `fetch_detail` 已识别 `/web/user/` 跳转并返回 `login_required`；回访遇到即停止并记 1 小时冷却；补 JD 路由记为失败原因 | 不会再把登录页当岗位页解析；登录过期时回访停在第 1 条，需重登后再点 | 遇频繁登录过期时到设置页重新扫码登录 |
| 岗位关闭后重新开放 | 标为 `closed` / `gone` 后不进回访候选；若岗位重新出现并被再次采集（搜索页再次出现 → 补 JD / 投递时读详情页）会改回 `active` 并清空 `closed_at` | 已关闭岗位的 JD 仍在画像样本里（口径：历史 JD 仍代表市场需求，不剔除） | 若要「仅统计在招岗位」的画像，再加 `job_status` 过滤（本轮未做） |
| 旧岗位数据 | 已用 `scripts/clean-legacy-jd.py` 回洗：正文清尾、补 `jd_keywords`（写库前自动备份；`--force` 可重跑） | 回洗后仍有 3 条正文过短且无词典命中、`jd_keywords` 为空（L2 不带标签行，不影响其它）；回洗不改历史打分，下次打分按新 `jd_hash` 重算 | 需要时人工补关键词或点「补全 JD」重抓 |
| LLM 调用健壮性 | `httpx` 单次 `timeout=120s`，无自动重试 | 偶发超时/限流会直接失败 | 属既有实现；批量打分已按单条失败跳过计入 `errors` |
| 画像词典召回 | 词典 414 词 + 别名表 + 平台标签兜底；没上分词库，也没上「模型抽新词」 | 词典外、平台又没打标签的新技能（新框架/冷门工具）画像看不到；平台标签里仍有约三分之一是词典外标签（部分粒度粗，如「企业内部技术项目管理」） | 要补召回可在每周期评估时让模型从新增 JD 抽候选词、人工确认后进词典（本次未做） |
| 画像样本量 | 当前目标武汉「项目经理，软件，AI」强相关样本 50 条（库内 350 条有 JD，过滤后 68 条武汉项目经理） | <200 条时覆盖率排序会抖，报告已写「建议达到 200 条以上」 | 分轮补 JD（每轮 ≤15 条、每天 30–50 条以内），别一次性冲量 |
| 经验分布失真 | 350 条有 JD 岗位里 295 条 `experience` 字段为空，个别值还混进整条岗位名 | 画像「经验要求分布」只基于约 15% 样本，参考意义弱 | 待查列表页卡片解析；短期可在报告里对该分布标注「基于 N 条有效值」（本轮未做） |

## 9. 预期效果（验收长啥样）

1. 新抓 / 新补抓的岗位：`description` 不含「公司介绍 / 工作地址 / 相似职位 / 招聘者 / BOSS 安全提示」等尾部文本，正文开头直接是职责或要求。
2. `jd_keywords` 为非空 JSON 数组（页面标签或词典兜底）；更新时空值不覆盖已有值。
3. L2 提示词中「岗位信息」下出现 `- 技能标签: …` 一行；修改关键词后缓存 key 变化，触发重评。
4. 画像快照的 TOP 技能里包含平台标签命中（词典外标签类别为「招聘标签」），同一岗位正文与标签重复只计一次。
5. 自动化验收：`tests/test_jd_split.py` 13 例 + `tests/test_jd_legacy_clean.py` 8 例 + `tests/test_profile_skills.py` 9 例 + `tests/test_job_status.py` 8 例通过，全量 `pytest -q`（110 passed / 6 skipped）与文档门禁 `scripts/check-docs.py` FAIL 0，`ruff check web/` 全过。
6. 旧数据回洗脚本可复跑：`python scripts/clean-legacy-jd.py` 预览显示「变更 0 / 跳过（已清洗）353」；`--apply` 先在库同目录生成 `boss_state.bak-<时间戳>.db` 备份。
7. 画像增强验收：词典 414 词、别名归一（K8s→Kubernetes、Golang→Go、llm→大模型、智能体→Agent）；平台标签「五险一金/双休/接受居家办公/驾驶证/无销售性质/计算机相关专业」不进词频；技能带「必备/常见/加分」并按类别分组；样本 50 条时报告写「建议达到 200 条以上时再下结论」。
8. 岗位关闭检测验收：详情页「招聘中 / 职位已关闭 / 404 页面不存在」分别判为 `active` / `closed` / `gone`；已关闭岗位投递被 409 `job_closed` 拦截并标灰；回访一批 ≤10 条、每日 ≤30 条；`tests/test_job_status.py` 8 例通过；隔离端到端回访 5 条写库正确（在招 3 / 已关闭 1 / 链接失效 1）。

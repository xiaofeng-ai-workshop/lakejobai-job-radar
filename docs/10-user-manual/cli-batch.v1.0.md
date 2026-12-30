---
target_doc: 10-user-manual/cli-batch.v1.0.md
category: guide
version: 1.0
status: ✅ 已生效
supersedes:
---

# CLI 批处理用法

> 状态：✅ 已生效
> 创建时间：2026-09-11
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。


> 适用：写定时任务 / 自动化脚本 / 跑日报 / Agent 离线批处理。
> 与 [cli-agent.md](cli-agent.v1.0.md)（实时调用）和 [web-console.md](web-console.v1.0.md)（人用）三足并立。

---

## 零、工作目录

**本节所有命令均在项目根目录执行**（包含 `pyproject.toml`、`cli/`、`web/` 的目录）。

```bash
cd lakejobai-job-radar
```

---

## ⚠️ 重要前提

CLI 批处理模式**不开浏览器**——所有浏览器操作经 Web 后端委托。Web 服务必须保持运行：

```bash
lakejob server --start --port 8010    # 首选 CLI 模式；后台启动，底层 = python -m web.main
# 等价 Python 命令（CLI 不可用时）：
# python -m web.main --port 8010
# Windows 也可双击项目根目录的 start.bat
```

**站点管理**（CLI 一行）：

```bash
lakejob server               # 查状态（running / not running）
lakejob server --stop        # 停止（精确杀 web.main 进程）
lakejob restart              # 重启（杀 + 起）
# Windows 一键：双击 stop.bat
```

- **浏览器单例锁**在 Web 进程内，CLI 提交任务若撞上 Web 操作会收到 **409 busy**
- **频率控制**：默认最小间隔 2s/操作（`browser_min_interval`），每日上限 200 次（`browser_daily_limit`）
- **写只走 Web**：CLI 不直接写 SQLite，避免与 Web 写者冲突

---

## 采集（替代旧 `match_report.py`）

旧 `match_report.py` 已在 P2 废弃。所有采集改走 `lakejob collect`：

```bash
# 搜索 + 自动补齐 JD 全文入库
lakejob collect "AI 测试" --city 武汉

# 不要自动补齐 JD（只看卡片信息，更快更省频率）
lakejob collect "AI 测试" --city 武汉 --no-details

# 一次跑多个 kw（逗号分隔）
lakejob collect "FDE,AI 测试" --city 武汉

# 指定条数（默认 20；每「城市×关键词」组合各采这么多）
lakejob collect "AI Agent" --city 广州 --count 30
```

**`lakejob collect` 整批计 1 次浏览器操作**——与 `search` 单批计 1 次口径一致。

---

## 报告生成

### 市场热词报告（无简历：纯 JD 统计）

```bash
# 默认：单 kw 隔离 + 软件向过滤
lakejob batch market-report --keywords FDE --city 武汉

# 一次跑多个 kw + 多个城市（输出多份报告）
lakejob batch market-report --keywords "FDE,AI 测试" --city "武汉,深圳"

# 包含非软件岗位（建筑/制造/金融/政务等）
lakejob batch market-report --keywords 项目经理 --city 武汉 --include-non-tech

# 不隔离 search_kw（看全库画像）
lakejob batch market-report --keywords FDE --city 武汉 --search-kw none
```

### 简历匹配报告（有简历：匹配度排序 + 关键词缺口）

```bash
# 整批匹配报告（默认读 settings 表中的简历）
lakejob batch match-report

# 只看单个 search_kw 方向（单 kw 隔离）
lakejob batch match-report --search-kw "AI 测试"

# 不隔离 search_kw，看全库
lakejob batch match-report --search-kw none

# 零成本模式（不调 AI，纯关键词覆盖分析）
lakejob batch match-report --keyword-only

# 只看最近 30 分钟内入库的岗位
lakejob batch match-report --only-new --new-since-minutes 30
```

### 报告输出

- 路径：项目 `reports/`
- 命名：`年-月-日-关键词（城市）[·软件向].md`
- 同名报告**直接覆盖**（重跑即最新；旧 append 模式已删除）
- 含八节：采集方法 / 市场画像 / 热门技能词 / 分类视图 / 岗位样本 / 方向弱相关 / 噪音 / 非软件

---

## 已知约定

| 约定 | 说明 |
|---|---|
| 单 kw 隔离 | 一份报告只分析自己那个 kw 的岗位，避免方向互相污染 |
| 宽词 ⊃ 窄词 | 跑 `项目经理` 会自动纳入 `AI项目经理`；反向不成立 |
| 软件向过滤 | 默认开启，CLI 只暴露 `--include-non-tech` 一个关闭开关 |
| AI 降级 | 未配 AI Key 时 `batch match-report` 自动降级为关键词覆盖；可显式 `--keyword-only` |
| 缓存 | LLM 打分缓存于 `.boss_profile/match_cache.json`，简历变更后自动失效 |

---

## 写 cron / automation_update

```bash
# 每天 9 点跑市场报告
0 9 * * *  cd /path/to/repo && lakejob batch market-report --keywords FDE --city 武汉 >> /var/log/lakejob.log 2>&1
```

自动化建议：
- 报告生成不需要 Web 实时（读 SQLite + core/report），但 `collect` 需要 Web
- 错峰跑：避开 9-11 点 / 14-16 点（Boss 风控敏感时段）
- 加 retry 逻辑：409 busy / 429 限流时 backoff 重试

---

## 已知限制

- `lakejob collect` 整批占一次浏览器锁、按 `fetch_detail` 内部 `pause(2,4)` 节流
- 详细 LLM 评分走 settings 表的 AI Key，未配则降级为关键词覆盖
- 老数据 `search_kw` 归类错位时，先跑 `python scripts/refine_search_kw.py --apply` 修正，再删旧报告重跑
- 软件向过滤的方向词黑名单见 `core/analyze.py` 的 `TECH_DIRECTION_*` 常量

---

## 进一步

- [docs/10-user-manual/web-console.v1.0.md](web-console.v1.0.md) — Web 控制台日常用法
- [docs/10-user-manual/cli-agent.v1.0.md](cli-agent.v1.0.md) — Agent / 实时调用
- [docs/30-spec/capability-matrix.v1.0.md](../30-spec/capability-matrix.v1.0.md) — 能力清单
- [docs/30-spec/call-surface-architecture.v1.0.md](../30-spec/call-surface-architecture.v1.0.md) — CLI / Web 适配器关系
- [docs/90-changelog.md](../90-changelog.md) — 历史变更（v4.2 含 `match_report.py` 诞生）

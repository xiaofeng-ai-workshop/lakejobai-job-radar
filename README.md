<div align="center">

# 🛰️ lakejobai-job-radar

### AI 驱动的 BOSS 直聘智能求职助手 · Web 控制台 + CLI

> 60+ 城市搜索 · 翻页扫描批量投递 · AI 接管聊天 · 自动交换微信/简历
> 简历优化 · 沟通建议 · HR 真实姓名/法人识别 · LLM 智能联动
> Web 端日常操作 · CLI 端供 AI Agent 调用

<br>

[![Python](https://img.shields.io/badge/Python-≥3.10-3776AB?logo=python&logoColor=white&style=for-the-badge)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-22c55e?style=for-the-badge)](LICENSE)
[![CLI](https://img.shields.io/badge/CLI-22_Commands-ec4899?style=for-the-badge)](docs/30-spec/capability-matrix.v1.0.md)
[![Web](https://img.shields.io/badge/Web-Dark_UI-8b5cf6?style=for-the-badge)](#-三大用法入口)
[![AI](https://img.shields.io/badge/AI-DeepSeek%20%7C%20OpenRouter%20%7C%20MiMo-3b82f6?style=for-the-badge)](#-ai-模型配置)
[![PRs Welcome](https://img.shields.io/badge/PRs-Welcome-brightgreen?style=for-the-badge)](https://github.com/xiaofeng-ai-workshop/lakejobai-job-radar/pulls)

<br>

**你是哪种读者？** → [docs/_board.md](docs/_board.md) 文档分流入口

</div>

---

## ⚠️ 合规边界

| | 边界 |
|---|------|
| ✅ | 仅用于**个人账号**求职辅助 |
| ✅ | 每日投递有**上限**（默认 15 条，可调） |
| ✅ | 风控触发时**自动冷却退避** |
| ❌ | 不得批量注册、商业采集、规避风控 |
| ❌ | 触发风控时立即停止自动化，回平台手动操作 |

---

## 💡 为什么用 lakejobai-job-radar

| 传统流程 | lakejobai-job-radar |
|---|---|
| 打开网页逐个搜索 | `lakejob search` 一行搜全国 |
| 手动翻页看薪资 | 福利筛选一键过滤双休五险一金 |
| 翻 5 页找 1 个合适的 | `lakejob scan-apply` 自动扫描多页 |
| 看到重复公司还投递 | 公司去重 + 中缀/后缀变体模糊匹配 |
| 不活跃 HR 的邀请浪费每日上限 | HR 活跃度抓取 + 自动跳过长期不活跃 |
| 逐一点「立即沟通」 | 一键批量投递 + 进度条 + 取消按钮 |
| 时刻盯手机回复 HR | AI 自动接管聊天（人格化 / 触发关键词） |
| HR 要微信/简历手动发 | 触发自动识别 + 走 BOSS 安全通道 |
| 不会写招呼语 | 智能模式：AI 读 JD + 简历优化 → 痛点话术 |
| 不知道 HR 要聊啥 | AI 沟通建议：冰破话题 / 避雷 / 跟进 / 引导面试 |
| 简历海投没回应 | AI 简历优化：JD 匹配差距 + 项目改写示例 |

**Web 控制台** 适合日常操作，**CLI** 适合 AI Agent / 脚本调用。两套界面共用同一套后端、同一份数据。

---

## 📦 安装

```bash
git clone https://github.com/xiaofeng-ai-workshop/lakejobai-job-radar.git
cd lakejobai-job-radar
pip install -e .
playwright install firefox
```

> `pip install -e .` 会同时安装 CLI 入口 `lakejob`；`playwright install firefox` 安装浏览器自动化内核。
> **Windows 用户注意**：cmd/PowerShell 不支持 `#` 行内注释，请勿照抄带注释的命令，分条执行即可。
> 若 `playwright install` 失败，参阅 [诊断与排障](#-诊断与排障)。

新手请读 **[📖 使用指南（Web 控制台）](docs/10-user-manual/web-console.v1.0.md)**：从安装、扫码登录到「指定城市+岗位采集 JD → 匹配度报告」的完整流程。

---

## 🚀 快速开始

> **工作目录**：以下命令全部在项目根目录（`lakejobai-job-radar/`）执行。

**1. 启动 Web 控制台**（三选一）

```bash
# 推荐：CLI 命令（后台启动，日志写 %TEMP%/web_main.log）
lakejob server --start --port 8010

# 等价：直接跑 Python 模块
python -m web.main --port 8010

# Windows 一键：双击项目根目录下的 start.bat
```

**站点管理（CLI 一行搞定）**

```bash
lakejob server --start --port 8010    # 启动（后台，端口 8010）
lakejob server                         # 查状态（运行中/未运行）
lakejob server --stop                  # 停止（精确杀 web.main 进程）
lakejob restart --port 8010            # 重启（杀+起）
```

> Windows 也可双击 `stop.bat` 一键停止（CLI + PowerShell 兜底）。

**2. 浏览器打开 `http://127.0.0.1:8010`**

- 「设置」页 → 点击「启动浏览器」→ 用手机 BOSS App 扫码登录
- 登录态保存在 `.boss_profile/`（已在 .gitignore），失效后到「设置」点「重新扫码登录」

**3. 配置 AI（可选）**：「设置」→ AI 模型配置 → 选平台 → 填 Key

**4. 搜索 → 一键投递**：搜索页 → 选城市 → 输关键词 → 一键投递

CLI 极简流程（均在项目根目录执行）：

```bash
$ lakejob search "AI Agent" --city 广州 --welfare "双休,五险一金"
$ lakejob collect "AI 测试" --city 武汉                       # 搜索 + 自动补齐 JD
$ lakejob batch market-report --keywords FDE --city 武汉      # 出市场报告
$ lakejob apply-batch                                          # 投递所有待投递
$ lakejob status                                               # 看浏览器+今日统计
```

**22 条命令清单**：[docs/30-spec/capability-matrix.v1.0.md](docs/30-spec/capability-matrix.v1.0.md)（按能力分组）· 运行时 `lakejob schema`

---

## 📚 三大用法入口

| 场景 | 文档 |
|---|---|
| 👤 日常 Web 投简历 / 看聊天 | [docs/10-user-manual/web-console.v1.0.md](docs/10-user-manual/web-console.v1.0.md) |
| 🤖 AI Agent 实时调用 CLI | [docs/10-user-manual/cli-agent.v1.0.md](docs/10-user-manual/cli-agent.v1.0.md) · [SKILL.md](SKILL.md) |
| ⏰ 定时任务 / 批处理 / 跑日报 | [docs/10-user-manual/cli-batch.v1.0.md](docs/10-user-manual/cli-batch.v1.0.md) |

**架构与能力**：
- [docs/30-spec/call-surface-architecture.v1.0.md](docs/30-spec/call-surface-architecture.v1.0.md) — Web / CLI 适配器拆分
- [docs/30-spec/architecture-reorg.v1.0.md](docs/30-spec/architecture-reorg.v1.0.md) — P0~P5 决策与 ADR
- [docs/30-spec/capability-matrix.v1.0.md](docs/30-spec/capability-matrix.v1.0.md) — 12 能力 × 22 命令矩阵（由注册表派生）
- [docs/30-spec/capability-inventory.v1.0.md](docs/30-spec/capability-inventory.v1.0.md) — 现有能力盘点

---

## 🤖 AI 模型配置

设置页选平台 → 自动填 Base URL 和模型列表 → 填 Key 即可。

| 平台 | 自动填充 |
|---|:---:|
| DeepSeek | ✅ |
| OpenRouter | ✅ |
| 小米 MiMo | ✅ |
| 自定义（任意 OpenAI 兼容 API） | — |

### 三个 AI 智能体

1. **AI 岗位分析**（`/api/jobs/analyze`）— 匹配度百分比 + 关键技能 + 差距建议 + 决策 + 风险点 + 建议问题
2. **AI 简历优化**（`/api/jobs/optimize-resume`）— JD 核心要求 + 匹配差距 + 项目改写示例 + 24h 缓存
3. **AI 沟通建议**（`/api/jobs/chat-suggestion`）— 冰破话题 + 避雷 + 跟进 + 引导面试 + 24h 缓存

智能招呼语模式：AI 读 JD + 自动注入简历优化结果 → 3 痛点 + 效果付费话术。提示词可在设置页自定义。

---

## 🏗️ 技术架构（概览）

```
Web 浏览器                  FastAPI (web/main.py)             BOSS 直聘
┌──────────┐  WebSocket   ┌───────────────────┐  Playwright  ┌────────┐
│dashboard │◄────────────►│  + core/*         │◄────────────►│zhipin  │
│  .html   │  HTTP/REST   │  (scrape/analyze  │  Firefox     │  .com  │
└──────────┘              │   report/config/  │              └────────┘
                          │   capabilities)   │
                  lakejob CLI ──► httpx ──► web.main:app (8010)
```

| 层级 | 选型 |
|---|---|
| 后端 | Python ≥ 3.10 + FastAPI |
| 浏览器 | Playwright + Firefox 持久化 Profile |
| 数据库 | SQLite (WAL + busy_timeout) |
| 前端 | 单文件 HTML + Vanilla JS + WebSocket（无构建无 CDN） |
| CLI | Click + httpx + JSON 信封 |
| AI | OpenAI Chat Completions 兼容 API |
| 风控绕开 | `page.evaluate(fetch)` 浏览器内调用，自动带 cookie/referer |

完整架构与决策：[docs/30-spec/](docs/30-spec/)

---

## 🔧 诊断与排障

```bash
lakejob doctor             # 一键诊断（环境/浏览器/DB/网络）
lakejob status             # 浏览器运行状态
```

| 问题 | 解决 |
|---|---|
| 端口被占用 | `lakejob server --start --port 8015`（或 `python -m web.main --port 8015`） |
| 浏览器启动失败 | `playwright install firefox --force` |
| 登录过期 | Web 设置页点「重新扫码登录」 |
| 搜索返回 500 | 浏览器未启动，先去设置页启动 |
| 搜索触发风控（code 37） | 浏览器内 fetch 已自动带 cookie；如仍触发，浏览器手动完成安全验证 |
| 卡片不显示法人 | 搜索后批量补抓逻辑已加；详情 API 中无 `legalPerson` 时会尝试公司页抓取 |
| AI 不回复 | 检查设置页 AI Key 是否保存 / Base URL 是否可访问 |
| HR 要简历无法自动点击 | `send_resume` 已改用 `innerText` 精确匹配 + 多重兜底 |
| 投递全部被跳过 | 检查公司去重/HR 不活跃过滤是否过严 |
| 报告里混进别的岗位的 JD | 老数据 `search_kw` 归类错，跑 `python scripts/refine_search_kw.py --apply` 后删旧报告重跑 |
| 重复发同一家公司 | 自动去重已开启，仍出现请检查公司名是否被规范化 |

---

## 🔒 隐私与数据

- 所有数据存储在本地 `.boss_profile/boss_state.db`，**不上传任何服务器**
- `.boss_profile/` 已在 `.gitignore` 中，请勿提交（内含登录态 Cookie，等同于账号凭证）
- API 不回显明文 AI Key（仅返回已配置标志）；CORS 仅允许本机来源
- AI Key 仅存储在本地 `settings` 表，**请勿在 issue / 截图里贴出**

---

## ⚠️ 免责声明

本项目仅供学习交流和个人求职辅助。使用请遵守 BOSS 直聘用户协议。因不当使用产生的后果由使用者自行承担。

---

## 📑 版本

包版本以 [`pyproject.toml`](pyproject.toml) 为**唯一来源**（运行时 `core.config.get_version()` 读取）。
完整变更历史：[docs/90-changelog.md](docs/90-changelog.md)

---

## 📑 许可证

[MIT](LICENSE)

## 🙏 致谢

- [can4hou6joeng4/boss-agent-cli](https://github.com/can4hou6joeng4/boss-agent-cli) — 设计灵感来源
- [Playwright](https://playwright.dev/) · [FastAPI](https://fastapi.tiangolo.com/) · [Click](https://click.palletsprojects.com/)

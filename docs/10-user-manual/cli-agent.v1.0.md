---
target_doc: 10-user-manual/cli-agent.v1.0.md
category: guide
version: 1.0
status: ✅ 已生效
supersedes:
---

# CLI 给 AI Agent 用

> 状态：✅ 已生效
> 创建时间：2026-09-11
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。


> 适用：写 AI Agent / 实时脚本想调用 lakejob CLI。批处理用法见 [cli-batch.md](cli-batch.v1.0.md)，人用 Web 控制台见 [web-console.md](web-console.v1.0.md)。

---

## 零、工作目录

**本节所有命令均在项目根目录执行**（包含 `pyproject.toml`、`cli/`、`web/` 的目录）。Agent 调用时也应在该目录下起子进程。

```bash
cd lakejobai-job-radar
```

---

## 入口与权威清单

- **本地开发入口**（WorkBuddy 等 Agent 装载）：[`SKILL.md`](../../SKILL.md) — Agent 调用约定、JSON 信封、错误处理、subprocess/Node/Shell 示例
- **命令清单（唯一真相源）**：**`lakejob schema`**（22 条命令，由 `core/capabilities.py` 实时生成，**不要硬编码**）
- **能力 × 调用面矩阵**：[docs/30-spec/capability-matrix.v1.0.md](../30-spec/capability-matrix.v1.0.md)
- **输出 JSON 信封**：`{"ok", "command", "data", "pagination", "error"}` —— 详见 SKILL.md「Output Contract」节

---

## 第一分钟

```bash
# 1. 后台服务必须先起来（首选 CLI 模式，底层 = python -m web.main；CLI 不自开浏览器）
lakejob server --start --port 8010
# 等价 Python 命令（CLI 不可用时）：
# python -m web.main --port 8010
# Windows 也可双击项目根目录的 start.bat（自动检查依赖 + 打开浏览器）

# 1.5 站点管理（如需重启/停止）
lakejob server               # 查状态（running / not running）
lakejob server --stop        # 停止（精确杀 web.main 进程）
lakejob restart              # 重启（杀 + 起）
# Windows 一键：双击 stop.bat

# 2. 检查环境
lakejob doctor

# 3. 获取最新工具清单（每次启动都建议拉一次）
lakejob schema

# 4. 检查登录
lakejob status
```

**完成标准**：
- `doctor` 返回 `ok=true`
- `schema` 返回 22 条命令（与 [能力矩阵](../30-spec/capability-matrix.v1.0.md) 一致）
- `status` 返回 `browser_running: true`

**如 `browser_running: false`**：提示用户在浏览器打开 `http://127.0.0.1:8010`，设置页启动浏览器并扫码登录。

---

## 核心求职闭环

```bash
# 1. 搜索岗位
lakejob search "AI Agent" --city 广州 --welfare "双休,五险一金"

# 2. 看库中岗位（pending = 待投递）
lakejob jobs --status pending --limit 20

# 3. AI 分析某个岗位匹配度
lakejob analyze <job_url> --title "AI开发工程师"

# 4. 收藏感兴趣的岗位
lakejob shortlist add --job-url <job_url> --title "AI开发"

# 5. 投递（单条 / 批量）
lakejob apply <job_url>
lakejob apply-batch

# 6. 看 HR 会话 + 手动发消息
lakejob conversations
lakejob send <conv_id> --msg "你好"

# 7. 看投递漏斗
lakejob stats
```

---

## 错误处理速查

| `ok=false` 信号 | 含义 | Agent 动作 |
|---|---|---|
| HTTP 503 | 服务未启动 | 提示用户启动 `lakejob server --start --port 8010`（参见上文 First Minute） |
| HTTP 500 | 浏览器未登录 | 提示用户到 `http://127.0.0.1:8010` 设置页扫码 |
| HTTP 409 | 浏览器锁忙（与 Web 操作冲突） | 等待或让用户先停 Web 操作 |
| HTTP 429 | 今日上限 / 浏览器频率限流 | 等次日或调 settings 表的 `browser_daily_limit` |
| HTTP 404 | 资源不存在 | 确认参数（url/conv_id）正确 |

**注意**：CLI 端是 HTTP 客户端，**所有状态码来自 Web 后端**，不要去检查 CLI 进程。

---

## 调用示例

参见 [`SKILL.md`](../../SKILL.md) 的「Agent Integration Examples」节（subprocess / Node.js / Shell 三种）。

Python 极简：
```python
import subprocess, json
r = json.loads(subprocess.run(["lakejob", "search", "AI Agent", "--city", "北京"], capture_output=True, text=True).stdout)
if r["ok"]:
    for job in r["data"]:
        print(job["title"], job["company"], job["salary"])
```

---

## 安全与合规

- 每日投递上限默认 15 条（settings 表 `daily_apply_limit` 可调）
- 浏览器操作锁强制串行，频率由 `browser_min_interval`（默认 2s）控制
- **不要用 `while true` 循环投递**——频率控制会拒，触发风控
- 账号触发风控时立即停止，提示用户回 BOSS 平台手动操作
- AI 回复内容由设置中的简历摘要和风格决定，**Agent 无法在调用时修改**

---

## 与 SKILL.md 的关系

- **SKILL.md**：WorkBuddy / Agent 装载时的"技能定义文件"，包含 JSON 信封、错误处理、调用示例
- **本文档**：补充 SKILL.md 没覆盖的能力背景（频率控制、与 Web 的并发关系、与批处理的区分）
- **两者不重复维护**——SKILL.md 段由 `core/capabilities.py` 派生；本文档说明 SKILL.md 没说的"为什么"

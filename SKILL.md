# lakejobai-job-radar

> AI Agent 专用的 BOSS 直聘自动化工具。CLI 提供 **22 条命令**（由 `core/capabilities.py` 实时生成，**不要硬编码** —— 运行 `lakejob schema` 获取最新），stdout JSON 信封，Agent 友好。
>
> P4 文档归树后，命令段不再手抄。权威清单：
> - 运行时：`lakejob schema`
> - 快照版：[docs/30-spec/capability-matrix.v1.0.md](docs/30-spec/capability-matrix.v1.0.md)（16 能力 × 22 命令矩阵）

## Install

```bash
git clone https://github.com/xiaofeng-ai-workshop/lakejobai-job-radar.git
cd lakejobai-job-radar          # 后续命令均在此目录执行
pip install -e .
python -m playwright install firefox
```

## 工作目录

**所有 `lakejob` 命令均在项目根目录执行**。Web 服务管理（CLI 一行搞定）：

```bash
lakejob server --start --port 8010    # 启动后台（首选；底层 = python -m web.main）
lakejob server                         # 查状态（运行中/未运行）
lakejob server --stop                  # 停止（精确杀 web.main 进程）
lakejob restart --port 8010            # 重启
```

等价 Python 命令：`python -m web.main --port 8010`（前台运行，Ctrl+C 停）。
Windows 一键封装：双击 `start.bat`（启动）/ `stop.bat`（停止）。

## First Minute

按顺序跑，不需要先读完 README：

```bash
lakejob server --start --port 8010 &   # 启动后台服务（首选 CLI 模式；底层 = python -m web.main）
# 等价 Python 命令（CLI 不可用时）：
# python -m web.main --port 8010
lakejob doctor                         # 环境诊断
lakejob schema                         # 获取工具清单
lakejob status                         # 检查登录态
```

完成标准：
- `lakejob doctor` 返回 `ok=true`
- `lakejob schema` 返回 22 个可用命令（与 [能力矩阵](docs/30-spec/capability-matrix.v1.0.md) 一致）
- `lakejob status` 返回 `browser_running: true`

**如 `browser_running: false`**：提示用户在浏览器打开 `http://127.0.0.1:8010`，设置页启动浏览器并扫码登录。

---

## Core Loop（核心求职闭环）

```bash
# 1. 搜索岗位
lakejob search "AI Agent" --city 广州 --welfare "双休,五险一金"

# 2. 查看岗位列表
lakejob jobs --status pending --limit 20

# 3. AI 分析某个岗位匹配度
lakejob analyze <job_url> --title "AI开发工程师"

# 4. 收藏感兴趣的岗位
lakejob shortlist add --job-url <job_url> --title "AI开发"

# 5. 批量投递
lakejob apply-batch

# 6. 查看投递漏斗
lakejob stats
```

---

## Commands Reference

> ⚠️ **命令清单不再手抄**。权威源是 [`core/capabilities.py`](core/capabilities.py) 的注册表。
>
> 获取最新命令清单：
> ```bash
> lakejob schema            # 22 条命令 JSON，由注册表实时生成
> ```
>
> 快照版（按能力分组，含 Web/CLI 可用性）：[docs/30-spec/capability-matrix.v1.0.md](docs/30-spec/capability-matrix.v1.0.md)
>
> 命令数演化（防止"三处漂移"）：
> - P0 末：20 命令
> - P2 后：+3（collect / batch market-report / batch match-report）= 23
> - P3 后：-1（smart-send 死链下架）= 22
> - D2 走了一个来回：先 -2（server / restart 下架）后撤回 +2（底层改 `python -m web.main`），净 0 = **22**

---


---

## Output Contract

所有命令 stdout 统一 JSON 信封：

```json
{
  "ok": true,
  "command": "search",
  "data": [
    {
      "title": "AI开发工程师",
      "company": "XX科技",
      "salary": "15-25K",
      "city": "广州",
      "experience": "3-5年",
      "job_url": "https://www.zhipin.com/job_detail/xxx.html",
      "status": "pending"
    }
  ],
  "pagination": { "page": 1, "has_more": true, "total": 15 },
  "error": null
}
```

**约定：**
- `stdout` → 仅 JSON 数据
- `stderr` → 日志和进度
- exit `0` → `ok=true`
- exit `1` → `ok=false`，读取 `error` 字段

---

## Error Handling

| `ok` | 状态 | Agent 动作 |
|------|------|-----------|
| `true` | 成功 | 读取 `data`，按 `pagination` 翻页 |
| `false` + HTTP 503 | 服务未启动 | 提示用户启动 `lakejob server --start --port 8010`（参见上文 First Minute） |
| `false` + 500 | 浏览器未登录 | 提示用户登录 `http://127.0.0.1:8010` |
| `false` + 429 | 今日上限 | 告知用户，等待次日 |
| `false` + 404 | 资源不存在 | 确认参数正确 |

---

## Agent Integration Examples

### subprocess 调用（Python）

```python
import subprocess, json

def lakejob_cmd(*args):
    result = subprocess.run(["lakejob"] + list(args), capture_output=True, text=True)
    return json.loads(result.stdout)

# 搜索
r = lakejob_cmd("search", "AI Agent", "--city", "北京")
if r["ok"]:
    jobs = r["data"]
    print(f"找到 {r['total']} 个岗位")

# 诊断
r = lakejob_cmd("doctor")
print("环境OK" if r["ok"] else f"问题: {r['checks']}")
```

### Node.js / TypeScript

```typescript
import { execSync } from 'child_process';

function lakejob(...args: string[]) {
  const stdout = execSync(`lakejob ${args.join(' ')}`).toString();
  return JSON.parse(stdout);
}

const result = lakejob('search', 'Golang', '--city', '广州');
console.log(`找到 ${result.total} 个岗位`);
```

### Shell

```bash
result=$(lakejob search "Golang" --city 北京)
if echo "$result" | python3 -c "import sys,json; d=json.load(sys.stdin); sys.exit(0 if d['ok'] else 1)"; then
  echo "搜索成功"
fi
```

---

## Safety & Compliance

> ⚠️ 本工具直接操作 BOSS 直聘账号，Agent 调用时请注意：

- 每日投递上限默认 15 条，超限返回 429
- 投递频率内置随机延迟，不要禁用
- **不要用 `while true` 循环投递**
- 账号触发风控时：立即停止，提示用户回平台手动操作
- AI 回复内容由设置中的简历摘要和风格决定，Agent 无法修改

---

## Agent Rule Template

在你的 AI Agent 规则文件（如 opencode 的 AGENTS.md）中添加：

```markdown
当用户要求搜索职位、投递岗位、查看聊天等 BOSS 直聘操作时：
1. 先运行 `lakejob doctor` 检查环境
2. 若 `browser_running: false`，提示用户在浏览器登录
3. 运行 `lakejob schema` 获取最新工具列表（不要硬编码命令）
4. 根据用户意图调用对应命令
5. 解析 stdout JSON，检查 `ok` 字段
6. `ok=false` 时读取错误信息，给出可操作建议
```

---

## License

MIT

---
target_doc: 10-user-manual/contributing.v1.0.md
category: guide
version: 1.0
status: ✅ 已生效
supersedes:
---

# Contributing

> 状态：✅ 已生效
> 创建时间：2026-09-11
> 更新时间：2026-12-30
> 关联规范：`DOC-GOVERNANCE.md` 指向的项目适配层；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读取。


## Development Setup

```bash
git clone https://github.com/xiaofeng-ai-workshop/lakejobai-job-radar.git
cd lakejobai-job-radar
pip install -e ".[dev]"
python -m playwright install firefox
```

## Code Style

- Python: follow PEP 8, max line length 120
- HTML/CSS/JS: single file dashboard, keep it readable
- Use `ruff` for linting: `ruff check .`
- No comments unless necessary

## Pull Request Flow

1. Fork the repo
2. Create a feature branch: `git checkout -b feat/my-feature`
3. Make changes and test locally
4. Push and open PR against `main`

## Project Conventions

- All Python code is flat (no src-layout for the main modules)
- CLI module lives in `cli/`（P5 从 `lakejob_cli/` 搬过来；pyproject.toml console_script 同步改为 `cli.cli:main`）
- Database migrations are manual ALTER TABLE in `init_db()`
- Frontend is a single HTML file with inline CSS/JS
- API returns JSON, CLI outputs JSON envelope

## Testing

```bash
# Manual testing: start server and use web console（首选 CLI 模式，底层 = python -m web.main）
lakejob server --start --port 8010
# 等价 Python 命令：
# python -m web.main --port 8010

# CLI testing
lakejob status
lakejob search "AI Agent" --city 北京
```

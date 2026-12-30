# 文档治理指针（DOC-GOVERNANCE）

> 本文件是「指针」而非规范本身：它指向当前生效的文档治理规范，确保跨会话 AI 与协作者都能找到权威来源。
> 创建时间：2026-12-30
> 更新时间：2026-12-30

## 现行规范

- 规范文档：`docs/30-spec/doc-governance.v1.0.md`（项目适配层：本地化条款权威）；通用细则按 `doc-governance` skill 的 `SKILL.md` 路由表读 12 册（不写死绝对路径，以本机 skill 实际安装位置为准）
- 状态：✅ 已生效
- 版本：适配层 v1.0（目录结构 v3 / 规范 v6）；skill 发布版本见其 `SKILL.md`

## 看板（唯一权威索引，由元数据生成）

- `docs/_board.md`（由 `scripts/check-docs.py` 依据各文档 front-matter 生成，替代旧 `docs/README.md`）
- 变更 / 状态看板另见 `docs/90-changelog.md`（category: meta）

## 执行纪律

- 任何文档改动前，先读本指针 → 读项目适配层 → 读看板，以当前生效版为准。
- 无明确授权，禁止增删改文档 / 脚本。
- 看板与状态只由 front-matter / 元数据生成，不手编。
- 提交前跑 `python scripts/check-docs.py --root . --docs docs`，FAIL 须为 0；按业务线隔离提交，禁 `git add .`。

## 模式判定

- 项目尚无规范、首次搭建 → 模式 A：按 `references/greenfield.md` 建骨架，落 `docs/30-spec/doc-governance.v1.0.md` 项目适配层，根指针指向它。
- 项目已有现行规范 → 模式 B（本项目当前态）：以本指针指向的项目适配层为本地化条款权威，通用细则按 skill 路由表按需读取。

## 未安装本 skill 的环境

若项目需分发给未安装 `doc-governance` skill 的环境（如独立 clone 的仓库）：

1. 随项目一起分发 skill 包，或把 12 册作为项目外的**只读快照**保管；不在 `docs/30-spec/doc-governance.v1.0.md` 复述通用细则；
2. 项目内 `docs/30-spec/doc-governance.v1.0.md` 仍为项目适配层（只含本地化条款），根指针指向它不变；
3. 安装 skill 后按 `SKILL.md` 路由表按需读取 12 册。**不得把 12 册全文粘回项目适配层**——`check-docs.py` 的 §4.2-19 会拦下体量膨胀或通用章节复述。

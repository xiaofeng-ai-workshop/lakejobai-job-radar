#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公共常量与纯数据工具：目录映射、四态、front-matter 解析、slug 与看板行。

不含任何扫描、判级、归档或输出逻辑，供其余模块共享，避免隐式全局状态。
"""
import os
import re

# §2.1 category ↔ 目录映射（v3 结构，12 类）
# 键为 docs/ 下的一级目录（或 journal/ 下的二级路径），值为期望 category。
DIR_CATEGORY = {
    "00-quick-start": "guide",
    "10-user-manual": "guide",
    "20-design": "design",
    "30-spec": "spec",
    "40-requirement": "requirement",
    "50-solution": "solution",
    "60-task": "task",
    "70-test": "test",
    "reference": "reference",
    "journal/issues": "issue",
    "journal/meetings": "meeting",
    "journal/retros": "retro",
}
# docs/ 根级约定名文件（豁免 .vN.M，仍须 category）
ROOT_DOC_CATEGORY = {
    "glossary.md": "guide",
    "90-changelog.md": "meta",
}
ALLOWED = set(list(DIR_CATEGORY.values()) + list(ROOT_DOC_CATEGORY.values()))
REQUIRED_FIELDS = ("target_doc", "category", "version", "status", "supersedes")

# 归档区：docs/archive/<原分类目录>/<分组键>/ 下只豁免「目录↔category」，其余校验照跑
ARCHIVE_DIR = "archive"
# evidence/ 旁路区：用完即弃、全量 gitignore，整个目录不参与受管文档校验
EVIDENCE_DIR = "evidence"
# 可选目录：缺失/为空仅 WARNING，不卡门禁（§4.2-8）
OPTIONAL_DIRS = [
    "20-design", "30-spec", "40-requirement", "70-test", "reference",
    "journal/issues", "journal/meetings", "journal/retros",
]
# 必选目录：缺失即 FAIL（§4.2-8）
REQUIRED_DIRS = ["00-quick-start", "10-user-manual", "50-solution", "60-task"]

# §4.2-15 / -16 按类型规则表：键为 12 类 category，值为该类的结构规则元组
# 规则形式：("heading", (标题关键词,), 规则编号, 提示) / ("columns", (表头列名,), 规则编号, 提示)
# 规则表与校验逻辑分离；归档件豁免历史留档回溯（见 checks.py）。
TYPE_RULES = {
    "guide": (),
    "design": (
        ("heading", ("背景", "动机", "问题"), "§4.2-17 design 缺背景",
         "设计文档须含「背景 / 问题 / 动机」章节"),
    ),
    "spec": (),
    "requirement": (
        ("heading", ("背景", "前提"), "§4.2-18 requirement 缺背景",
         "需求文档须含「背景 / 前提」章节"),
        ("heading", ("需求", "验收"), "§4.2-18 requirement 缺需求",
         "需求文档须含「需求 / 验收」章节"),
    ),
    "solution": (
        ("heading", ("预期效果", "验收标准", "验收长啥样", "怎么算完成"), "§4.2-15 solution 缺预期效果",
         "方案须含「预期效果 / 验收长啥样」章节（门禁：无预期效果不得进任务层）"),
    ),
    "task": (
        ("columns", ("内容", "完成标准", "验证标准"), "§4.2-16 task 缺列",
         "任务表须含「内容 / 完成标准 / 验证标准」三列（内容/完成/验证三列齐全）"),
    ),
    "test": (),
    "reference": (),
    "issue": (),
    "meeting": (),
    "retro": (),
    "meta": (),
}
TASK_COL_RE = {
    "内容": re.compile(r'内容|工作项|任务描述'),
    "完成标准": re.compile(r'完成标准|完成条件|Done'),
    "验证标准": re.compile(r'验证标准|验收标准|验证方式'),
}
# 判级后给执行者的「建议同步文档」清单（§3.5 变更→同步矩阵的机器速查版）
SYNC_SUGGESTIONS = {
    "light": ("90-changelog.md（按需）", "_board.md（脚本自动刷新）"),
    "standard": ("对应需求/方案/任务/用户手册文档", "90-changelog.md", "_board.md（脚本自动刷新）"),
    "full": ("20-design/ 或 30-spec/ 对应设计/规范文档", "受影响的方案与任务",
             "90-changelog.md", "_board.md（脚本自动刷新）"),
}

# 生成物 / 模板：跳过或不参与部分校验
SKIP_FILES = {"_board.md"}
TEMPLATE_FILE = "_template.md"
INFRA_ROOT = {"DOC-GOVERNANCE.md"}

# 四态（唯一终态 = 归档）；emoji 与文字须一一对应，见 normalize_status
STATES_EMOJI = ["\U0001F4DD", "\u23F3", "\u2705", "\u26D4"]
STATE_LABELS = ["草稿", "待拍板", "已生效", "归档"]
ARCHIVED = "归档"
# 两段式版本号
VERSIONED_NAME_RE = re.compile(r'^.+\.v\d+\.\d+\.md$')
VERSION_FM_RE = re.compile(r'^\d+\.\d+$')
# product_version：三段式 N.N.N，选填，缺省 0.0.1
PRODUCT_VERSION_RE = re.compile(r'^\d+\.\d+\.\d+$')

# §4.2-19 项目适配层体检：防止通用 12 册全文粘回项目适配层造成双份维护与语义漂移
ADAPTER_DOC = "30-spec/doc-governance.v1.0.md"
ADAPTER_MAX_BYTES = 16000
ADAPTER_COPY_MARKERS = ("## 0. 目的", "## 1. 核心模型", "## 2. A 信息架构", "## 4. C 验证规则")

# 反模式：plan 内嵌任务表（FAIL）
PLAN_TASK_TABLE = re.compile(r'^\s*\|\s*T\d+\s*\|', re.M)
# 归档原因：正文状态块必须有一行「> 归档原因：…」
ARCHIVE_REASON = re.compile(r'^\s*>\s*归档原因\s*[:：]', re.M)
ARCHIVE_LAUNCH_REASON = "> 归档原因：方案与任务均已生效落地"

# 分级：自动判级只看改动路径与是否新建受管文档
LEVELS = ("light", "standard", "full")
LEVEL_FULL_DIRS = ("20-design", "30-spec")
LEVEL_DOC_DIRS = ("40-requirement", "50-solution", "60-task", "10-user-manual")
LEVEL_CHANGELOG = "90-changelog.md"
# 自动归档适用的二级分组目录（顶层分类 → 受管文档）
GROUPED_DIRS = ("40-requirement", "50-solution", "60-task", "10-user-manual", "70-test")


def parse_front_matter(text):
    """极简 front-matter 解析：取首个 --- 与下一个 --- 之间的键值。"""
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    block = text[3:end]
    fm = {}
    for line in block.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        k, v = line.split(":", 1)
        fm[k.strip()] = v.strip()
    return fm


def load_spec_markers(script_dir):
    """读取非 spec 层禁止出现的架构段标记；文件不存在则返回空（跳过该检查）。"""
    p = os.path.join(script_dir, "spec-only-markers.txt")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]


def is_archived(rel):
    """路径是否位于归档区（docs/archive/<原分类目录>/<分组键>/...）。"""
    return rel.split("/")[0] == ARCHIVE_DIR


def is_evidence(rel):
    """路径是否位于 evidence/ 旁路区（用完即弃、不参与校验）。"""
    return rel.split("/")[0] == EVIDENCE_DIR


def is_journal(rel):
    """路径是否位于 journal/ 旁路区（只增不改、不进看板）。"""
    return rel.split("/")[0] == "journal"


def normalize_status(value):
    """把 front-matter 的 status 值规整为四态标签（允许带/不带 emoji、带/不带空格、允许尾注）。

    emoji 与文字必须**同时**对应：仅当值只有裸 emoji（如 `⛔`）时按 emoji 判定；四态之外的值一律非法，返回 None。
    """
    if value is None:
        return None
    s = str(value).strip().strip('"').strip("'").strip()
    if not s:
        return None
    for emoji, label in zip(STATES_EMOJI, STATE_LABELS):
        if emoji in s:
            rest = s.replace(emoji, "").strip()
            if not rest:
                return label
            if rest.startswith(label):
                return label
            return None
    for label in STATE_LABELS:
        if s.startswith(label):
            return label
    return None


def _slug(fname):
    """从两段式 `<slug>.vN.M.md` 提取 slug；无版本号的约定名文件取去扩展名的文件名。"""
    m = re.match(r'^(.*)\.v\d+\.\d+\.md$', fname)
    return m.group(1) if m else re.sub(r'\.md$', '', fname)


def _row(rel, fm, text):
    """看板行：status 只取自 front-matter（当前态）；正文状态块与正文 emoji 一律不参与。"""
    return (rel, fm.get("category", "—"),
            normalize_status(fm.get("status")) or "—",
            fm.get("target_doc", "—"))

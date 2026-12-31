# -*- coding: utf-8 -*-
"""JD 正文清洗与技能标签归一（采集层与消费层共用的纯函数）。

口径（方案 §JD 拆分）：
- 正文 `jd_text` 只保留岗位职责/要求部分，尾部公司介绍、工作地址、相似职位、HR/招聘者等一律截掉；
- 技能标签 `jd_keywords` 优先取详情页标签区，取不到时用技能词典（SKILL_MAP_V2）从正文兜底提取；
- 不做中文分词：技能匹配一直是「词典 + 正则词边界 / 中文子串」，本模块沿用同一口径；
- 历史数据：`clean_legacy_jd` 供一次性脚本 `scripts/clean-legacy-jd.py` 回洗旧库，
  按旧抓取文本的形态（头部标签行 + 正文 + 尾部 HR/猎头残留）拆回正文与关键词。
"""

import json
import re
import unicodedata

# 正文结束标记（按行首匹配，归一化去掉空白与冒号后比较）。
# 前 4 个是历史停词，其余为详情页尾部区块：地址、公司信息、相似职位、招聘者等。
STOP_MARKERS = (
    "公司介绍",
    "公司简介",
    "工商信息",
    "BOSS安全提示",
    "安全提示",
    "竞争力分析",
    "工作地址",
    "上班地址",
    "公司地址",
    "办公地址",
    "公司信息",
    "企业信息",
    "企业简介",
    "相似职位",
    "推荐职位",
    "相关职位",
    "看过该职位的人还看了",
    "公司环境",
    "公司主页",
    "面试评价",
    "职位发布者",
    "招聘者",
    "举报",
    "认证资质",
    "人力资源服务许可证",
    "劳务派遣经营许可证",
)

# 纯标题行：清洗时丢弃（正文内容本身保留）
_HEADING_ONLY = {
    "职位描述",
    "岗位职责",
    "职位要求",
    "岗位要求",
    "工作内容",
    "工作职责",
    "岗位描述",
    "岗位介绍",
    "职位介绍",
    "任职要求",
    "任职资格",
    "加分项",
    "我们提供",
}

# 只在页面层面重复的区块标题（真实详情页 <h3>职位描述</h3>）才丢；
# 「岗位职责：」「任职要求：」是正文结构小节，保留给模型做职责/要求分段。
_PAGE_TITLE_HEADINGS = {"职位描述"}

_LEADING_BULLET_RE = re.compile(r"^[\s\-•·●▪◦>＞*]+")
_TRAILING_PUNCT = " \t\r\n:：;；。，,、"
_KEYWORD_SPLIT_RE = re.compile(r"[,，、;；/|\n]+")

KEYWORDS_MAX = 20      # jd_keywords 归一化后的上限
KEYWORDS_FALLBACK_MAX = 15  # 词典兜底提取上限


def _compact(line: str) -> str:
    # 页面里常见康熙部首替代字（⼯/⽬/⾏），NFKC 归一后再比对停词与标题
    return re.sub(r"[\s:：]+", "", unicodedata.normalize("NFKC", line or ""))


def _hit_stop(line: str) -> bool:
    compact = _compact(line)
    return any(compact.startswith(_compact(m)) for m in STOP_MARKERS)


def _is_heading(line: str) -> bool:
    compact = _compact(line).rstrip(":：")
    return compact in _HEADING_ONLY


def _is_page_title(line: str) -> bool:
    return _compact(line).rstrip(":：") in _PAGE_TITLE_HEADINGS


def clean_jd_text(raw: str) -> str:
    """把详情页抓到的候选正文清洗成纯 JD 正文。

    - 逐行 strip、丢空行；
    - 首行到第一个正文起始标题（职位描述/岗位职责/职位要求…）之前的头部行丢弃；
      若整段没有标题行（如已经是正文容器文本），保留全部；
    - 遇到停词行（公司介绍/工作地址/相似职位/招聘者…）立即截断；
    - 页面区块标题行（"职位描述"）丢弃；「岗位职责：」「任职要求：」等小节标题保留。
    """
    lines = [ln.strip() for ln in (raw or "").replace("\r", "\n").split("\n")]
    lines = [ln for ln in lines if ln]
    if not lines:
        return ""
    for i, ln in enumerate(lines[:6]):
        if ("职位描述" in ln or "岗位职责" in ln or "职位要求" in ln) and len(_compact(ln)) <= 12:
            # 前面已经有正文样长行，说明这是正文中段的小标题，不能当文档起点截前文
            if any(len(_compact(prev)) > 12 for prev in lines[:i]):
                break
            lines = lines[i:]
            break
    out = []
    for ln in lines:
        if _hit_stop(ln):
            break
        if _is_page_title(ln):
            continue
        out.append(ln)
    return "\n".join(out).strip()


def extract_jd_from_lines(lines) -> str:
    """行兜底：全页文本里从「职位描述/岗位职责」行开始收集，遇停词/尾部行截断。"""
    collected = []
    capture = False
    for line in lines or []:
        ln = (line or "").strip()
        if not ln:
            continue
        if not capture:
            if "职位描述" in ln or "岗位职责" in ln or "职位要求" in ln:
                capture = True
            continue
        if _hit_stop(ln):
            break
        if _is_page_title(ln):
            continue
        collected.append(ln)
    return "\n".join(collected).strip()


def normalize_keywords(raw, limit: int = KEYWORDS_MAX) -> list:
    """把页面标签/JSON 文本/列表归一化为干净的技能标签列表（去重、限长、限量）。"""
    items = []
    if isinstance(raw, str):
        text = raw.strip()
        if text.startswith("["):
            try:
                parsed = json.loads(text)
                items = parsed if isinstance(parsed, list) else []
            except (TypeError, ValueError):
                items = _KEYWORD_SPLIT_RE.split(text)
        else:
            items = _KEYWORD_SPLIT_RE.split(text) if text else []
    elif isinstance(raw, (list, tuple, set)):
        items = list(raw)
    seen = set()
    out = []
    for item in items:
        if item is None:
            continue
        s = _LEADING_BULLET_RE.sub("", str(item)).strip().strip(_TRAILING_PUNCT)
        if not s or len(s) > 24:
            continue
        if _hit_stop(s) or _is_heading(s):
            continue
        key = s.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
        if len(out) >= limit:
            break
    return out


def fallback_keywords(jd_text: str, limit: int = KEYWORDS_FALLBACK_MAX) -> list:
    """词典兜底：用 core.analyze 的技能词典按首次出现顺序提取技能标签。"""
    text = (jd_text or "").strip()
    if not text:
        return []
    from core.analyze import parse_skills2  # 延迟导入，避免采集脚本加载分析层

    hits = []
    for _, skills in parse_skills2(text).items():
        hits.extend(skills)
    low = text.lower()
    ranked = []
    for term in dict.fromkeys(hits):
        idx = low.find(term.lower())
        if idx >= 0:
            ranked.append((idx, term))
    ranked.sort(key=lambda x: x[0])
    return normalize_keywords([t for _, t in ranked], limit=limit)


def finalize_keywords(tags, jd_text: str) -> list:
    """页面标签优先；标签为空或全被过滤时退回词典兜底。"""
    kws = normalize_keywords(tags)
    if kws:
        return kws
    return fallback_keywords(jd_text)


def parse_keywords(raw) -> list:
    """读取库里的 jd_keywords（JSON 数组文本或列表），容错返回列表。"""
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                parsed = json.loads(text)
                return normalize_keywords(parsed)
            except (TypeError, ValueError):
                return []
        return normalize_keywords(text)
    return normalize_keywords(raw)


def keywords_json(keywords) -> str:
    """写库格式：JSON 数组文本（ensure_ascii=False），空值写空串。"""
    kws = normalize_keywords(keywords)
    return json.dumps(kws, ensure_ascii=False) if kws else ""


# ── 旧数据回洗：旧 description 的形态是「头部标签行 + 正文 + 尾部 HR/猎头残留」 ──

_TAIL_QUAL_LINES = {
    "认证资质",
    "人力资源服务许可证",
    "劳务派遣经营许可证",
    "营业执照",
}
_TAIL_NAME_SUFFIX_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z·]{1,4}(先生|女士|小姐)$")
_TAIL_SHORT_CN_RE = re.compile(r"^[\u4e00-\u9fa5]{1,4}$")
_META_NO_PUNCT_RE = re.compile(r"[。；;：:，,！!？?]")
_TAG_VERB_RE = re.compile(
    r"^(负责|协助|参与|熟悉|掌握|具备|了解|能够|能独立|具有|根据|按照|完成|统筹|主导|制定"
    r"|本科|硕士|大专|学历|任职|岗位|福利|薪资|职责|要求|加分|我们|职位|独立|优先"
    r"|一、|二、|三、|四、|五、)"
)
_TAG_BAD_PUNCT_RE = re.compile(r"[。；;：:，,！!？?()（）【】\[\]｜|]")
_TAG_PROSE_WORDS = ("在", "或", "的")  # 带虚词的短行是正文句子，不是页面标签
_TAG_NUM_RE = re.compile(r"^(\d+[、.．)）]|[（(]?[一二三四五六七八九十]+[、)）]|[-•·●▪◦*])")
_TAG_STOP_WORDS = (
    "我们提供",
    "加分项",
    "岗位职责",
    "任职要求",
    "职位描述",
    "职位要求",
    "工作职责",
    "岗位福利",
    "福利待遇",
)


def _is_active_status(line: str) -> bool:
    """HR 活跃状态短行：刚刚活跃 / 3日内活跃 / 在线 …"""
    s = (line or "").strip()
    if not s or len(s) > 10 or "度" in s:
        return False
    return "活跃" in s or s in ("在线", "离线", "刚刚")


def _company_like(line: str, company: str) -> bool:
    if not company:
        return False
    b = company.strip()
    a = re.sub(r"[.。…\s]+$", "", line.strip())
    if a == b:
        return True
    if ("..." in line or "…" in line) and len(a) >= 4:
        return b.startswith(a)
    if len(a) >= 4 and (a in b or b in a):
        return True
    common = 0
    while common < min(len(a), len(b)) and a[common] == b[common]:
        common += 1
    return common >= 6


def _meta_short(line: str) -> bool:
    """尾部元信息短行：无句读标点、非编号、非正文动词开头（公司名 / 短姓名等）。"""
    s = (line or "").strip()
    if not s or len(s) > 30:
        return False
    return not (_META_NO_PUNCT_RE.search(s) or _TAG_NUM_RE.match(s) or _TAG_VERB_RE.match(s))


def _looks_like_tag(line: str) -> bool:
    """头部标签行：短、无句读标点、无编号、非正文动词开头、非正文短句。"""
    s = (line or "").strip()
    if not s or len(s) > 24:
        return False
    s_norm = unicodedata.normalize("NFKC", s)
    if _TAG_BAD_PUNCT_RE.search(s_norm) or _TAG_NUM_RE.match(s_norm) or _TAG_VERB_RE.match(s_norm):
        return False
    if _is_heading(s_norm):
        return False
    if any(w in s_norm for w in _TAG_PROSE_WORDS):
        return False
    return not any(w in s_norm for w in _TAG_STOP_WORDS)


def _strip_legacy_tail(lines: list, company: str, hr_name: str, hr_title: str) -> list:
    """从尾部向左吃掉 HR / 猎头卡片残留。

    旧数据的两类尾巴：
    - HR 卡片：`姓名 / 刚刚活跃 / 公司 / · / HRBP`
    - 猎头卡片：`认证资质 / 人力资源服务许可证 / 姓名 / 公司 / · / 猎头顾问`
    以末尾的「·」行（及其后 ≤2 行职位短行）为锚点向左吃；库里的 company/hr_name 字段
    在旧数据里常错位（如 company 写成「5-10年」），所以只做辅助判断，主要靠位置结构。
    """
    n = len(lines)
    if not n:
        return lines
    hr_parts = {x.strip() for x in str(hr_name or "").splitlines() if x.strip() and x.strip() != "·"}
    dot_idx = None
    for k in range(n - 1, -1, -1):
        if lines[k] == "·":
            dot_idx = k
            break
    dot_tail_ok = False
    if dot_idx is not None:
        after = lines[dot_idx + 1:]
        dot_tail_ok = len(after) <= 2 and all(
            bool(x) and len(x) <= 12 and not _TAG_BAD_PUNCT_RE.search(x) and not _TAG_NUM_RE.match(x)
            for x in after
        )
    i = n - 1
    ate = 0
    active = company_hit = qual_hit = False
    while i >= 0 and ate < 14:
        s = lines[i]
        if dot_tail_ok and i > dot_idx:
            i -= 1
            ate += 1
            continue
        if s == "·":
            if i == dot_idx and not dot_tail_ok:
                break
            i -= 1
            ate += 1
            continue
        if dot_tail_ok and i == dot_idx - 1 and _meta_short(s):
            company_hit = True
            i -= 1
            ate += 1
            continue
        if _is_active_status(s):
            active = True
            i -= 1
            ate += 1
            continue
        if _company_like(s, company):
            company_hit = True
            i -= 1
            ate += 1
            continue
        if s in _TAIL_QUAL_LINES:
            qual_hit = True
            i -= 1
            ate += 1
            continue
        if "BOSS直聘严禁" in s or s == "举报":
            i -= 1
            ate += 1
            continue
        if hr_parts and s in hr_parts:
            i -= 1
            ate += 1
            continue
        if hr_title and s == str(hr_title).strip() and len(s) <= 14:
            i -= 1
            ate += 1
            continue
        if (active or company_hit or qual_hit) and (_TAIL_NAME_SUFFIX_RE.match(s) or _TAIL_SHORT_CN_RE.match(s)):
            i -= 1
            ate += 1
            continue
        if _TAIL_NAME_SUFFIX_RE.match(s):
            i -= 1
            ate += 1
            continue
        break
    return lines[: i + 1] if ate else lines


def _split_head_tags(lines: list) -> tuple:
    """把旧数据头部的页面标签行与正文分开（标签行只出现在最前面连续若干行）。"""
    tags = []
    idx = 0
    for i, ln in enumerate(lines):
        if _looks_like_tag(ln):
            tags.append(ln)
            idx = i + 1
        else:
            break
    return lines[idx:], tags


def clean_legacy_jd(raw: str, company: str = "", hr_name: str = "", hr_title: str = "") -> tuple:
    """回洗旧 description：返回 (正文, 关键词列表)。

    - 尾部 HR/猎头卡片残留截掉；
    - 头部页面标签行剥离成关键词（优先级同新抓：页面标签 > 词典兜底）；
    - 剩余部分按 `clean_jd_text` 去标题/停词；
    - 若整条只有标签没有正文（旧抓取只抓到标签区），返回空正文 + 标签关键词，
      由调用方保留原 description，避免把数据清空。
    """
    lines = [ln.strip() for ln in (raw or "").replace("\r", "\n").split("\n") if ln.strip()]
    if not lines:
        return "", []
    lines = _strip_legacy_tail(lines, company or "", hr_name or "", hr_title or "")
    body_lines, tags = _split_head_tags(lines)
    kws = normalize_keywords(tags)
    if not body_lines:
        return "", kws
    text = clean_jd_text("\n".join(body_lines))
    if not kws:
        kws = fallback_keywords(text)
    return text, kws

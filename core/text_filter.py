"""core/text_filter.py — 岗位标题过滤工具（架构重组 §4.5 P5 收口）。

`DEFAULT_TITLE_BLACKLIST` / `is_garbled_text` 原为 boss_app.py 内部工具，P5 拆分时
落在 web/routers/chat.py，但 web/routers/jobs.py 也在用。为避免 router 之间横向
import，上提到 core 层，两个 router 统一从这里取。
"""

import re

# 默认标题黑名单: 即使 BOSS 模糊匹配, 这些岗位也不投
# 默认留空 — 过滤完全由用户通过前端「岗位关键词过滤」输入框控制
# 用户输入的关键词保存在 settings.title_filter_keywords, 投递时自动追加
DEFAULT_TITLE_BLACKLIST: tuple = ()

# 名称乱码模式: BOSS 详情页偶尔有 ? 占位符 / 全角字符 / 不可识别字符
# BOSS 自定义数字编码: 0xE030-0xE039 映射 0-9, 混入标题时显示为不可见字符
GARBLE_RE = re.compile(r"\?{3,}|[\uFFFD]{2,}|[\uE030-\uE039]{2,}")


def is_garbled_text(text: str) -> bool:
    """检查文本是否含乱码/占位符.

    Examples:
        >>> is_garbled_text("垃圾分类宣传回收专员")
        False
        >>> is_garbled_text("??")
        False
        >>> is_garbled_text("???垃圾")
        True
        >>> is_garbled_text("AI ??? 工程师")
        True
    """
    if not text:
        return False
    # 多个连续 '?' 或 '?' 出现在中文中
    return bool(GARBLE_RE.search(text))

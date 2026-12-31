"""岗位在线状态（详情页关闭态）判定纯函数。

2026-12-31 实机核对真实详情页 DOM（登录态，10 个 3 个月前采集的老岗位样本）：
- 在线岗位：`.job-banner .job-primary .info-primary .job-status > span` 文本 =「招聘中」
- 已关闭岗位：同位置文本 =「职位已关闭」（JD 正文 / 技能标签 / HR 信息仍在页面里）
- 链接失效：HTTP 404，title「您访问的页面不存在-BOSS直聘」，无 `.job-status`、无正文

状态值：active 在招 / closed 已关闭 / gone 链接失效 / 空串=无法判断（未检测）。
"""

JOB_STATUS_ACTIVE = "active"
JOB_STATUS_CLOSED = "closed"
JOB_STATUS_GONE = "gone"
VALID_JOB_STATUSES = (JOB_STATUS_ACTIVE, JOB_STATUS_CLOSED, JOB_STATUS_GONE)

_CLOSED_HINTS = ("关闭", "下线", "停止招聘")
_GONE_HINTS = ("页面不存在",)


def parse_job_status(status_text: str = "", http_status=None, title: str = "") -> str:
    """把详情页状态文本 / HTTP 状态码 / title 归一为 active / closed / gone / ''（未知）。"""
    if http_status == 404 or any(h in (title or "") for h in _GONE_HINTS):
        return JOB_STATUS_GONE
    text = status_text.strip() if isinstance(status_text, str) else ""
    if not text:
        return ""
    if any(h in text for h in _CLOSED_HINTS):
        return JOB_STATUS_CLOSED
    if "招聘中" in text:
        return JOB_STATUS_ACTIVE
    return ""

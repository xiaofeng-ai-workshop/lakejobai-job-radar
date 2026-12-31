"""定时采集与周期评估的时间判定（纯函数，便于单测）。

口径（方案 §2 已拍板）：
- 采集频率四档：daily / weekly / biweekly / monthly，可指定时刻 HH:MM；
- 评估周期五档：weekly / biweekly / monthly / quarterly / yearly；
- 用户显式启用目标 = 授予该目标周期采集授权，停用即撤回；
- 停机期间错过的窗口不补跑：窗口到期后仅在宽限期（默认 60 分钟）内执行，
  超过宽限期视为已错过，调度器只推进 last_* 时间戳并记日志，按下一个窗口执行。
"""

from datetime import datetime, time, timedelta
from typing import Tuple

COLLECT_PERIOD_DAYS = {"daily": 1, "weekly": 7, "biweekly": 14, "monthly": 30}
EVAL_PERIOD_DAYS = {"weekly": 7, "biweekly": 14, "monthly": 30, "quarterly": 91, "yearly": 365}

DEFAULT_COLLECT_TIME = "09:00"
DEFAULT_EVAL_TIME = "09:00"
DUE_GRACE_MINUTES = 60


def parse_hhmm(value: str) -> time:
    raw = (value or DEFAULT_COLLECT_TIME).strip()
    try:
        hh, mm = raw.split(":")[:2]
        return time(int(hh), int(mm))
    except (ValueError, TypeError):
        return time(9, 0)


def _parse_dt(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:19], fmt)
        except ValueError:
            continue
    return None


def _period_days(freq: str, period_map: dict) -> int:
    return int(period_map.get(freq) or 1)


def first_due_after(anchor: datetime, freq: str, hhmm: str, period_map: dict) -> datetime:
    """锚点之后的首个窗口：当天时刻若已不晚于锚点，则顺延一个周期。"""
    period = _period_days(freq, period_map)
    candidate = datetime.combine(anchor.date(), parse_hhmm(hhmm))
    if candidate <= anchor:
        candidate += timedelta(days=period)
    return candidate


def window_state(last_at, created_at, freq: str, hhmm: str, period_map: dict, now: datetime) -> Tuple[str, datetime]:
    """返回 (状态, 窗口时间)：状态取 pending（未到）/ due（到期且在宽限内）/ missed（已错过）。"""
    anchor = _parse_dt(last_at) or _parse_dt(created_at) or now
    due_at = first_due_after(anchor, freq, hhmm, period_map)
    if due_at > now:
        return "pending", due_at
    if now - due_at <= timedelta(minutes=DUE_GRACE_MINUTES):
        return "due", due_at
    return "missed", due_at


def _next_window(last_at, created_at, freq: str, hhmm: str, period_map: dict, now: datetime) -> datetime:
    state, due_at = window_state(last_at, created_at, freq, hhmm, period_map, now)
    if state == "pending":
        return due_at
    period = _period_days(freq, period_map)
    nxt = due_at + timedelta(days=period)
    while nxt <= now:
        nxt += timedelta(days=period)
    return nxt


def _collect_args(role: dict) -> Tuple[str, str]:
    return role.get("collect_frequency") or "daily", role.get("collect_time") or DEFAULT_COLLECT_TIME


def _eval_args(role: dict) -> Tuple[str, str]:
    return role.get("eval_cycle") or "weekly", DEFAULT_EVAL_TIME


def collect_state(role: dict, now: datetime) -> Tuple[str, datetime]:
    """采集窗口状态；未显式启用（collect_enabled=0 或非 active）的目标视为停用（不授权）。"""
    if not role or not role.get("collect_enabled") or (role.get("status") or "active") != "active":
        return "disabled", now
    freq, hhmm = _collect_args(role)
    return window_state(role.get("last_collect_at"), role.get("created_at"), freq, hhmm, COLLECT_PERIOD_DAYS, now)


def eval_state(role: dict, now: datetime) -> Tuple[str, datetime]:
    if not role or (role.get("status") or "active") != "active":
        return "disabled", now
    freq, hhmm = _eval_args(role)
    return window_state(role.get("last_eval_at"), role.get("created_at"), freq, hhmm, EVAL_PERIOD_DAYS, now)


def is_collect_due(role: dict, now: datetime) -> bool:
    return collect_state(role, now)[0] == "due"


def is_eval_due(role: dict, now: datetime) -> bool:
    return eval_state(role, now)[0] == "due"


def next_collect_at(role: dict, now: datetime):
    state, _ = collect_state(role, now)
    if state == "disabled":
        return None
    freq, hhmm = _collect_args(role)
    return _next_window(role.get("last_collect_at"), role.get("created_at"), freq, hhmm, COLLECT_PERIOD_DAYS, now)


def next_eval_at(role: dict, now: datetime):
    state, _ = eval_state(role, now)
    if state == "disabled":
        return None
    freq, hhmm = _eval_args(role)
    return _next_window(role.get("last_eval_at"), role.get("created_at"), freq, hhmm, EVAL_PERIOD_DAYS, now)

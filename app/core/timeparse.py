"""时间字段解析：兼容 datetime / 毫秒时间戳 / RFC3339 字符串"""

from __future__ import annotations

from datetime import datetime

from dateutil.parser import parse as parse_datetime


def parse_time_value(value) -> datetime | None:
    """把数据库/接口返回的时间统一成无时区 datetime，失败返回 None"""
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)

    if value is None:
        return None

    # 兼容毫秒/秒时间戳
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            seconds = value / 1000 if value > 1e11 else value
            return datetime.fromtimestamp(seconds)
        except (OverflowError, OSError, ValueError):
            return None

    try:
        parsed = parse_datetime(str(value))
        return parsed.replace(tzinfo=None)
    except Exception:
        return None

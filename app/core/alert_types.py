"""告警类型解析：传感器字段、越界方向、中文标题

告警类型格式：
- ``{sensor}_low`` / ``{sensor}_high``
- ``{sensor}_low_warning`` / ``{sensor}_high_warning``
- ``{sensor}_trend_rising`` / ``{sensor}_trend_falling``
- ``{action}_emergency``
"""

from __future__ import annotations

from app.core.labels import COMMAND_LABELS, METRIC_LABELS

# 非传感器类告警类型
ALERT_LABELS: dict[str, str] = {
    "effect_check_failed": "指令效果未达标",
    "manual_command": "人工下发指令",
}

# 长后缀在前，避免 _low 抢先匹配 _low_warning
_ALERT_SUFFIXES: tuple[tuple[str, str, str], ...] = (
    ("_low_warning", "low", "偏低（预警）"),
    ("_high_warning", "high", "偏高（预警）"),
    ("_trend_rising", "high", "持续上升（趋势）"),
    ("_trend_falling", "low", "持续下降（趋势）"),
    ("_low", "low", "过低"),
    ("_high", "high", "过高"),
)

# 供恢复扫描拼 {sensor}_{suffix} 使用（不带前导下划线）
ALERT_TYPE_SUFFIXES: tuple[str, ...] = tuple(
    suffix.lstrip("_") for suffix, _, _ in _ALERT_SUFFIXES
)


def _match_suffix(alert_type: str) -> tuple[str, str, str] | None:
    for suffix, direction, label in _ALERT_SUFFIXES:
        if alert_type.endswith(suffix):
            return suffix, direction, label
    return None


def parse_sensor_type(alert_type: str) -> str:
    """从告警类型反推传感器字段；无法识别时返回空字符串"""
    if not alert_type:
        return ""
    match = _match_suffix(alert_type)
    if not match:
        return ""
    suffix = match[0]
    return alert_type[: -len(suffix)]


def resolve_direction(alert_type: str, current_value, threshold) -> str:
    """从告警类型推断越界方向（high / low）"""
    match = _match_suffix(alert_type)
    if match:
        return match[1]

    try:
        return "high" if float(current_value) > float(threshold) else "low"
    except (TypeError, ValueError):
        return "high"


def format_alert_title(alert_type: str) -> str:
    """告警类型转中文标题，保证紧急规则不会以英文原样展示"""
    if not alert_type:
        return ""

    if alert_type in ALERT_LABELS:
        return ALERT_LABELS[alert_type]

    if alert_type.endswith("_emergency"):
        action = alert_type[: -len("_emergency")]
        return f"紧急规则：{COMMAND_LABELS.get(action, action)}"

    match = _match_suffix(alert_type)
    if match:
        sensor = parse_sensor_type(alert_type)
        return f"{METRIC_LABELS.get(sensor, sensor)}{match[2]}"

    return alert_type

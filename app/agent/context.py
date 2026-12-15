"""决策上下文摘要：把原始采样点压缩成多时间窗统计量

为什么需要：
1. 决策侧已移除 get_sensors / get_sensor_history / get_device_status 三个工具，
   实时数据只能预置在 user message 里；
2. 原实现只给「单个指标最近 10 分钟的原始点」，模型既看不到其他指标，
   也看不出小时级趋势；
3. 原始点信息密度极低：60 条 {"ts":...,"value":...} 约 2400 字符，
   而 7 指标 × 3 窗口的统计量约 1500 字符，覆盖更全、占用更少。

本模块只做纯计算，不访问数据库，不依赖 RAG 可选包。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from app.core.sensors import SENSOR_FIELDS

# 时间窗（分钟）：短窗看突变，中窗看趋势，长窗看是否缓慢恶化
WINDOWS_MINUTES: tuple[int, ...] = (10, 30, 60)


def _to_float(value) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _slope(xs: list[float], ys: list[float]) -> float:
    """最小二乘斜率，单位「指标值 / 分钟」；样本不足返回 0"""
    n = len(xs)
    if n < 2:
        return 0.0
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    denominator = sum((x - mean_x) ** 2 for x in xs)
    if denominator == 0:
        return 0.0
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    return numerator / denominator


def _change_pct(first: float, last: float) -> float:
    """首尾变化百分比；基线接近 0 时返回 0，避免除零放大噪声"""
    if abs(first) < 1e-6:
        return 0.0
    return round((last - first) / abs(first) * 100, 1)


def summarize_series(
    points: list[tuple[datetime, float]],
    now: datetime,
    windows: tuple[int, ...] = WINDOWS_MINUTES,
) -> dict:
    """把一条时序压缩成「多窗口统计 + 各窗口变化率」

    Args:
        points: [(ts, value), ...]，需按时间正序
        now: 当前时间，用于确定各窗口起点
        windows: 统计窗口（分钟）

    Returns:
        dict: {"current", "trend_pct": {...}, "windows": {...}}
              样本不足的窗口不出现在结果里
    """
    result: dict = {}
    if not points:
        return result

    result["current"] = round(points[-1][1], 3)
    trend_pct: dict[str, float] = {}
    window_stats: dict[str, dict] = {}

    for minutes in windows:
        cutoff = now - timedelta(minutes=minutes)
        selected = [(ts, v) for ts, v in points if ts >= cutoff]
        if len(selected) < 2:
            continue
        values = [v for _, v in selected]
        base = selected[0][0]
        xs = [(ts - base).total_seconds() / 60 for ts, _ in selected]
        window_stats[f"{minutes}m"] = {
            "min": round(min(values), 3),
            "max": round(max(values), 3),
            "avg": round(sum(values) / len(values), 3),
            "slope": round(_slope(xs, values), 4),
            "points": len(values),
        }
        trend_pct[f"{minutes}m"] = _change_pct(values[0], values[-1])

    if trend_pct:
        result["trend_pct"] = trend_pct
    if window_stats:
        result["windows"] = window_stats
    return result


def summarize_rows(
    rows: list[list],
    now: datetime,
    metrics: tuple[str, ...] = SENSOR_FIELDS,
    windows: tuple[int, ...] = WINDOWS_MINUTES,
) -> dict:
    """把 sensor_data 查询结果聚合成「每指标一份摘要」

    Args:
        rows: execute_sql 返回的行，列顺序为 (ts, *metrics)
        now: 当前时间
        metrics: 指标列名，顺序与 rows 的列一致
        windows: 统计窗口（分钟）

    Returns:
        dict: {metric: summarize_series(...)}，无数据的指标不出现
    """
    series: dict[str, list[tuple[datetime, float]]] = {m: [] for m in metrics}

    for row in rows or []:
        if not row:
            continue
        ts = row[0]
        if not isinstance(ts, datetime):
            continue
        for index, metric in enumerate(metrics, start=1):
            if index >= len(row):
                break
            value = _to_float(row[index])
            if value is not None:
                series[metric].append((ts, value))

    summary: dict = {}
    for metric in metrics:
        points = sorted(series[metric], key=lambda item: item[0])
        item = summarize_series(points, now, windows)
        if item:
            summary[metric] = item
    return summary

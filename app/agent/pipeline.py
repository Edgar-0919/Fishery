"""Agent 决策链路：上下文构建 → ReAct 循环 → 告警决策记录

与执行层的边界：
- 上下文查询复用 services.agent_pipeline 的私有查询
- 告警记录写入复用 _upsert_alert_duration
- 设备动作只经 tools.executor.execute_with_check 唯一出口
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from app.agent.context import summarize_rows
from app.agent.loop import run_agent
from app.agent.proposals import AgentRun
from app.core.config import settings
from app.core.db import execute_mysql, execute_sql
from app.core.sensors import SENSOR_FIELDS, SENSOR_COLUMNS

logger = logging.getLogger(__name__)


def _context_windows() -> tuple[int, ...]:
    """解析 AGENT_CONTEXT_WINDOWS（形如 "10,30,60"），解析失败退回 60 分钟单窗"""
    raw = str(getattr(settings, "AGENT_CONTEXT_WINDOWS", "") or "")
    values: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit() and 0 < int(part) <= 1440:
            values.add(int(part))
    return tuple(sorted(values)) or (60,)


def _fetch_sensor_rows(pond_id: str, device_id: str,
                       minutes: int, limit: int) -> list[list]:
    """拉最长窗口内的 7 指标原始点，返回按时间正序的结果

    一次查询覆盖全部指标与全部窗口，避免 7 个指标各查一次。
    """
    start = (datetime.now() - timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
    sql = f"""
        SELECT ts, {SENSOR_COLUMNS}
        FROM fishery.sensor_data
        WHERE pond_id = %s AND device_id = %s AND ts >= %s
        ORDER BY ts DESC LIMIT %s
    """
    result = execute_sql(sql, (pond_id, device_id, start, max(2, int(limit))))
    if result.get("code") != 0 or not result.get("data"):
        return []
    rows = [list(row) for row in result["data"]]
    rows.reverse()  # DESC 取最近 N 条，再翻正算斜率
    return rows


def _get_active_alerts(pond_id: str, device_id: str) -> list[dict]:
    """当前活跃/已升级的告警：让模型知道「同类问题是否已在处理」"""
    rows = execute_mysql(
        """
        SELECT alert_type, alert_value, threshold_value, duration_minutes,
               status, agent_action
        FROM alert_duration
        WHERE pond_id = %s AND device_id = %s AND status IN ('active', 'escalated')
        ORDER BY id DESC LIMIT 10
        """,
        (pond_id, device_id),
    )
    return [dict(row) for row in rows or []]


def _get_device_detail(pond_id: str) -> dict:
    """设备明细：状态 + 最近一次指令，用于判断「设备已在运行/刚操作过」"""
    devices = execute_mysql(
        """
        SELECT device_type, device_name, device_identifier, status
        FROM control_devices WHERE pond_id = %s
        """,
        (pond_id,),
    ) or []
    commands = execute_mysql(
        """
        SELECT device_id, command_type, ts
        FROM device_commands WHERE pond_id = %s
        ORDER BY id DESC LIMIT 30
        """,
        (pond_id,),
    ) or []

    last_command: dict[str, dict] = {}
    for row in commands:
        key = str(row.get("device_id") or "")
        if key and key not in last_command:
            last_command[key] = row

    detail: dict[str, dict] = {}
    for device in devices:
        device_type = str(device.get("device_type") or "")
        identifier = str(device.get("device_identifier") or "")
        command = last_command.get(identifier) or {}
        detail[device_type] = {
            "status": device.get("status", ""),
            "name": device.get("device_name", ""),
            "last_command": command.get("command_type", ""),
            "last_command_at": str(command.get("ts") or ""),
        }
    return detail


def _get_recent_commands(pond_id: str) -> list[dict]:
    """最近指令记录：让模型知道「上次做了什么、效果是否已核对」

    按鱼塘查询而非按设备：device_commands.device_id 存的是控制设备标识
    （如 aerator_pond1），与告警里的采集设备 ID 不同源。
    """
    rows = execute_mysql(
        """
        SELECT command_type, ts, status, effect_checked, effect_ok, trigger_source
        FROM device_commands WHERE pond_id = %s
        ORDER BY id DESC LIMIT 10
        """,
        (pond_id,),
    ) or []
    return [
        {
            "command_type": row.get("command_type"),
            "at": str(row.get("ts") or ""),
            "status": row.get("status"),
            # effect_checked 只说明「核对做过」，effect_ok 才是「效果好不好」
            "effect_checked": row.get("effect_checked"),
            "effect_ok": row.get("effect_ok"),
        }
        for row in rows
    ]


def _base_context(alert) -> dict:
    """决策上下文的完整 key 骨架

    正常路径与最小上下文都从这里出发，避免新增字段时只改一边。
    """
    return {
        "alert_type": alert.alert_type,
        "sensor_type": alert.sensor_type,
        "current_value": alert.value,
        "threshold": alert.threshold,
        "severity": alert.severity,
        "trend": alert.trend,
        "pond_id": alert.pond_id,
        "device_id": alert.device_id,
        "message": alert.message,
        "all_sensors": {},
        "metrics": {},
        "devices": {},
        "active_alerts": [],
        "recent_commands": [],
    }


def _build_context(alert) -> dict:
    """构建决策上下文：7 指标多窗口摘要 + 设备明细 + 活跃告警 + 最近指令

    决策侧已不提供实时查询工具，模型能看到的一切都由这里预置，
    因此必须覆盖全部指标，而不是只看告警指标。
    """
    from app.services.sensor_query import latest_sensors

    now = datetime.now()
    windows = _context_windows()
    rows = _fetch_sensor_rows(
        alert.pond_id, alert.device_id,
        minutes=max(windows),
        limit=int(getattr(settings, "AGENT_CONTEXT_ROW_LIMIT", 1000)),
    )
    metrics = summarize_rows(rows, now, SENSOR_FIELDS, windows)

    # 告警指标的阈值由 detector 决定，模型需要知道当前值离哪条线多远
    threshold = settings.ALERT_THRESHOLDS.get(alert.sensor_type) or {}
    if threshold:
        metrics.setdefault(alert.sensor_type, {})["threshold"] = dict(threshold)

    context = _base_context(alert)
    context.update({
        # 扁平最新值：Guard 预筛与执行器安全校验依赖这个键，不能省略
        "all_sensors": latest_sensors(alert.pond_id, alert.device_id),
        "metrics": metrics,
        "devices": _get_device_detail(alert.pond_id),
        "active_alerts": _get_active_alerts(alert.pond_id, alert.device_id),
        "recent_commands": _get_recent_commands(alert.pond_id),
    })
    return context


def _minimal_context(alert) -> dict:
    """上下文查询失败时的最小可用上下文，保证 Agent 仍能走规则兜底"""
    return _base_context(alert)


def _describe(run: AgentRun) -> str:
    if run.outcome == "fallback":
        return f"Agent 降级到规则兜底（{run.fallback_reason}）"
    if run.outcome in ("stale", "superseded"):
        detail = next(
            (a.get("reason") for a in run.final_actions if a.get("reason")), ""
        )
        status = "紧急规则已接管" if run.outcome == "superseded" else "指标已恢复"
        return (f"{status}，决策未执行"
                + (f"：{detail}" if detail else ""))[:500]
    reasons = [p.get("reason", "") for p in run.proposals if p.get("reason")]
    return "；".join(reasons)[:500] or "Agent 已完成决策"


def agent_loop_pipeline(alert) -> AgentRun:
    """完整决策链路，返回审计记录"""
    try:
        context = _build_context(alert)
    except Exception as exc:
        logger.warning("[Agent] 上下文构建失败，使用最小上下文: %s", exc)
        context = _minimal_context(alert)

    run = run_agent(alert, context)

    action = "no_action"
    if run.final_actions:
        action = run.final_actions[0].get("action") or "no_action"

    try:
        from app.services.agent_pipeline import _upsert_alert_duration

        _upsert_alert_duration(alert, _describe(run), action, datetime.now())
    except Exception as exc:
        logger.warning("[Agent] 告警决策记录写入失败: %s", exc)

    return run

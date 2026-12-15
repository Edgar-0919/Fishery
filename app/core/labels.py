"""后端中文标签的唯一来源：指标、命令、执行状态

只服务于后端返回文案与推送；前端仍保留自己的展示映射，
但两端的 key 集合由契约测试/常量校验保持一致。
"""

from __future__ import annotations

from app.core.sensors import SENSOR_FIELDS

METRIC_META: tuple[tuple[str, str, str], ...] = (
    ("temperature", "水温", "℃"),
    ("ph_value", "pH", ""),
    ("dissolved_oxygen", "溶解氧", "mg/L"),
    ("ammonia_nitrogen", "氨氮", "mg/L"),
    ("nitrite", "亚硝酸盐", "mg/L"),
    ("ts_value", "浊度", "NTU"),
    ("water_level", "水位", "m"),
)

METRIC_LABELS: dict[str, str] = {field: label for field, label, _ in METRIC_META}
METRIC_UNITS: dict[str, str] = {field: unit for field, _, unit in METRIC_META}

COMMAND_LABELS: dict[str, str] = {
    "start_aerator": "启动增氧机",
    "stop_aerator": "停止增氧机",
    "start_pump": "启动水泵",
    "stop_pump": "停止水泵",
    "start_feeder": "启动投饵机",
    "stop_feeder": "停止投饵机",
    "alert_human": "转人工处理",
    "no_action": "无动作",
}

STATUS_LABELS: dict[str, str] = {
    "executed": "已登记执行",
    "pending_approval": "待人工确认",
    "blocked": "被安全规则拦截",
    "skipped": "无需执行",
    "stale": "指标已恢复，未执行",
    "superseded": "紧急规则已接管，未重复下发",
    "dry_run": "预演，未执行",
}

if tuple(field for field, _, _ in METRIC_META) != SENSOR_FIELDS:
    raise RuntimeError("METRIC_META 与 SENSOR_FIELDS 的字段顺序不一致")

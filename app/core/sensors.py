"""传感器字段与模拟器参数映射的唯一来源

所有读写 sensor_data 的模块都从这里取字段顺序，避免列名清单散落
在 SQL、API、上下文摘要、告警恢复等多处后出现列序错位或漏改。
"""

from __future__ import annotations

from app.core.config import settings

# 顺序必须与 sensor_data 表定义一致；SQL 列清单与 dict(zip(...)) 都依赖它
SENSOR_FIELDS: tuple[str, ...] = (
    "temperature",
    "ph_value",
    "dissolved_oxygen",
    "ammonia_nitrogen",
    "nitrite",
    "ts_value",
    "water_level",
)

SENSOR_COLUMNS: str = ", ".join(SENSOR_FIELDS)
SENSOR_COLUMNS_WITH_TS: str = ", ".join(("ts", *SENSOR_FIELDS))

# OneNET / 模拟器参数键 -> sensor_data 字段
SIMULATOR_FIELD_MAP: dict[str, str] = {
    "temp": "temperature",
    "pH": "ph_value",
    "DO": "dissolved_oxygen",
    "NH3": "ammonia_nitrogen",
    "NO2": "nitrite",
    "TS": "ts_value",
    "WL": "water_level",
}

# 启动即暴露配置漂移：阈值/范围/模拟器映射必须覆盖同一组指标
if set(settings.SENSOR_RANGES) != set(SENSOR_FIELDS):
    raise RuntimeError("SENSOR_RANGES 与 SENSOR_FIELDS 的指标集合不一致")
if set(settings.ALERT_THRESHOLDS) != set(SENSOR_FIELDS):
    raise RuntimeError("ALERT_THRESHOLDS 与 SENSOR_FIELDS 的指标集合不一致")
if set(SIMULATOR_FIELD_MAP.values()) != set(SENSOR_FIELDS):
    raise RuntimeError("SIMULATOR_FIELD_MAP 与 SENSOR_FIELDS 的指标集合不一致")

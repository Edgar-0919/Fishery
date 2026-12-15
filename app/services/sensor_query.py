"""sensor_data 查询的唯一入口：最新一条、可选设备、可选采集时间"""

from __future__ import annotations

from app.core.db import execute_sql
from app.core.sensors import SENSOR_COLUMNS, SENSOR_COLUMNS_WITH_TS, SENSOR_FIELDS
from app.core.sql_rows import rows_to_dicts
from app.core.timeparse import parse_time_value


def latest_sensors(pond_id: str, device_id: str = "", *,
                   with_ts: bool = False) -> dict:
    """查询指定鱼塘/设备的最新一条传感器数据

    Args:
        pond_id: 鱼塘 ID
        device_id: 采集设备 ID；传空字符串表示按鱼塘取任意设备的最新一条
        with_ts: 是否返回采集时间（值为 datetime）

    Returns:
        dict: 字段为 SENSOR_FIELDS（可选附带 ts）；无数据时返回 {}
    """
    conditions = ["pond_id = %s"]
    params: list = [pond_id]
    if device_id:
        conditions.append("device_id = %s")
        params.append(device_id)

    columns = SENSOR_COLUMNS_WITH_TS if with_ts else SENSOR_COLUMNS
    sql = f"""
        SELECT {columns}
        FROM fishery.sensor_data
        WHERE {' AND '.join(conditions)}
        ORDER BY ts DESC LIMIT 1
    """
    result = execute_sql(sql, tuple(params))
    fallback = ("ts", *SENSOR_FIELDS) if with_ts else SENSOR_FIELDS
    rows = rows_to_dicts(result, fallback)
    if not rows:
        return {}

    data = rows[0]
    if with_ts:
        data["ts"] = parse_time_value(data.get("ts"))
    return data

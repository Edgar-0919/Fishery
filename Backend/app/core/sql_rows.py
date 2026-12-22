"""execute_sql 兼容返回结构的行转换工具"""

from __future__ import annotations

from typing import Iterable


def rows_to_dicts(result: dict, fallback_columns: Iterable[str]) -> list[dict]:
    """把 execute_sql 的 {"code","column_meta","data"} 转成 dict 列表

    column_meta 由 MySQL cursor.description 生成；测试 mock 可能不提供，
    此时用调用方显式给出的列顺序兜底。
    """
    if result.get("code") != 0 or not result.get("data"):
        return []
    meta = result.get("column_meta") or []
    columns = [col[0] for col in meta] or list(fallback_columns)
    return [dict(zip(columns, row)) for row in result["data"]]

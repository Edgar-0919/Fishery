"""LLM 工具结果的统一 JSON 信封"""

from __future__ import annotations

import json
from typing import Any


def tool_ok(payload: Any) -> str:
    return json.dumps({"ok": True, "data": payload}, ensure_ascii=False, default=str)


def tool_fail(message: str) -> str:
    return json.dumps({"ok": False, "error": message}, ensure_ascii=False)

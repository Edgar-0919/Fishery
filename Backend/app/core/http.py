"""标准库 HTTP JSON POST：推送与全网检索共用

返回 (是否成功, 解析后的 dict 或 None)。不记录完整 URL，避免 key 泄露。
"""

from __future__ import annotations

import json
import logging
import urllib.request

logger = logging.getLogger(__name__)


def post_json(url: str, payload: dict, *,
              timeout: float = 8.0,
              api_key: str = "",
              return_json: bool = True,
              log_label: str = "HTTP") -> tuple[bool, dict | None]:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
        if not return_json:
            return True, None
        return True, json.loads(body)
    except Exception as exc:
        logger.warning("%s err=%s", log_label, exc)
        return False, None

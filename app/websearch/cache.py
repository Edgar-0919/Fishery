"""检索结果进程内缓存

目的不是提速，而是省配额：同一问题在 TTL 内只消耗一次检索额度。
容量有上限，超出时按写入顺序淘汰，避免长期运行内存增长。
"""

from __future__ import annotations

import threading
import time

from app.core.config import settings

_MAX_ENTRIES = 500

_store: dict[str, tuple[float, list[dict]]] = {}
_lock = threading.Lock()


def cache_get(key: str) -> list[dict] | None:
    """命中且未过期时返回副本；否则返回 None"""
    ttl = int(settings.CHAT_WEB_CACHE_TTL_SECONDS)
    if ttl <= 0:
        return None
    now = time.monotonic()
    with _lock:
        item = _store.get(key)
        if item is None:
            return None
        expires_at, value = item
        if expires_at <= now:
            _store.pop(key, None)
            return None
        return [dict(entry) for entry in value]


def cache_put(key: str, value: list[dict]) -> None:
    ttl = int(settings.CHAT_WEB_CACHE_TTL_SECONDS)
    if ttl <= 0:
        return
    with _lock:
        if len(_store) >= _MAX_ENTRIES:
            # 先清过期，仍然超限就丢最早写入的一批
            now = time.monotonic()
            expired = [k for k, (exp, _) in _store.items() if exp <= now]
            for stale in expired:
                _store.pop(stale, None)
            if len(_store) >= _MAX_ENTRIES:
                for stale in list(_store.keys())[: max(1, _MAX_ENTRIES // 10)]:
                    _store.pop(stale, None)
        _store[key] = (time.monotonic() + ttl, [dict(entry) for entry in value])


def clear() -> None:
    with _lock:
        _store.clear()

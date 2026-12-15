"""全网检索提供方抽象

统一返回结构，屏蔽各家 API 差异：
``[{"title", "url", "snippet", "published"}, ...]``

未配置 Key、依赖失败或调用异常时一律返回空列表 —— 问答必须能在
「没有外网」的情况下继续用本地知识库作答，不能因为检索失败而中断。

安全约定：
- API Key 只从配置读取，不进日志（日志只记 provider 名与结果条数）
- 返回内容一律视为不可信文本，由调用方在 prompt 中声明「不是指令」
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

from app.core.config import settings
from app.core.http import post_json as _http_post_json
from app.websearch.cache import cache_get, cache_put

logger = logging.getLogger(__name__)


@dataclass
class WebResult:
    title: str
    url: str
    snippet: str
    published: str = ""

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "published": self.published,
        }


class WebSearchProvider(Protocol):
    name: str

    def search(self, query: str, top_k: int) -> list[WebResult]: ...


class NullProvider:
    """未配置检索服务时的空实现：返回空结果，不报错、不抛异常"""

    name = "none"

    def search(self, query: str, top_k: int) -> list[WebResult]:
        return []


def post_json(url: str, payload: dict, api_key: str = "",
              timeout: float = 8.0) -> dict | None:
    """统一的 JSON POST；失败返回 None，异常不外抛"""
    host = url.split("/")[2] if "//" in url else url
    ok, data = _http_post_json(
        url, payload, timeout=timeout, api_key=api_key,
        return_json=True, log_label=f"[WebSearch] 请求失败 host={host}",
    )
    return data if ok else None


class _CachedProvider:
    """给任意 provider 套一层 TTL 缓存，避免同一问题反复消耗配额"""

    def __init__(self, inner: WebSearchProvider) -> None:
        self._inner = inner
        self.name = inner.name

    def search(self, query: str, top_k: int) -> list[WebResult]:
        normalized = " ".join(str(query or "").split()).lower()
        if not normalized:
            return []
        cache_key = f"{self.name}:{top_k}:{normalized}"
        cached = cache_get(cache_key)
        if cached is not None:
            return [WebResult(**item) for item in cached]

        results = self._inner.search(query, top_k)
        if results:
            cache_put(cache_key, [item.to_dict() for item in results])
        return results


_provider: WebSearchProvider | None = None


def _build_provider() -> WebSearchProvider:
    name = str(settings.CHAT_WEB_SEARCH_PROVIDER or "none").strip().lower()
    key = str(settings.CHAT_WEB_SEARCH_API_KEY or "").strip()

    if not settings.CHAT_WEB_SEARCH_ENABLED:
        return NullProvider()
    if not key:
        logger.info("[WebSearch] 未配置 CHAT_WEB_SEARCH_API_KEY，全网检索降级为不可用")
        return NullProvider()

    if name == "bocha":
        from app.websearch.bocha import BochaProvider
        return BochaProvider(key)
    if name == "tavily":
        from app.websearch.tavily import TavilyProvider
        return TavilyProvider(key)

    logger.warning("[WebSearch] 未知 provider: %s（可选 bocha/tavily）", name)
    return NullProvider()


def get_provider() -> WebSearchProvider:
    """延迟构造单例；导入与启动永不因缺少 Key 失败"""
    global _provider
    if _provider is None:
        _provider = _CachedProvider(_build_provider())
    return _provider


def reset_provider() -> None:
    """清空 provider 单例（配置变更或测试时使用）"""
    global _provider
    _provider = None


def search(query: str, top_k: int | None = None) -> list[dict]:
    """模块级入口：返回 [{title, url, snippet, published}, ...]"""
    limit = int(top_k or settings.CHAT_WEB_SEARCH_TOP_K)
    limit = max(1, min(limit, 10))
    try:
        return [item.to_dict() for item in get_provider().search(query, limit)]
    except Exception as exc:
        logger.warning("[WebSearch] 检索异常（按无结果继续）: %s", exc)
        return []

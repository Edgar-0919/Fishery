"""Tavily 全网检索实现（备选 provider）

专为 LLM 设计，直接返回适合喂给模型的 content 摘要。
国内需代理，作为博查不可用时的替代。
"""

from __future__ import annotations

import logging

from app.websearch.provider import WebResult, post_json

logger = logging.getLogger(__name__)

_ENDPOINT = "https://api.tavily.com/search"


class TavilyProvider:
    name = "tavily"

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def search(self, query: str, top_k: int) -> list[WebResult]:
        payload = {
            "api_key": self._api_key,
            "query": query,
            "max_results": max(1, min(int(top_k), 10)),
            "include_answer": False,
            "search_depth": "basic",
        }
        # Tavily 用 body 传 key，不额外带 Authorization 头
        data = post_json(_ENDPOINT, payload)
        if not isinstance(data, dict):
            return []

        items = data.get("results")
        if not isinstance(items, list):
            return []

        results: list[WebResult] = []
        for item in items[:top_k]:
            if not isinstance(item, dict):
                continue
            results.append(WebResult(
                title=str(item.get("title") or ""),
                url=str(item.get("url") or ""),
                snippet=str(item.get("content") or ""),
                published=str(item.get("published_date") or ""),
            ))
        logger.info("[WebSearch] tavily 返回 %d 条 query_len=%d",
                    len(results), len(query))
        return results

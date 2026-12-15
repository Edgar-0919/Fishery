"""博查（Bocha）全网检索实现

国内直连、中文结果质量较好，默认 provider。
接口结构在各版本间略有差异，这里做防御式解析：
优先 ``data.webPages.value``，回退 ``data.value`` / ``results``。
"""

from __future__ import annotations

import logging

from app.websearch.provider import WebResult, post_json

logger = logging.getLogger(__name__)

_ENDPOINT = "https://api.bochaai.com/v1/web-search"


class BochaProvider:
    name = "bocha"

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def search(self, query: str, top_k: int) -> list[WebResult]:
        payload = {
            "query": query,
            "summary": True,
            "count": max(1, min(int(top_k), 10)),
        }
        data = post_json(_ENDPOINT, payload, self._api_key)
        if not isinstance(data, dict):
            return []

        body = data.get("data")
        items = None
        if isinstance(body, dict):
            pages = body.get("webPages")
            if isinstance(pages, dict):
                items = pages.get("value")
            if items is None:
                items = body.get("value")
        if items is None:
            items = data.get("results")
        if not isinstance(items, list):
            return []

        results: list[WebResult] = []
        for item in items[:top_k]:
            if not isinstance(item, dict):
                continue
            # summary 比 snippet 更适合直接给模型读
            snippet = str(item.get("summary") or item.get("snippet") or "")
            results.append(WebResult(
                title=str(item.get("name") or item.get("title") or ""),
                url=str(item.get("url") or ""),
                snippet=snippet,
                published=str(item.get("datePublished") or item.get("dateLastCrawled") or ""),
            ))
        logger.info("[WebSearch] bocha 返回 %d 条 query_len=%d",
                    len(results), len(query))
        return results

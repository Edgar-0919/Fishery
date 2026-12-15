"""RAG 检索的统一入口与工具结果格式化

不在模块顶层 import retriever，避免 rank_bm25 / chromadb 等可选依赖
缺失时连带影响 Agent / 问答模块的导入。
"""

from __future__ import annotations


def retrieve_results(query: str, *, top_k: int,
                     score_threshold: float | None = None,
                     category: str | None = None) -> list[dict]:
    """检索知识库并按分类过滤；异常向上抛，由调用方决定提示文案"""
    from app.rag.retriever import retrieve

    results = retrieve(query, top_k=top_k, score_threshold=score_threshold)
    if category:
        results = [r for r in results if r.get("category") == category] or results
    return results


def tool_items(results: list[dict], content_limit: int = 500) -> list[dict]:
    """把检索结果裁成工具返回格式（source/title/score/content）"""
    return [
        {
            "source": item.get("source", ""),
            "title": item.get("title", ""),
            "score": item.get("score", 0),
            "content": str(item.get("content", ""))[:content_limit],
        }
        for item in results
    ]

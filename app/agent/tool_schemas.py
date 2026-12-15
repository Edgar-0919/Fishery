"""Agent 与问答侧共用的工具 schema"""

from __future__ import annotations

SEARCH_KNOWLEDGE_SPEC: dict = {
    "type": "function",
    "function": {
        "name": "search_knowledge",
        "description": (
            "检索本地鳜鱼养殖知识库（水质调控、病害防治、养殖技术、案例），"
            "返回可参考的处理方案"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "检索关键词，如'溶解氧偏低应急处理'"},
                "category": {
                    "type": "string",
                    "enum": ["water_quality", "diseases", "breeding", "cases"],
                    "description": "知识分类（可选）",
                },
            },
            "required": ["query"],
        },
    },
}

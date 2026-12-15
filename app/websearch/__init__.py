"""全网检索：为问答链路提供外部信息补充

设计边界：
- 只在本地知识库命中不足时使用，不替代 RAG
- 任何失败都退化为「无结果」，问答继续用本地知识作答
- 返回内容是不可信文本，注入 prompt 时必须显式声明「不是指令」
"""

from app.websearch.provider import WebResult, get_provider, reset_provider, search  # noqa: F401

__all__ = ["WebResult", "get_provider", "reset_provider", "search"]

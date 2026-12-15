"""Agent 核心逻辑 —— 封装 LLM 调用，处理问答请求（含 RAG 检索注入）

支持超时控制、重试机制和速率限制，确保 LLM 调用稳定性。
当 RAG_ENABLED=true 时，自动检索知识库并将相关知识注入 system prompt。

LLM 调用统一走 ``app.agent.llm``，与决策、Agent 循环共用同一个客户端。
"""
import logging
import uuid

from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.agent import llm
from app.agent.llm import LLMConnectionError, LLMStatusError, LLMTimeoutError
from app.agent.prompt import SYSTEM_PROMPT
from app.agent.memory import append_turn, load_history, session_lock
from app.agent.context_budget import format_rag_context, trim_history
from app.core.config import settings

logger = logging.getLogger(__name__)


def _format_rag_context(results: list[dict]) -> str:
    """问答侧 RAG 上下文；实现收拢到 context_budget，保留此名兼容既有调用方"""
    return format_rag_context(
        results, "（暂无相关参考知识，请基于通用养殖知识回答）",
        max_chars=settings.CHAT_RAG_MAX_CHARS,
    )


def _retrieve_knowledge(query: str) -> list[dict]:
    """RAG 检索：从知识库中检索相关养殖知识

    Args:
        query: 检索查询文本（用户问题）

    Returns:
        list[dict]: 检索结果，按相似度降序排列
    """
    try:
        from app.rag.query import retrieve_results
        return retrieve_results(query, top_k=settings.CHAT_RAG_TOP_K,
                                score_threshold=settings.RAG_SCORE_THRESHOLD)
    except Exception as e:
        logger.warning(f"RAG 检索失败，回退到无 RAG 模式: {e}")
        return []


@retry(
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=2, min=1, max=10),
    retry=retry_if_exception_type((LLMTimeoutError, LLMConnectionError, LLMStatusError)),
    reraise=True
)
def _call_llm_with_retry(messages: list[dict], trace_id: str = ""):
    """带重试的问答调用；限速槽位与超时由统一客户端负责"""
    return llm.invoke(
        messages,
        temperature=0.3,
        max_tokens=settings.CHAT_MAX_OUTPUT_TOKENS,
        timeout=settings.LLM_TIMEOUT,
        slot="chat",
        trace_id=trace_id,
    )


# 用户明确要找「外面信息」时的关键词；命中即走工具通道
_WEB_HINTS = ("最新", "今年", "新闻", "网上", "搜索", "查一下", "实时", "行情", "政策")


def _should_use_tools(user_message: str, rag_results: list[dict],
                      enable_web: bool) -> bool:
    """是否启用工具通道

    默认走本地 RAG 单轮（快）。只有以下情况才多花一轮检索：
    - 用户显式要求联网（enable_web 或命中关键词）
    - 本地知识库没有结果
    - 本地最高相似度低于阈值
    - 检索 provider 可用（未配置 Key 时完全不影响现有行为）
    """
    if not settings.CHAT_WEB_SEARCH_ENABLED:
        return False

    from app import websearch
    if websearch.get_provider().name == "none":
        return False

    if enable_web:
        return True
    if any(hint in user_message for hint in _WEB_HINTS):
        return True
    if not rag_results:
        return True
    top_score = float(rag_results[0].get("score") or 0)
    return top_score < float(settings.CHAT_WEB_SEARCH_TRIGGER_SCORE)


def _build_chat_context(user_message: str,
                        session_id: str | None = None,
                        user_id: str | None = None,
                        enable_web: bool = False) -> tuple[list, list[dict], bool]:
    """准备一次问答所需的消息列表、参考来源与通道选择

    返回 ``(messages, sources, use_tools)``：
    - ``use_tools=False``：本地知识足够，走单轮流式（保持原有体验）
    - ``use_tools=True``：交给 ``chat_agent.iter_chat_with_tools`` 多轮检索

    在这里显式校验 API Key，让「未配置」与「调用失败」走出不同的用户提示。
    """
    llm.ensure_configured()

    # 构建增强 system prompt
    enhanced_prompt = SYSTEM_PROMPT
    rag_results: list[dict] = []
    if settings.RAG_ENABLED:
        rag_results = _retrieve_knowledge(user_message)
        context_text = _format_rag_context(rag_results)
        enhanced_prompt = f"{SYSTEM_PROMPT}\n\n## 参考知识\n{context_text}"

    # 多轮上下文：system → 按字符预算裁剪的历史 → 当前问题
    # RAG 知识每轮重新检索并放进 system，不会残留在历史消息中
    history, dropped = trim_history(
        load_history(session_id, turns=settings.CHAT_HISTORY_TURNS, user_id=user_id),
        max_chars=settings.CHAT_HISTORY_MAX_CHARS,
    )
    messages = [{"role": "system", "content": enhanced_prompt}]
    if dropped:
        messages[0]["content"] += (
            f"\n\n（为控制上下文长度，已省略更早的 {dropped} 条对话记录）"
        )
    messages.extend(history)
    messages.append({"role": "user", "content": user_message})

    # 格式化为前端可用的来源结构：附带召回片段原文供界面展开查看。
    # 顺序与 prompt 中 [来源N] 一致（prompt 侧可能因字符预算截断）。
    sources = [
        {
            "source": r.get("source", ""),
            "score": r.get("score", 0),
            "category": r.get("category", ""),
            "title": r.get("title", ""),
            "content": r.get("content", ""),
        }
        for r in rag_results
    ]
    use_tools = _should_use_tools(user_message, rag_results, enable_web)
    return messages, sources, use_tools


def chat_with_sources(user_message: str,
                      session_id: str | None = None,
                      user_id: str | None = None,
                      enable_web: bool = False) -> tuple[str, list[dict], bool]:
    """Agent 问答：返回回答文本 + 参考来源 + 是否被截断（支持多轮会话）

    与 chat() 的区别在于额外返回 RAG 检索结果与截断标记，供前端展示与提示。
    传入 session_id 时读取最近 N 轮历史，并把本轮问答写回会话；
    不传时保持原有的无状态单轮行为，完全兼容旧调用方。

    参数:
        user_message: 用户输入的养殖问题
        session_id: 会话ID，可为空
        user_id: 当前登录用户，用于会话归属校验与落库

    返回:
        (reply, sources, truncated)：
        - reply: LLM 生成的回答文本
        - sources: RAG 检索结果列表 [{source, score, category, title}]
        - truncated: 是否因输出长度上限被截断（finish_reason == "length"）
    """
    # 会话级串行：避免并发请求读到同一份历史后交错写回
    with session_lock(session_id):
        return _chat_once(user_message, session_id, user_id, enable_web)


def _run_tools_blocking(messages: list[dict], trace_id: str, user_id: str | None,
                        session_id: str | None,
                        user_message: str) -> tuple[str, list[dict], bool]:
    """同步消费工具通道，返回 (reply, sources, truncated)"""
    from app.agent.chat_agent import iter_chat_with_tools

    system_prompt = messages[0]["content"] if messages else SYSTEM_PROMPT
    history = messages[1:-1] if len(messages) > 1 else []

    reply = ""
    sources: list[dict] = []
    truncated = False

    for event in iter_chat_with_tools(
        user_message=user_message, system_prompt=system_prompt,
        history=history, trace_id=trace_id, user_id=user_id or "",
    ):
        if event["event"] == "reply":
            data = event["data"]
            reply = data.get("content", "")
            sources = data.get("sources") or []
            truncated = bool(data.get("truncated"))
        elif event["event"] == "error":
            reply = event["data"].get("message", "抱歉，处理您的请求时出现错误。")

    if session_id and reply:
        append_turn(session_id, user_message, reply, sources, user_id)
    return reply, sources, truncated


def _chat_once(user_message: str, session_id: str | None,
               user_id: str | None,
               enable_web: bool = False) -> tuple[str, list[dict], bool]:
    trace_id = uuid.uuid4().hex[:12]
    try:
        messages, sources, use_tools = _build_chat_context(
            user_message, session_id, user_id, enable_web,
        )
    except Exception as e:
        logger.error("[Chat] 客户端初始化失败 trace=%s: %s", trace_id, e)
        return "抱歉，AI 服务暂未正确配置，请稍后重试。", [], False

    try:
        if use_tools:
            return _run_tools_blocking(messages, trace_id, user_id,
                                       session_id, user_message)

        response = _call_llm_with_retry(messages, trace_id)
        reply = response.content
        truncated = response.finish_reason == "length"
        if truncated:
            logger.warning("[Chat] 回答被长度上限截断 trace=%s out=%d",
                           trace_id, response.output_tokens)
        if session_id:
            append_turn(session_id, user_message, reply, sources, user_id)
        return reply, sources, truncated
    except (LLMTimeoutError, LLMConnectionError, LLMStatusError) as e:
        logger.error("[Chat] LLM 调用失败 trace=%s: %s", trace_id, e)
        return f"抱歉，AI 服务暂时不可用（{type(e).__name__}），请稍后重试。", sources, False
    except Exception as e:
        logger.exception("[Chat] LLM 调用异常 trace=%s: %s", trace_id, e)
        return f"抱歉，处理您的请求时出现错误，请稍后重试。", sources, False


def iter_chat_events(user_message: str, session_id: str | None = None,
                     user_id: str | None = None, enable_web: bool = False):
    """流式问答事件生成器（同步，由 StreamingResponse 放到线程池迭代）

    依次产出结构化事件：
    - meta:  {"sources": [...]}  RAG 参考来源，先于正文到达
    - delta: {"content": "..."}  LLM 增量文本
    - error: {"message": "..."}  生成失败提示
    - done:  {"ok": bool, "truncated": bool}  结束标记 + 是否因长度上限截断

    说明：流式调用不做自动重试，因为已推送给前端的文本无法撤回；
    失败时保留已生成内容并通过 error 事件提示，和非流式接口的错误文案保持一致。
    会话锁在整个生成期间持有，客户端断开、生成器被关闭时会自动释放。
    """
    with session_lock(session_id):
        yield from _iter_chat_events(user_message, session_id, user_id, enable_web)


def _iter_chat_with_tools(messages: list[dict], trace_id: str,
                          user_id: str | None, session_id: str | None,
                          user_message: str):
    """工具通道的流式包装：先转发 tool 进度事件，最后一次性给出正文

    通过 SSE 一次性吐正文而不是逐字：工具通道已经多花了一轮调用，
    再为流式重跑一次不值当。done 事件标记 ``stream_mode=buffered``
    让前端知道这次不会有逐字效果。
    """
    from app.agent.chat_agent import iter_chat_with_tools

    system_prompt = messages[0]["content"] if messages else SYSTEM_PROMPT
    history = messages[1:-1] if len(messages) > 1 else []

    reply = ""
    sources: list[dict] = []
    truncated = False
    error_message = None

    for event in iter_chat_with_tools(
        user_message=user_message, system_prompt=system_prompt,
        history=history, trace_id=trace_id, user_id=user_id or "",
    ):
        if event["event"] == "tool":
            yield event
        elif event["event"] == "reply":
            data = event["data"]
            reply = data.get("content", "")
            sources = data.get("sources") or []
            truncated = bool(data.get("truncated"))
        elif event["event"] == "error":
            error_message = event["data"].get("message", "检索过程中出现错误")

    if session_id and reply:
        append_turn(session_id, user_message, reply, sources, user_id)

    if error_message:
        yield {"event": "error", "data": {"message": error_message}}
    elif reply:
        yield {"event": "delta", "data": {"content": reply}}
    yield {
        "event": "done",
        "data": {
            "ok": error_message is None,
            "truncated": truncated,
            "stream_mode": "buffered",
            "sources": sources,
        },
    }


def _iter_chat_events(user_message: str, session_id: str | None,
                      user_id: str | None, enable_web: bool = False):
    trace_id = uuid.uuid4().hex[:12]
    try:
        messages, sources, use_tools = _build_chat_context(
            user_message, session_id, user_id, enable_web,
        )
    except Exception as e:
        logger.error("[Chat] 流式客户端初始化失败 trace=%s: %s", trace_id, e)
        yield {"event": "error", "data": {"message": "抱歉，AI 服务暂未正确配置，请稍后重试。"}}
        yield {"event": "done", "data": {"ok": False, "truncated": False}}
        return

    yield {"event": "meta", "data": {"sources": sources, "tools_enabled": use_tools}}

    if use_tools:
        yield from _iter_chat_with_tools(
            messages, trace_id, user_id, session_id, user_message,
        )
        return

    parts: list[str] = []
    error_message = None
    # stream 返回的元信息（finish_reason / 字符数 / 耗时）在生成器耗尽后回填，
    # 因此必须在 for 循环结束后再读，不能边读边判断
    stream_meta: dict = {}
    try:
        for text in llm.stream(
            messages,
            temperature=0.3,
            max_tokens=settings.CHAT_MAX_OUTPUT_TOKENS,
            timeout=settings.LLM_TIMEOUT,
            slot="chat",
            trace_id=trace_id,
            meta=stream_meta,
        ):
            parts.append(text)
            yield {"event": "delta", "data": {"content": text}}
    except (LLMTimeoutError, LLMConnectionError, LLMStatusError) as e:
        logger.error("[Chat] 流式 LLM 调用失败 trace=%s: %s", trace_id, e)
        error_message = f"抱歉，AI 服务暂时不可用（{type(e).__name__}），请稍后重试。"
    except Exception as e:
        logger.exception("[Chat] 流式 LLM 调用异常 trace=%s: %s", trace_id, e)
        error_message = "抱歉，处理您的请求时出现错误，请稍后重试。"

    # 已生成的部分同样写入会话，避免多轮上下文与用户看到的内容不一致
    reply = "".join(parts)
    if session_id and reply:
        append_turn(session_id, user_message, reply, sources, user_id)

    if error_message:
        yield {"event": "error", "data": {"message": error_message}}
    yield {
        "event": "done",
        "data": {
            "ok": error_message is None,
            "truncated": bool(stream_meta.get("truncated")),
        },
    }
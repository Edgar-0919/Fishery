"""Agent 工具集

**只有 4 个只读工具 + 1 个 propose_action，没有任何执行类工具。**
LLM 能自主决定查什么、查几轮、何时停，但永远碰不到设备控制。

工具 schema 使用标准 OpenAI function 格式，直接作为原生 openai SDK 的
``tools`` 参数下发；问答、决策、Agent 三条链路共用同一套 LLM 客户端。
"""

from __future__ import annotations

import json
import logging
import time

from app.agent.json_utils import tool_fail as _fail, tool_ok as _ok
from app.agent.proposals import ActionProposal, AgentState
from app.agent.tool_schemas import SEARCH_KNOWLEDGE_SPEC
from app.core.config import settings
from app.core.db import execute_mysql
from app.core.sensors import SENSOR_FIELDS

logger = logging.getLogger(__name__)

# 核心工具：只保留「无法预置」的能力。实时指标、趋势、设备状态已由
# _build_context 预置在上下文中，再给查询工具只会让模型重复采集。
_CORE_TOOL_SPECS: list[dict] = [
    SEARCH_KNOWLEDGE_SPEC,
    {
        "type": "function",
        "function": {
            "name": "get_alert_history",
            "description": (
                "查询指定鱼塘最近的告警记录，以及每次告警之后采取过的动作与效果核对结果。"
                "用于判断当前是否为重复告警、上次处置是否有效"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "pond_id": {"type": "string", "description": "鱼塘ID"},
                    "device_id": {"type": "string", "description": "采集设备ID"},
                    "hours": {"type": "integer", "description": "回溯小时数 1~24，默认 6"},
                    "sensor_type": {
                        "type": "string",
                        "enum": list(SENSOR_FIELDS),
                        "description": "可选，只看某一指标的历史告警",
                    },
                },
                "required": ["pond_id", "device_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_action",
            "description": "提出一个待执行的处置动作。本工具只记录提议，不会真正控制设备；系统会做安全校验后决定是否执行",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": [
                            "start_aerator", "stop_aerator", "start_pump", "stop_pump",
                            "start_feeder", "stop_feeder", "alert_human", "no_action",
                        ],
                        "description": "处置动作，必须是枚举值之一",
                    },
                    "params": {"type": "object", "description": "动作参数，如 duration(分钟,1~120)、power(low/medium/high)"},
                    "reason": {"type": "string", "description": "决策依据"},
                    "confidence": {"type": "number", "description": "置信度 0~1"},
                    "auxiliary_actions": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "辅助操作建议（最多 5 条，每条不超过 120 字），"
                            "如「换水 20%」「2 小时内暂停投饵」「增开底增氧」。"
                            "涉及用药必须写明需人工确认与用量、休药期"
                        ),
                    },
                    "follow_up": {
                        "type": "string",
                        "description": "复测建议，如「30 分钟后复测溶解氧」",
                    },
                },
                "required": ["action", "reason"],
            },
        },
    },
]

TOOL_SPECS: list[dict] = list(_CORE_TOOL_SPECS)
TOOL_NAMES = {spec["function"]["name"] for spec in TOOL_SPECS}


def _get_alert_history(pond_id: str, device_id: str, hours: int = 6,
                       sensor_type: str | None = None) -> list[dict]:
    """近期告警 + 当时采取的动作 + 效果核对状态

    system prompt 里有一条「同一指标 30 分钟内重复告警不再重复相同动作」，
    在引入本工具之前模型物理上无法验证这条规则，只能靠猜。
    """
    hours = max(1, min(int(hours or 6), 24))
    limit = max(1, min(int(settings.AGENT_ALERT_HISTORY_LIMIT), 50))

    sql = """
        SELECT a.ts, a.alert_type, a.alert_value, a.threshold_value,
               d.status AS alert_status, d.duration_minutes,
               c.command_type, c.status AS command_status,
               c.effect_checked, c.effect_ok
        FROM alerts a
        LEFT JOIN alert_duration d
               ON d.pond_id = a.pond_id AND d.device_id = a.device_id
              AND d.alert_type = a.alert_type
        LEFT JOIN device_commands c
               ON c.pond_id = a.pond_id AND c.trigger_alert_id = a.alert_type
              AND c.ts >= a.ts AND c.ts <= DATE_ADD(a.ts, INTERVAL 5 MINUTE)
        WHERE a.pond_id = %s AND a.device_id = %s
          AND a.ts >= DATE_SUB(NOW(), INTERVAL %s HOUR)
    """
    params: list = [pond_id, device_id, hours]
    if sensor_type in SENSOR_FIELDS:
        sql += " AND a.alert_type LIKE %s"
        params.append(f"{sensor_type}%")
    sql += " ORDER BY a.ts DESC LIMIT %s"
    params.append(limit)

    rows = execute_mysql(sql, tuple(params)) or []
    return [
        {
            "at": str(row.get("ts") or ""),
            "alert_type": row.get("alert_type"),
            "value": row.get("alert_value"),
            "threshold": row.get("threshold_value"),
            "alert_status": row.get("alert_status"),
            "duration_minutes": row.get("duration_minutes"),
            "action": row.get("command_type"),
            "action_status": row.get("command_status"),
            # 1=有效 0=无效 NULL=未核对；0 表示这个动作在该塘已被证明无效
            "effect_ok": row.get("effect_ok"),
        }
        for row in rows
    ]


def _search_knowledge(query: str, category: str | None = None) -> list[dict]:
    try:
        from app.rag.query import retrieve_results, tool_items

        results = retrieve_results(
            query,
            top_k=settings.RAG_TOP_K,
            score_threshold=settings.RAG_SCORE_THRESHOLD,
            category=category,
        )
        return tool_items(results, content_limit=500)
    except Exception as exc:
        logger.warning("[Agent] 知识检索失败（按无 RAG 继续）: %s", exc)
        return []


def execute_tool(name: str, args: dict, state: AgentState) -> str:
    """工具调用的统一日志入口：记录耗时、参数与返回长度后转交 _execute_tool_inner

    包装而非内嵌，是为了让「所有失败分支 return 结构化错误」的实现保持不变，
    同时每次调用都能在日志里留下一条可 grep 的记录。
    """
    started = time.monotonic()
    result = _execute_tool_inner(name, args, state)
    elapsed_ms = int((time.monotonic() - started) * 1000)
    logger.info(
        "[Tool] %s trace=%s ms=%d args=%s result_chars=%d",
        name, getattr(state, "trace_id", "") or "-", elapsed_ms,
        json.dumps(args, ensure_ascii=False, default=str)[:200], len(result),
    )
    return result


def _execute_tool_inner(name: str, args: dict, state: AgentState) -> str:
    """执行一个工具调用；任何失败都返回结构化错误，不向循环抛异常

    propose_action 只把校验通过的提议追加到内存状态，不做任何 IO。
    """
    try:
        if name not in TOOL_NAMES:
            return _fail(f"未知工具: {name}")

        if name == "get_alert_history":
            return _ok(_get_alert_history(
                args.get("pond_id", ""), args.get("device_id", ""),
                args.get("hours", 6), args.get("sensor_type"),
            ))

        if name == "search_knowledge":
            query = str(args.get("query", "")).strip()
            results = _search_knowledge(query, args.get("category"))
            state.rag_queries.append({"query": query, "sources": [r["source"] for r in results]})
            return _ok(results)

        # propose_action：Pydantic 校验不通过时把错误回灌给 LLM，让它修正
        proposal = ActionProposal(**args)
        state.proposals.append(proposal)
        return _ok({"accepted": True, "index": len(state.proposals) - 1,
                    "action": proposal.action})
    except Exception as exc:
        logger.info("[Agent] 工具 %s 调用失败: %s", name, exc)
        return _fail(f"{name}: {exc}")

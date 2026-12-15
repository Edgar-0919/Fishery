"""决策推送实现：企业微信群机器人 / Bark / 通用 webhook

三条硬约束：
1. **失败隔离**：所有异常在模块内吞掉，只记 warning。推送失败不得影响
   ``device_commands`` 写入、不得回滚、不得让数据接收线程变慢。
2. **不阻塞执行**：推送走独立有界队列 + 守护线程，队列满时直接丢弃。
   执行路径上只做一次 ``put_nowait``，耗时是微秒级。
3. **零新依赖**：只用标准库 ``urllib``，2 核 2G 部署环境不需要额外安装。
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Protocol

from app.core.config import settings
from app.core.http import post_json as _http_post_json
from app.notify.brief import DecisionBrief

logger = logging.getLogger(__name__)

_WORKER_COUNT = 2


class Notifier(Protocol):
    name: str

    def send(self, brief: DecisionBrief) -> bool: ...


def _mask(url: str) -> str:
    """日志脱敏：webhook 地址里的 key 不能进日志"""
    if not url:
        return "-"
    if len(url) <= 24:
        return url[:8] + "***"
    return url[:24] + "***"


def _post_json(url: str, payload: dict) -> bool:
    ok, _ = _http_post_json(
        url, payload,
        timeout=float(settings.NOTIFY_TIMEOUT_SECONDS),
        return_json=False,
        log_label=f"[Notify] 推送失败 url={_mask(url)}",
    )
    return ok


class WecomNotifier:
    """企业微信群机器人：手机端通过企业微信 App 接收系统通知"""

    name = "wecom"

    def __init__(self, webhook: str) -> None:
        self._webhook = webhook

    def send(self, brief: DecisionBrief) -> bool:
        return _post_json(self._webhook, {
            "msgtype": "markdown",
            "markdown": {"content": brief.to_text()},
        })


class BarkNotifier:
    """Bark（iOS）：安装 App 后拿到推送 URL，无需注册"""

    name = "bark"

    def __init__(self, url: str) -> None:
        self._url = url

    def send(self, brief: DecisionBrief) -> bool:
        return _post_json(self._url, {
            "title": f"鱼塘告警 · {brief.pond_id}",
            "body": brief.to_text(),
            "group": "Fishery",
            "level": "timeSensitive",
        })


class WebhookNotifier:
    """通用 webhook：下游可接短信网关、钉钉中转或自建告警平台"""

    name = "webhook"

    def __init__(self, url: str) -> None:
        self._url = url

    def send(self, brief: DecisionBrief) -> bool:
        return _post_json(self._url, brief.to_dict())


def _build_notifiers() -> list[Notifier]:
    """按 NOTIFY_CHANNELS 构造渠道；缺配置的渠道跳过并警告，不阻断其余渠道"""
    names = [n.strip().lower() for n in (settings.NOTIFY_CHANNELS or "").split(",") if n.strip()]
    built: list[Notifier] = []
    for name in names:
        if name == "wecom":
            if settings.NOTIFY_WECOM_WEBHOOK:
                built.append(WecomNotifier(settings.NOTIFY_WECOM_WEBHOOK))
            else:
                logger.warning("[Notify] 渠道 wecom 已启用但未配置 NOTIFY_WECOM_WEBHOOK")
        elif name == "bark":
            if settings.NOTIFY_BARK_URL:
                built.append(BarkNotifier(settings.NOTIFY_BARK_URL))
            else:
                logger.warning("[Notify] 渠道 bark 已启用但未配置 NOTIFY_BARK_URL")
        elif name == "webhook":
            if settings.NOTIFY_WEBHOOK_URL:
                built.append(WebhookNotifier(settings.NOTIFY_WEBHOOK_URL))
            else:
                logger.warning("[Notify] 渠道 webhook 已启用但未配置 NOTIFY_WEBHOOK_URL")
        else:
            logger.warning("[Notify] 未知渠道: %s（可选 wecom/bark/webhook）", name)
    return built


# ---------------- 队列与去重 ----------------

_queue: queue.Queue | None = None
_queue_lock = threading.Lock()
_notifiers: list[Notifier] | None = None
_workers: list[threading.Thread] = []

_recent: dict[tuple[str, str, str], float] = {}
_dedup_lock = threading.Lock()


def _get_queue() -> queue.Queue:
    global _queue
    if _queue is None:
        with _queue_lock:
            if _queue is None:
                _queue = queue.Queue(maxsize=max(1, int(settings.NOTIFY_QUEUE_MAX)))
    return _queue


def _get_notifiers() -> list[Notifier]:
    global _notifiers
    if _notifiers is None:
        with _queue_lock:
            if _notifiers is None:
                _notifiers = _build_notifiers()
                if _notifiers:
                    logger.info("[Notify] 已启用渠道: %s",
                                ",".join(n.name for n in _notifiers))
                else:
                    logger.warning("[Notify] NOTIFY_ENABLED=true 但没有任何可用渠道")
    return _notifiers


def _worker_loop(q: queue.Queue) -> None:
    while True:
        brief = q.get()
        try:
            for notifier in _get_notifiers():
                notifier.send(brief)
        except Exception as exc:  # 任何渠道异常都不能影响其他渠道与后续消息
            logger.warning("[Notify] 渠道发送异常 pond=%s: %s", brief.pond_id, exc)
        finally:
            q.task_done()


def _ensure_workers(q: queue.Queue) -> None:
    if _workers:
        return
    with _queue_lock:
        if _workers:
            return
        for index in range(_WORKER_COUNT):
            thread = threading.Thread(
                target=_worker_loop, args=(q,),
                name=f"notify-{index}", daemon=True,
            )
            thread.start()
            _workers.append(thread)


def _should_send(brief: DecisionBrief) -> bool:
    """同 (鱼塘, 设备, 动作) 在去重窗口内只推一次，避免连续指令刷爆手机"""
    key = (brief.pond_id, brief.device_id, brief.action)
    now = time.monotonic()
    with _dedup_lock:
        last = _recent.get(key)
        if last is not None and now - last < settings.NOTIFY_DEDUP_SECONDS:
            return False
        _recent[key] = now
        if len(_recent) > 500:
            cutoff = now - settings.NOTIFY_DEDUP_SECONDS
            for stale_key in [k for k, v in _recent.items() if v < cutoff]:
                _recent.pop(stale_key, None)
        return True


def dispatch_async(brief: DecisionBrief) -> bool:
    """把摘要放进推送队列；返回是否成功入队（不代表发送成功）"""
    if not settings.NOTIFY_ENABLED:
        return False
    if not _should_send(brief):
        logger.debug("[Notify] 去重窗口内，跳过推送 pond=%s action=%s",
                     brief.pond_id, brief.action)
        return False

    q = _get_queue()
    _ensure_workers(q)
    try:
        q.put_nowait(brief)
        return True
    except queue.Full:
        logger.warning("[Notify] 队列已满，丢弃推送 pond=%s action=%s",
                       brief.pond_id, brief.action)
        return False


def notify_command(*, pond_id: str, device_id: str, action: str,
                   status: str = "executed", alert_type: str = "",
                   params: dict | None = None, reason: str = "",
                   auxiliary_actions: list[str] | None = None,
                   follow_up: str = "", sensor: dict | None = None,
                   trigger_source: str = "agent", trace_id: str = "",
                   result: str = "") -> None:
    """执行器专用入口：构造摘要并异步入队。

    本函数**永不抛异常**：返回 None 即表示已尽力，失败信息只在日志里。
    """
    try:
        if not settings.NOTIFY_ENABLED:
            return
        if status not in ("executed", "pending_approval"):
            return
        brief = DecisionBrief(
            pond_id=pond_id,
            device_id=device_id,
            action=action,
            status=status,
            alert_type=alert_type,
            params=dict(params or {}),
            reason=reason or "",
            auxiliary_actions=list(auxiliary_actions or []) if settings.NOTIFY_INCLUDE_AUXILIARY else [],
            follow_up=follow_up or "",
            sensor=dict(sensor or {}),
            trigger_source=trigger_source,
            trace_id=trace_id,
            result=result or "",
        )
        dispatch_async(brief)
    except Exception as exc:
        logger.warning("[Notify] 组装推送内容失败 pond=%s: %s", pond_id, exc)


def reset_for_test() -> None:
    """清空队列、去重状态与渠道缓存（仅供测试）"""
    global _queue, _notifiers, _workers
    with _queue_lock:
        _queue = None
        _notifiers = None
        _workers = []
    with _dedup_lock:
        _recent.clear()

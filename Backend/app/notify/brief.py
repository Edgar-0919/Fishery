"""决策摘要：把一次设备动作组装成可读的推送文案

内容分三块：
1. 现状：关键指标当前值
2. 动作：做了什么 + 依据 + 执行状态
3. 建议：辅助操作（换水/减料/用药提醒）与复测建议

安全约束：辅助操作只是文本建议，不进入执行器；涉及用药必须写明「需人工确认」。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.alert_types import format_alert_title
from app.core.labels import COMMAND_LABELS as ACTION_LABELS
from app.core.labels import METRIC_LABELS, METRIC_UNITS, STATUS_LABELS

_TRIGGER_LABELS = {"agent": "Agent 决策", "manual": "人工操作", "scheduled": "定时任务"}


def _fmt_metric(key: str, value) -> str:
    """格式化单个指标：数值保留 2 位，None 直接跳过"""
    if not isinstance(value, (int, float)):
        return ""
    label = METRIC_LABELS.get(key, key)
    unit = METRIC_UNITS.get(key, "")
    return f"{label} {value:.2f}{unit}".strip()


@dataclass
class DecisionBrief:
    """一次动作的推送内容"""

    pond_id: str
    device_id: str
    action: str
    status: str = "executed"
    alert_type: str = ""
    params: dict = field(default_factory=dict)
    reason: str = ""
    auxiliary_actions: list[str] = field(default_factory=list)
    follow_up: str = ""
    sensor: dict = field(default_factory=dict)
    trigger_source: str = "agent"
    trace_id: str = ""
    result: str = ""

    @property
    def action_label(self) -> str:
        return ACTION_LABELS.get(self.action, self.action or "控制指令")

    @property
    def status_label(self) -> str:
        # 硬件未接线时不能写成「执行成功」：没有设备回执就没有执行结果
        if "[STUB]" in (self.result or "") or "[UNWIRED]" in (self.result or ""):
            return "已登记（设备未接线）"
        return STATUS_LABELS.get(self.status, self.status or "未知状态")

    def _metrics_line(self) -> str:
        order = (
            "dissolved_oxygen", "ammonia_nitrogen", "nitrite",
            "ph_value", "temperature", "ts_value", "water_level",
        )
        parts = [_fmt_metric(key, self.sensor.get(key)) for key in order]
        parts = [p for p in parts if p]
        return " ｜ ".join(parts)

    def to_text(self) -> str:
        """Markdown 文案（企业微信 / Bark / 通用 webhook 共用）"""
        title = format_alert_title(self.alert_type) or self.action_label
        lines = [f"【鱼塘告警】{self.pond_id} · {title}", "──────────────"]

        metrics = self._metrics_line()
        if metrics:
            lines.append(f"现状：{metrics}")

        params_text = ""
        if self.params:
            params_text = "（" + ", ".join(
                f"{k}={v}" for k, v in self.params.items()
            ) + "）"
        lines.append(f"动作：{self.action_label}{params_text}")
        lines.append(f"状态：{self.status_label}")

        if self.reason:
            lines.append(f"依据：{self.reason[:200]}")

        if self.auxiliary_actions or self.follow_up:
            lines.append("──────────────")
            lines.append("辅助操作（建议，需人工确认执行）")
            for item in self.auxiliary_actions:
                lines.append(f"· {item}")
            if self.follow_up:
                lines.append(f"复测：{self.follow_up}")

        lines.append("──────────────")
        source = _TRIGGER_LABELS.get(self.trigger_source, self.trigger_source)
        trace = f" ｜ trace {self.trace_id}" if self.trace_id else ""
        lines.append(f"来源：{source}{trace}")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        """结构化内容（通用 webhook 用）"""
        return {
            "pond_id": self.pond_id,
            "device_id": self.device_id,
            "action": self.action,
            "action_label": self.action_label,
            "status": self.status,
            "status_label": self.status_label,
            "alert_type": self.alert_type,
            "params": self.params,
            "reason": self.reason,
            "auxiliary_actions": self.auxiliary_actions,
            "follow_up": self.follow_up,
            "sensor": self.sensor,
            "trigger_source": self.trigger_source,
            "trace_id": self.trace_id,
            "text": self.to_text(),
        }

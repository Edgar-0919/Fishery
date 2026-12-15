"""决策推送：把执行动作与处置方案推送到手机端

与执行器的边界：
- 推送只在 ``device_commands`` 写入成功之后触发
- 推送失败必须不影响指令登记，因此对外只暴露 ``notify_command`` 这个
  「永不抛异常」的入口
"""

from app.notify.push import notify_command  # noqa: F401

__all__ = ["notify_command"]

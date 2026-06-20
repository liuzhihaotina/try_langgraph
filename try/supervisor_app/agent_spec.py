"""定义 worker agent 的统一规范。

Supervisor 通过 `AgentSpec` 暴露的元数据（name / description）
生成对应的"交接工具"（handoff tool），让 LLM 通过 tool calling
显式选择把任务转给哪个 agent。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

# 每个 agent 的 runnable 签名：输入用户指令字符串 -> 返回回答字符串
AgentRunnable = Callable[[str], str]


@dataclass(frozen=True)
class AgentSpec:
    """一个 worker agent 的对外契约。

    Attributes:
        name: 唯一标识，用作 supervisor handoff 工具名后缀，例如 "math"。
              只允许字母 / 数字 / 下划线，建议全小写。
        description: 给 supervisor LLM 看的能力说明（用英文/中文都行），
              决定 LLM 在什么情况下会把任务交给该 agent。
        run: 真正执行任务的函数；接收一段自然语言指令，返回最终回答。
    """

    name: str
    description: str
    run: AgentRunnable

    def handoff_tool_name(self) -> str:
        return f"transfer_to_{self.name}"

"""math_agent：负责所有算术运算。"""

from __future__ import annotations

from ...agent_spec import AgentSpec
from ...react_agent import build_react_agent
from .prompt import SYSTEM_PROMPT
from .tools import TOOLS

_run = build_react_agent(SYSTEM_PROMPT, TOOLS)

AGENT = AgentSpec(
    name="math",
    description=(
        "数学计算专家。擅长加减乘除、幂运算等数值计算，"
        "凡是涉及算术/数学的子任务都派给它。"
    ),
    run=_run,
)

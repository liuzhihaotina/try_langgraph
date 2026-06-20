"""human_input_agent：读取指定 .txt 文件，原样返回内容给上层。"""

from __future__ import annotations

from ...agent_spec import AgentSpec
from ...react_agent import build_react_agent
from .prompt import SYSTEM_PROMPT
from .tools import TOOLS

_run = build_react_agent(SYSTEM_PROMPT, TOOLS)

AGENT = AgentSpec(
    name="human_input",
    description=(
        "人类输入读取专家。当上游需要拿到本地某个 .txt（或其它文本）文件的"
        "完整原文时，把文件路径派给它。它会调用 read_text_file 工具读取并"
        "原样返回内容，不会做总结或改写。"
    ),
    run=_run,
)

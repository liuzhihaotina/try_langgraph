"""writer_agent：负责中文文本撰写，可选保存到本地。"""

from __future__ import annotations

from ...agent_spec import AgentSpec
from ...react_agent import build_react_agent
from .prompt import SYSTEM_PROMPT
from .tools import TOOLS

_run = build_react_agent(SYSTEM_PROMPT, TOOLS, temperature=0.7)

AGENT = AgentSpec(
    name="writer",
    description=(
        "中文写作专家。擅长把已有事实/数据润色成段落，"
        "可调用 save_note 工具把成稿保存到本地文件。"
    ),
    run=_run,
)

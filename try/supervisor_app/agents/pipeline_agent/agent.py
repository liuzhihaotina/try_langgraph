"""pipeline_agent：按要求依次执行固定流水线，并把全部输出写入 .log。"""

from __future__ import annotations

from ...agent_spec import AgentSpec
from ...react_agent import build_react_agent
from .prompt import SYSTEM_PROMPT
from .tools import TOOLS

_run = build_react_agent(SYSTEM_PROMPT, TOOLS)

AGENT = AgentSpec(
    name="pipeline",
    description=(
        "固定流水线执行专家。给它一段自然语言"
        "（例如 '执行流水线2、3、1，流水线3 入参=当前时间戳'），"
        "它会先查询可用流水线，再按顺序调用 scripts/ 下的脚本（.py 或 .sh），"
        "支持每条 0 或 1 个字符串入参，"
        "最终把本次所有步骤的命令、stdout、stderr 写入 logs/<timestamp>.log，"
        "并把日志路径与每步结果汇报给上层。"
    ),
    run=_run,
)

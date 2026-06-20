"""shell_agent：把自然语言目标翻译成 shell 命令并执行。"""

from __future__ import annotations

from ...agent_spec import AgentSpec
from ...react_agent import build_react_agent
from .prompt import SYSTEM_PROMPT
from .tools import TOOLS

_run = build_react_agent(SYSTEM_PROMPT, TOOLS)

AGENT = AgentSpec(
    name="shell",
    description=(
        "终端命令执行专家。可以把自然语言目标翻译成 shell 命令并在本机执行，"
        "适合：查看当前目录文件、查询系统信息、运行已有脚本、读取文件内容、"
        "调用 git/python/pip/node 等已安装命令；"
        "对疑似破坏性命令（rm -rf /、格式化、关机等）会自动拒绝。"
    ),
    run=_run,
)

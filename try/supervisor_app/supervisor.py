"""Tool-Calling Supervisor。

设计思路（与 langgraph-supervisor 一致）：
- Supervisor 本质上也是一个 ReAct 风格的 LLM 节点。
- 对每个 worker agent，我们用 `@tool` 动态生成一个 "transfer_to_<name>"
  工具，参数是 `task: str`。
- Supervisor LLM 通过 tool_call 来"派单"，工具内部直接调用对应 worker
  的 `run(task)` 并把结果作为 ToolMessage 返回。
- Supervisor 继续根据 ToolMessage 决定：再派单 / 自己回答 / 结束。
"""

from __future__ import annotations

from typing import Dict, List

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import StructuredTool
from langgraph.graph import END, START, MessagesState, StateGraph

from .agent_spec import AgentSpec
from .config import build_llm
from .tools import discover_tools



# ---------------------------------------------------------------------------
# Handoff tool 生成
# ---------------------------------------------------------------------------
def _make_handoff_tool(spec: AgentSpec) -> StructuredTool:
    """为某个 worker agent 生成一个 handoff 工具。"""

    def _handoff(task: str) -> str:
        return spec.run(task)

    return StructuredTool.from_function(
        func=_handoff,
        name=spec.handoff_tool_name(),
        description=(
            f"Delegate a task to the `{spec.name}` agent.\n"
            f"Agent capability: {spec.description}\n"
            "Parameter `task` should be a self-contained natural language "
            "instruction with all context the sub-agent needs."
        ),
    )


# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------
_DEFAULT_SUPERVISOR_PROMPT = """你是一个多智能体团队的 supervisor。

你有两类工具可用：

A. **handoff 工具**（形如 `transfer_to_<agent>`）：把复杂/专业子任务派给下属 agent。
B. **公共工具**（来自 `tools/` 包）：可以由你直接调用的轻量原子工具，
   不需要经过下属 agent，省一次 LLM 调用。

规则：

1. 收到用户请求后，先判断要用 handoff 还是直接调用公共工具：
   - 简单、单步、原子的需求（如"测试一下工具"、ping、读时间等）→ 直接用公共工具。
   - 多步推理 / 专业领域 / 需要内部上下文 → 用 handoff 派给对应 agent。
2. 每次调用 handoff 工具时，`task` 参数必须是**完整且自包含**的指令，
   包含所有上下文（不要让 sub-agent 看不到原始问题）。
3. 一个 agent / 工具处理完后，根据其返回结果决定：
   - 还需要继续调用其它工具 / agent → 再发 tool_call。
   - 已经足够回答用户 → 直接给出最终答复（不要再发 tool_call）。
4. 不要捏造结果；如果工具或 sub-agent 报错或信息不足，向用户说明情况。
5. 你最终对用户的回答必须是清晰、完整的中文（除非用户用其他语言提问）。

当前可用的下属 agent 列表如下：
{agent_list}

当前可由你直接调用的公共工具列表如下：
{tool_list}
"""


def _format_agent_list(specs: Dict[str, AgentSpec]) -> str:
    lines = []
    for name, spec in specs.items():
        lines.append(f"- {name}: {spec.description}")
    return "\n".join(lines) if lines else "(无)"


def _format_tool_list(tools) -> str:
    lines = []
    for t in tools:
        desc = (t.description or "").strip().splitlines()[0] if t.description else ""
        lines.append(f"- {t.name}: {desc}")
    return "\n".join(lines) if lines else "(无)"



# ---------------------------------------------------------------------------
# Supervisor graph
# ---------------------------------------------------------------------------
def build_supervisor(
    specs: Dict[str, AgentSpec],
    *,
    extra_prompt: str | None = None,
    model: str | None = None,
    temperature: float = 0.0,
    recursion_limit: int = 50,
):
    """根据 worker agents 构造 supervisor 可运行对象。

    返回的对象提供 `.invoke(user_input: str)` 方法，返回完整 messages 列表，
    方便外层打印/调试。
    """
    if not specs:
        raise RuntimeError("没有注册任何 worker agent，无法构造 supervisor。")

    handoff_tools = [_make_handoff_tool(s) for s in specs.values()]
    common_tools = discover_tools()  # tools/ 下的公共工具，供 supervisor 直接调用
    all_tools = handoff_tools + common_tools
    tools_by_name = {t.name: t for t in all_tools}

    system_prompt = _DEFAULT_SUPERVISOR_PROMPT.format(
        agent_list=_format_agent_list(specs),
        tool_list=_format_tool_list(common_tools),
    )
    if extra_prompt:
        system_prompt += "\n\n额外要求：\n" + extra_prompt

    llm = build_llm(model=model, temperature=temperature).bind_tools(all_tools)


    def llm_call(state: MessagesState):
        msgs: List[BaseMessage] = [SystemMessage(content=system_prompt)] + list(
            state["messages"]
        )
        return {"messages": [llm.invoke(msgs)]}

    def tool_node(state: MessagesState):
        last = state["messages"][-1]
        outs: List[ToolMessage] = []
        for call in last.tool_calls:
            tool = tools_by_name.get(call["name"])
            if tool is None:
                outs.append(
                    ToolMessage(
                        content=f"未知工具: {call['name']}",
                        name=call["name"],
                        tool_call_id=call["id"],
                    )
                )
                continue
            try:
                result = tool.invoke(call["args"])
            except Exception as e:
                result = f"工具执行出错: {e!r}"

            outs.append(
                ToolMessage(
                    content=str(result),
                    name=call["name"],
                    tool_call_id=call["id"],
                )
            )
        return {"messages": outs}

    def should_continue(state: MessagesState) -> str:
        last = state["messages"][-1]
        if getattr(last, "tool_calls", None):
            return "handoff"
        return END

    builder = StateGraph(MessagesState)
    builder.add_node("supervisor_llm", llm_call)
    builder.add_node("handoff", tool_node)
    builder.add_edge(START, "supervisor_llm")
    builder.add_conditional_edges(
        "supervisor_llm", should_continue, ["handoff", END]
    )
    builder.add_edge("handoff", "supervisor_llm")
    graph = builder.compile()

    class _SupervisorApp:
        def __init__(self):
            self.graph = graph
            self.system_prompt = system_prompt
            self.agent_specs = specs

        def invoke(self, user_input: str, *, prior_messages=None):
            """运行 supervisor。

            Args:
                user_input: 本次用户输入。
                prior_messages: 可选的"历史上下文消息"，会拼到本次
                    HumanMessage 之前，让 supervisor 看见跨次执行的对话。
            """
            prior = list(prior_messages) if prior_messages else []
            return self.graph.invoke(
                {"messages": prior + [HumanMessage(content=user_input)]},
                config={"recursion_limit": recursion_limit},
            )

        def final_answer(
            self, user_input: str, *, prior_messages=None
        ) -> str:
            result = self.invoke(user_input, prior_messages=prior_messages)
            for m in reversed(result["messages"]):
                if isinstance(m, AIMessage) and not getattr(
                    m, "tool_calls", None
                ):
                    return (
                        m.content
                        if isinstance(m.content, str)
                        else str(m.content)
                    )
            return ""

    return _SupervisorApp()

"""通用的 ReAct/Tool-Calling worker agent 构造器。

每个具体 agent 只需提供：
- prompt（system prompt）
- tools（一组 @tool 装饰过的函数）

然后调用 `build_react_agent(prompt, tools)` 即可得到一个
`Callable[[str], str]`，可以直接塞进 `AgentSpec.run`。

之所以单独抽出来，是为了让 agents/<name>/agent.py 里
不再重复实现 graph 拼装，新增 agent 时只关注 prompt + tools。
"""

from __future__ import annotations

from typing import Callable, Iterable, List

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, MessagesState, StateGraph

from .config import build_llm


def build_react_agent(
    prompt: str,
    tools: Iterable[BaseTool],
    *,
    model: str | None = None,
    temperature: float = 0.0,
    recursion_limit: int = 25,
) -> Callable[[str], str]:
    """构造一个 ReAct agent，并返回一个可调用对象。

    调用方式：
        run = build_react_agent("你是数学专家", tools=[add, multiply])
        answer = run("3+4 等于多少？")
    """
    tools = list(tools)
    tools_by_name = {t.name: t for t in tools}
    llm = build_llm(model=model, temperature=temperature).bind_tools(tools)

    def llm_call(state: MessagesState):
        msgs: List[BaseMessage] = [SystemMessage(content=prompt)] + list(
            state["messages"]
        )
        ai_msg = llm.invoke(msgs)
        return {"messages": [ai_msg]}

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
            except Exception as e:  # 把工具异常也吐回给 LLM，让它自我修正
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
            return "tool_node"
        return END

    builder = StateGraph(MessagesState)
    builder.add_node("llm_call", llm_call)
    builder.add_node("tool_node", tool_node)
    builder.add_edge(START, "llm_call")
    builder.add_conditional_edges(
        "llm_call", should_continue, ["tool_node", END]
    )
    builder.add_edge("tool_node", "llm_call")
    graph = builder.compile()

    def run(instruction: str) -> str:
        result = graph.invoke(
            {"messages": [HumanMessage(content=instruction)]},
            config={"recursion_limit": recursion_limit},
        )
        # 取最后一条 AIMessage 的纯文本作为返回
        for m in reversed(result["messages"]):
            if isinstance(m, AIMessage) and not getattr(m, "tool_calls", None):
                return m.content if isinstance(m.content, str) else str(m.content)
        return ""

    return run

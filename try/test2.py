"""
LangGraph 官方 ReAct/Tool-calling Agent 完整可运行示例。

原文档片段（只贴了 graph 拼装部分）跑不起来，因为没有 import，
也没有定义 llm_call / tool_node / should_continue / 工具 等。
本文件补齐了这些缺失部分，依赖与 try/test.py 相同：

    pip install -U langgraph langchain-openai python-dotenv

需要在项目根目录的 .env 配好：
    OPENAI_API_KEY=...
    OPENAI_BASE_URL=...     # 任意 OpenAI 兼容服务
    OPENAI_MODEL=...        # 必须支持 tool calling 的模型

运行：
    python try/test2.py
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, MessagesState, StateGraph

# 让本脚本无论从哪里运行，都能 import 到同目录的 history_store
sys.path.insert(0, str(Path(__file__).resolve().parent))
from history_store import append_session, load_history_messages  # noqa: E402

# ---------------------------------------------------------------------------
# 0) 读取上一级目录的 .env
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

HISTORY_SOURCE = "test2"

API_KEY = os.getenv("OPENAI_API_KEY")
BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

if not API_KEY:
    raise RuntimeError("未检测到 OPENAI_API_KEY，请在 .env 中配置后再运行。")


# ---------------------------------------------------------------------------
# 1) 定义工具
# ---------------------------------------------------------------------------
@tool
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


@tool
def multiply(a: int, b: int) -> int:
    """Multiply two integers."""
    return a * b


tools = [add, multiply]
tools_by_name = {t.name: t for t in tools}


# ---------------------------------------------------------------------------
# 2) 绑定工具的 LLM
# ---------------------------------------------------------------------------
llm = ChatOpenAI(
    model=MODEL,
    api_key=API_KEY,
    base_url=BASE_URL,
    temperature=0,
)
llm_with_tools = llm.bind_tools(tools)


# ---------------------------------------------------------------------------
# 3) 节点定义
# ---------------------------------------------------------------------------
def llm_call(state: MessagesState):
    """让 LLM 看完整对话历史，决定回答 or 调用工具。"""
    system_msg = SystemMessage(
        content="You are a helpful assistant. Use tools when needed."
    )
    response = llm_with_tools.invoke([system_msg] + state["messages"])
    return {"messages": [response]}


def tool_node(state: MessagesState):
    """执行上一条 AIMessage 里的所有 tool_calls，并返回 ToolMessage。"""
    last_msg = state["messages"][-1]
    tool_messages = []
    for call in last_msg.tool_calls:
        tool_obj = tools_by_name[call["name"]]
        result = tool_obj.invoke(call["args"])
        tool_messages.append(
            ToolMessage(
                content=str(result),
                name=call["name"],
                tool_call_id=call["id"],
            )
        )
    return {"messages": tool_messages}


def should_continue(state: MessagesState) -> str:
    """如果最后一条 AIMessage 还在调用工具 -> 继续；否则结束。"""
    last_msg = state["messages"][-1]
    if getattr(last_msg, "tool_calls", None):
        return "tool_node"
    return END


# ---------------------------------------------------------------------------
# 4) 组装 graph
# ---------------------------------------------------------------------------
agent_builder = StateGraph(MessagesState)
agent_builder.add_node("llm_call", llm_call)
agent_builder.add_node("tool_node", tool_node)

agent_builder.add_edge(START, "llm_call")
agent_builder.add_conditional_edges(
    "llm_call",
    should_continue,
    ["tool_node", END],
)
agent_builder.add_edge("tool_node", "llm_call")

agent = agent_builder.compile()


# ---------------------------------------------------------------------------
# 5) 可选：把 graph 画出来（需要装 IPython 和能联网生成 mermaid 图）
# ---------------------------------------------------------------------------
# 图片输出目录：try/png/
PNG_DIR = Path(__file__).resolve().parent / "png"


def save_graph_png(filename: str = "agent_graph.png") -> None:
    try:
        PNG_DIR.mkdir(parents=True, exist_ok=True)  # 不存在就自动创建
        out_path = PNG_DIR / filename
        png_bytes = agent.get_graph(xray=True).draw_mermaid_png()
        out_path.write_bytes(png_bytes)
        print(f"[graph] 已保存到 {out_path}")
    except Exception as e:  # 没装 IPython / 无法联网都会失败，跳过即可
        print(f"[graph] 跳过绘图：{e}")


# ---------------------------------------------------------------------------
# 6) 运行
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    save_graph_png("agent_graph.png")

    user_input = "56的3次幂是多少？"

    # 载入跨次执行的历史，拼到本次 messages 之前
    prior = load_history_messages(HISTORY_SOURCE)
    if prior:
        print(f"[history] 载入 {len(prior)} 条历史消息作为上下文")

    messages = prior + [HumanMessage(content=user_input)]
    result = agent.invoke({"messages": messages})

    print("\n=== 对话过程 ===")
    for m in result["messages"]:
        m.pretty_print()

    # 落盘本次会话，供下次启动复用
    path = append_session(
        HISTORY_SOURCE,
        user_input=user_input,
        messages=result["messages"],
    )
    print(f"\n[history] 本次会话已追加到 {path}")

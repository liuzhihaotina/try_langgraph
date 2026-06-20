"""
LangGraph 最小示例：把 mock_llm 替换成"真正的"OpenAI 兼容 LLM。

只要某个服务实现了 OpenAI 的 /v1/chat/completions 协议
（OpenAI、DeepSeek、Moonshot、Qwen DashScope-compatible、
 SiliconFlow、Ollama、vLLM、One-API、本地 LM Studio ……）
都可以用 langchain_openai.ChatOpenAI 直连，只需改 base_url + api_key + model。

用法：
1. 在同目录新建 .env 文件（或设置环境变量），内容示例：
       OPENAI_API_KEY=sk-xxxxxx
       OPENAI_BASE_URL=https://api.deepseek.com/v1
       OPENAI_MODEL=deepseek-chat
2. 运行：python test.py
"""

import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, MessagesState, START, END

# 读取 .env 里的配置
load_dotenv()

API_KEY = os.getenv("OPENAI_API_KEY")
BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

if not API_KEY:
    raise RuntimeError(
        "未检测到 OPENAI_API_KEY，请在 .env 或环境变量中配置后再运行。"
    )

# 1) 构造一个 OpenAI 兼容的 chat 模型
llm = ChatOpenAI(
    model=MODEL,
    api_key=API_KEY,
    base_url=BASE_URL,
    temperature=0.7,
    # timeout=60,
    # max_retries=2,
)


# 2) 定义节点：把 state 里的 messages 丢给 LLM，返回 AI 消息
def chat_llm(state: MessagesState):
    ai_msg = llm.invoke(state["messages"])
    # MessagesState 用 add_messages reducer，返回的列表会被追加进 state
    return {"messages": [ai_msg]}


# 3) 构造 graph：START -> chat_llm -> END
graph = StateGraph(MessagesState)
graph.add_node(chat_llm)
graph.add_edge(START, "chat_llm")
graph.add_edge("chat_llm", END)
app = graph.compile()


if __name__ == "__main__":
    user_input = "用一句话介绍 LangGraph，并且回复一首关于编程的诗。"
    print(f"[user] {user_input}\n")

    result = app.invoke(
        {"messages": [{"role": "user", "content": user_input}]}
    )

    print("=== 消息列表 ===")
    for m in result["messages"]:
        role = getattr(m, "type", None) or m.get("role")
        content = getattr(m, "content", None) or m.get("content")
        print(f"[{role}] {content}")

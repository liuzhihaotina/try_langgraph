# LangGraph 最小示例

把官方的 `mock_llm` 示例改造成接入「OpenAI 兼容」的真实 LLM。

## 1. 安装依赖

```bash
pip install -U langgraph langchain-openai python-dotenv
```

## 2. 配置 .env

把 `.env.example` 复制为 `.env`，填入你使用的 OpenAI 兼容服务信息：

```env
OPENAI_API_KEY=sk-xxxxxx
OPENAI_BASE_URL=https://api.deepseek.com/v1   # 任意 OpenAI 兼容地址
OPENAI_MODEL=deepseek-chat
```

支持的服务示例（详见 `.env.example`）：
- OpenAI 官方：`https://api.openai.com/v1`
- DeepSeek：`https://api.deepseek.com/v1`
- 阿里百炼 DashScope 兼容模式：`https://dashscope.aliyuncs.com/compatible-mode/v1`
- Moonshot Kimi：`https://api.moonshot.cn/v1`
- 本地 Ollama：`http://localhost:11434/v1`
- vLLM / LM Studio / One-API 等任何实现 `/v1/chat/completions` 的服务

## 3. 运行

```bash
python test.py
```

预期输出（模型回答内容会随模型不同而变化）：

```
[user] 用一句话介绍 LangGraph。

=== 消息列表 ===
[human] 用一句话介绍 LangGraph。
[ai] LangGraph 是一个用于构建有状态、可循环的 LLM 应用工作流的框架……
```

## 4. 代码要点

- `StateGraph(MessagesState)`：使用内置 `MessagesState`，自动用 `add_messages` reducer 追加消息。
- `ChatOpenAI(model=..., api_key=..., base_url=...)`：只要服务兼容 OpenAI 协议，改 `base_url` 即可换模型厂商。
- 节点 `chat_llm` 调用 `llm.invoke(state["messages"])`，返回 `{"messages": [ai_msg]}` 即可让 graph 自动累计对话历史。
- `graph.compile()` 后可调用 `invoke / stream / ainvoke / astream` 等方法。

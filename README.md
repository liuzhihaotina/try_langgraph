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

## 5. 跨次执行的对话历史

`try/` 下三个入口（`test.py` / `test2.py` / `supervisor_app/main.py`）都接入了
统一的轻量级历史存储模块 `try/history_store.py`：每次脚本运行结束时把完整
`messages` 追加到磁盘，下次启动时自动把最近 N 轮历史拼回 LLM 上下文，从而获得
"跨次执行可记忆"的对话体验。

### 5.1 存储位置

```
try/history/
  test/             # 来源于 try/test.py
    2026-06-20.jsonl
    2026-06-19.jsonl
  test2/            # 来源于 try/test2.py
    2026-06-20.jsonl
  supervisor_app/   # 来源于 try/supervisor_app/main.py
    2026-06-20.jsonl
```

- 三个入口分别使用独立 `source`，历史互不污染。
- 每行 JSON 是一次脚本执行，含 `ts` / `user_input` / `messages`，可直接用编辑器查看，也可手动删除整个目录、某个 source 子目录或某天的 `.jsonl`。
- `.gitignore` 已忽略 `try/history`，不会进入版本控制。

### 5.2 控制载入多少轮历史

默认载入最近 **10 轮**（一轮 ≈ 一次 user + 后续 assistant/tool 消息），通过环境变量 `HISTORY_MAX_TURNS` 调整：

```bash
# 跨平台（Python 内部读取环境变量即可）
# PowerShell
$env:HISTORY_MAX_TURNS=5; python try/test.py

# CMD
set HISTORY_MAX_TURNS=5 && python try/test.py

# bash / zsh
HISTORY_MAX_TURNS=5 python try/test.py
```

**需要"无记忆"运行**（完全不读历史，仅本次会话）：

```bash
HISTORY_MAX_TURNS=0 python try/test.py
```

> 提示：上下文长度对响应延迟影响较小（10 轮通常只多几 KB token，百毫秒级），
> 但会**增加 token 消耗**。如果对话里包含大段工具输出，建议把
> `HISTORY_MAX_TURNS` 设为 3~5，既省 token 又能让模型聚焦最近上下文。

### 5.3 清理历史（CLI）

`try/history_store.py` 自带命令行工具：

```bash
# 列出所有历史文件
python try/history_store.py list

# 清空某来源（删除整个目录）
python try/history_store.py clear test
python try/history_store.py clear supervisor_app

# 只删某来源指定日期的文件
python try/history_store.py clear test --date 2026-06-19

# 清空全部历史
python try/history_store.py clear all
```

也可以直接在文件管理器里删除任意 `.jsonl` 或子目录，效果完全等价。

### 5.4 实现要点

- 历史中的 `tool_calls`（AI 决定调用工具）和 `ToolMessage`（工具返回）在回放时会被**降级成纯文本说明**，避免重新触发工具或出现 `tool_call_id` 对不上的 400 错误。
- 加载历史时按"轮"截断：从最后一条用户消息往前数 `HISTORY_MAX_TURNS` 轮，保证拼回的上下文以 `HumanMessage` 起头、对话连贯。
- `supervisor_app.supervisor.build_supervisor()` 返回的 `_SupervisorApp` 多了一个 `prior_messages=` 参数，便于主入口把历史注入到 supervisor 看到的初始 state。



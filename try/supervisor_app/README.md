# supervisor_app

模仿 [`langgraph-supervisor`](https://github.com/langchain-ai/langgraph) 思路，
基于 **Tool-Calling 的 Supervisor Pattern** 实现的极简多智能体框架。

> Supervisor 自己不答专业问题，而是通过 `transfer_to_<agent>` 工具，
> 把任务派发给最合适的下属 agent；下属 agent 自己是个 ReAct，
> 完成后把结果作为 `ToolMessage` 回传给 supervisor，supervisor 再决定继续
> 派单还是给用户最终答复。

## 目录结构

```
try/supervisor_app/
├── README.md
├── __init__.py
├── config.py             # 读取 .env，提供统一的 LLM 工厂 build_llm()
├── agent_spec.py         # AgentSpec 契约：name / description / run(str)->str
├── registry.py           # 自动发现 agents/ 下所有 worker agent
├── react_agent.py        # 通用 ReAct/Tool-Calling worker 构造器
├── supervisor.py         # Supervisor graph + handoff 工具生成
├── main.py               # 入口脚本
├── tools/                # 公共工具包：supervisor 直接绑定 + sub-agent 可复用
│   ├── __init__.py       # discover_tools() 自动扫描
│   └── test_tool.py      # 示例：say_test，返回"这是一个测试"
└── agents/               # 所有 worker agent 都放这里

    ├── __init__.py
    ├── math_agent/
    │   ├── __init__.py
    │   ├── prompt.py     # SYSTEM_PROMPT
    │   ├── tools.py      # TOOLS（@tool 装饰）
    │   └── agent.py      # AGENT = AgentSpec(...)
    └── writer_agent/
        ├── __init__.py
        ├── prompt.py
        ├── tools.py
        └── agent.py
```

## 运行

依赖在项目根目录已经装过（`langgraph` / `langchain-openai` / `python-dotenv`），
确保 `langgraph_v1/.env` 已配置：

```env
OPENAI_API_KEY=sk-xxxx
OPENAI_BASE_URL=https://api.deepseek.com/v1   # 或其它 OpenAI 兼容地址
OPENAI_MODEL=deepseek-chat                    # 需要支持 tool calling
```

在 `langgraph_v1/` 目录下运行：

```bash
# 跑默认 demo
python -m try.supervisor_app.main

# 或自定义问题
python -m try.supervisor_app.main "帮我算 12 的 3 次幂，并写一段 50 字解说"
```

也可以直接：

```bash
python try/supervisor_app/main.py "..."
```

## 新增 / 删除 / 更换 worker agent

### 新增

1. 在 `agents/` 下新建一个目录，比如 `agents/translator_agent/`。
2. 至少包含 4 个文件：
   - `__init__.py`（空即可）
   - `prompt.py`：定义 `SYSTEM_PROMPT`
   - `tools.py`：用 `@tool` 装饰需要的工具，并导出 `TOOLS = [...]`
   - `agent.py`：
     ```python
     from ...agent_spec import AgentSpec
     from ...react_agent import build_react_agent
     from .prompt import SYSTEM_PROMPT
     from .tools import TOOLS

     AGENT = AgentSpec(
         name="translator",
         description="中英互译专家……",
         run=build_react_agent(SYSTEM_PROMPT, TOOLS),
     )
     ```
3. 不需要改其它任何文件。`registry.discover_agents()` 会自动发现。

### 临时禁用

把目录改名加前缀下划线，例如 `_writer_agent`，registry 会跳过。

### 删除

直接删除对应目录即可。

### 完全自定义某个 agent

`AgentSpec.run` 只是一个 `Callable[[str], str]`，所以你也可以**不用**
`build_react_agent`，自己写一个完全不同的实现（普通函数、
另一种 graph、远程 HTTP 调用 etc.）塞进去即可。

## 设计要点

- **强解耦**：worker agent 只暴露 `name / description / run(str)->str`，
  Supervisor 完全不知道下属内部用了什么 LLM、工具、graph，便于热插拔。
- **Tool-Calling Supervisor**：每个 worker 在 supervisor 看来就是一个
  `transfer_to_<name>(task: str)` 工具，由 LLM 决定调用顺序，天然支持
  多次派单、循环协作。
- **统一 LLM 工厂**：所有模型都从 `config.build_llm()` 出来，
  改一个地方就能换模型/服务商。
- **自动发现**：新加 agent 不用动 supervisor / main / registry。

## 公共工具（tools/）

`tools/` 用于放可以**被 supervisor LLM 直接调用**的轻量、原子工具
（不需要包装成一个 worker agent 的那种）。

- 启动时，`build_supervisor()` 会调用 `tools.discover_tools()`
  自动扫描该目录下所有 `@tool` 装饰过的工具，
  和 `transfer_to_<agent>` handoff 工具一起 `bind_tools` 给 supervisor LLM。
- Supervisor 在系统 prompt 里能看到这些工具的名字 / 简介，并据此决定
  「自己直接调」还是「派给某个 agent」。
- sub-agent 想复用同一个工具，直接在自己的 `tools.py` 里 import 即可：

  ```python
  from ...tools.test_tool import say_test
  TOOLS = [say_test, ...]
  ```

### 新增一个公共工具

1. 在 `tools/` 下新建 `xxx_tool.py`。
2. 用 `@tool` 装饰函数；**docstring 要写清楚"什么时候该调用我"**，
   因为这段会直接进 LLM 的工具 schema：

   ```python
   from langchain_core.tools import tool

   @tool
   def now() -> str:
       """Return the current local time. Call this when user asks for time."""
       from datetime import datetime
       return datetime.now().isoformat()
   ```

3. 不需要改其它任何文件，重启即可生效。
4. 临时禁用某个工具：文件名前面加下划线，比如 `_now.py`。

### 示例：say_test

`tools/test_tool.py` 里的 `say_test()` 用于链路 smoke-test，
对用户说"测试一下工具"之类的话，supervisor 会直接调用它并返回
"这是一个测试"，全程只有 2 次 LLM 调用，不经过任何 worker agent。



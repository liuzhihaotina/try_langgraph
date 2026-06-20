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
└── agents/               # 所有 worker agent 都放这里
    ├── __init__.py
    ├── math_agent/
    │   ├── __init__.py
    │   ├── prompt.py     # SYSTEM_PROMPT
    │   ├── tools.py      # TOOLS（@tool 装饰）
    │   └── agent.py      # AGENT = AgentSpec(...)
    ├── writer_agent/
    │   ├── __init__.py
    │   ├── prompt.py
    │   ├── tools.py
    │   └── agent.py
    ├── shell_agent/                # 终端命令执行 agent（带安全护栏）
    │   ├── __init__.py
    │   ├── prompt.py
    │   ├── tools.py                # run_command(command, cwd?, timeout?)
    │   └── agent.py
    ├── human_input_agent/          # 交互式问答 agent（终端 input()）
    │   ├── __init__.py
    │   ├── prompt.py
    │   ├── tools.py                # ask_human(prompt)
    │   └── agent.py
    └── pipeline_agent/             # 固定流水线编排 agent
        ├── __init__.py
        ├── prompt.py
        ├── tools.py                # read_command_file / list_pipelines / run_pipelines
        ├── pipelines.py            # 流水线注册表
        ├── agent.py
        ├── scripts/                # 三个示例脚本：pipeline_1.py / 2.py / 3.sh
        ├── commands/               # 示例 .txt 指令（demo.txt）
        └── logs/                   # 每次执行落盘的时间戳 .log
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

### 跳过 supervisor，直跑某个子 agent（调试 / 省 LLM 调用）

```bash
# 直接把整段 query 喂给 pipeline_agent
python try/supervisor_app/main.py --direct=pipeline \
  "执行固定流水线，要求在 try/supervisor_app/agents/pipeline_agent/commands/demo.txt"

# 直接调 shell_agent / writer_agent / math_agent / human_input
python try/supervisor_app/main.py --direct=shell "看一下当前项目根目录有哪些文件"
```

适用场景：单 agent 调试、规避 OpenAI 兼容服务的速率限制（少一半 LLM 调用）。

### pipeline_agent 用法

1. 在 `agents/pipeline_agent/commands/` 放一个 `.txt`，描述执行要求，例如：
   ```
   执行流水线2、3、1，其中流水线2直接执行、无需额外入参，
   流水线3的入参为当前时间戳的字符串，流水线1的入参为"这是一个测试"
   ```
2. 触发：
   ```bash
   python try/supervisor_app/main.py --direct=pipeline \
     "执行固定流水线，要求在 try/supervisor_app/agents/pipeline_agent/commands/demo.txt"
   ```
3. 结果：`agents/pipeline_agent/logs/<timestamp>.log` 落盘，
   头部记录原始 `.txt` 内容 + 解析出的执行计划，下面是每一步的
   `cmd / returncode / stdout / stderr`。
4. 想新增/修改流水线：编辑 `agents/pipeline_agent/pipelines.py` 的
   `PIPELINES` 字典，并在 `scripts/` 下放对应脚本。

> Windows 备注：
> - 跑 `.sh` 流水线需要 Git Bash（已在 `tools.py` 的 `_BASH_CANDIDATES`
>   里写死了优先级；如路径不同请改之），**不会**用 `C:\Windows\System32\bash.exe`
>   （那是 WSL launcher，处理 Windows 绝对路径会出错）。
> - 跑 Python 子脚本时强制设置了 `PYTHONUTF8=1` / `PYTHONIOENCODING=utf-8`，
>   避免中文 stdout 被 GBK 编码搞乱。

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

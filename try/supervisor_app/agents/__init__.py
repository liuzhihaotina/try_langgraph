"""所有 worker agent 包。

约定（很重要）：
- 每个 worker agent 是 `supervisor_app/agents/<name>/` 下的一个子包。
- 子包内必须实现 `agent.py`，并暴露一个模块级变量 `AGENT`，类型为
  `supervisor_app.agent_spec.AgentSpec`。
- `registry.discover_agents()` 会自动扫描本目录，凡是包含 `AGENT`
  的子包都会被加载注册，无需手动改任何文件。

新增 agent：复制一个现有目录，改名、改 prompt / tools / AGENT 即可。
删除 agent：直接删掉对应子目录。
禁用 agent：把目录名加前缀下划线（如 `_writer`）即可被跳过。
"""

"""项目级公共 tools 包。

这里存放可以被多个 agent 共享、或直接给 supervisor 调用的工具函数。
每个工具用 `@tool` 装饰，方便直接 `bind_tools` 给 LLM。

两种用法：

1) Supervisor 直接调用（默认）
   `supervisor.build_supervisor(...)` 会自动调用 `discover_tools()`
   把这里的所有工具绑定给 supervisor LLM，无需经过 worker agent，
   省一次 LLM 调用。

2) Sub-agent 复用
   在某个 agent 的 tools.py 里：
       from ...tools.test_tool import say_test
       TOOLS = [say_test, ...其它私有工具]

发现规则：
- 扫描本包下所有非下划线开头的子模块。
- 收集模块里所有 `BaseTool` 实例（一般是 `@tool` 装饰过的函数）。
- 也支持模块显式提供 `TOOLS = [...]` 列表。
- 子模块名以 "_" 开头视为禁用。
"""

from __future__ import annotations

import importlib
import pkgutil
from typing import List

from langchain_core.tools import BaseTool


def discover_tools() -> List[BaseTool]:
    """自动扫描本包，返回所有可用的公共工具列表。"""
    found: dict[str, BaseTool] = {}
    for module_info in pkgutil.iter_modules(__path__):
        if module_info.ispkg:
            continue
        if module_info.name.startswith("_"):
            continue

        mod = importlib.import_module(f"{__name__}.{module_info.name}")

        # 1) 优先使用模块显式定义的 TOOLS
        explicit = getattr(mod, "TOOLS", None)
        if explicit:
            candidates = list(explicit)
        else:
            # 2) 否则扫描模块顶层所有 BaseTool 实例
            candidates = [
                obj
                for obj in vars(mod).values()
                if isinstance(obj, BaseTool)
            ]

        for tool in candidates:
            if not isinstance(tool, BaseTool):
                continue
            if tool.name in found:
                # 重名时保留先发现的，避免静默覆盖
                continue
            found[tool.name] = tool

    return list(found.values())


__all__ = ["discover_tools"]

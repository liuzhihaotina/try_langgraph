"""自动发现 agents/ 下的所有 worker agent。"""

from __future__ import annotations

import importlib
import pkgutil
from typing import Dict

from .agent_spec import AgentSpec
from . import agents as _agents_pkg


def discover_agents() -> Dict[str, AgentSpec]:
    """扫描 `supervisor_app.agents` 子包，收集所有 `AGENT` 变量。

    返回：{ agent_name: AgentSpec }
    跳过规则：子包名以 "_" 开头视为禁用。
    """
    found: Dict[str, AgentSpec] = {}
    for module_info in pkgutil.iter_modules(_agents_pkg.__path__):
        if not module_info.ispkg:
            continue
        if module_info.name.startswith("_"):
            continue  # 禁用的 agent

        full_name = f"{_agents_pkg.__name__}.{module_info.name}.agent"
        try:
            mod = importlib.import_module(full_name)
        except ModuleNotFoundError:
            # 这个子包没实现 agent.py，跳过
            continue

        spec = getattr(mod, "AGENT", None)
        if not isinstance(spec, AgentSpec):
            raise RuntimeError(
                f"{full_name} 必须暴露一个 AGENT: AgentSpec 变量"
            )
        if spec.name in found:
            raise RuntimeError(f"发现重复 agent 名: {spec.name}")
        found[spec.name] = spec
    return found

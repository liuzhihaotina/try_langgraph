"""流水线注册表。

新增/删除/改名/换脚本，**只改这一个文件**。

每条流水线一个 key（建议用字符串 "1", "2", ... 或描述性的名字），值为：

    {
        "script": "scripts/xxx.py" 或 "scripts/xxx.sh",  # 相对 pipeline_agent/ 的路径
        "kind":   "py" | "sh",                            # 决定用哪个解释器
        "description": "简短说明",                          # 给 LLM 看的
        "takes_arg": True | False,                        # 是否接受 1 个入参
    }
"""

from __future__ import annotations

from typing import Dict, TypedDict


class PipelineDef(TypedDict):
    script: str
    kind: str          # "py" or "sh"
    description: str
    takes_arg: bool


PIPELINES: Dict[str, PipelineDef] = {
    "1": {
        "script": "scripts/pipeline_1.py",
        "kind": "py",
        "description": "示例流水线 1：把传入的文本回显并打印长度（带 1 个字符串入参）。",
        "takes_arg": True,
    },
    "2": {
        "script": "scripts/pipeline_2.py",
        "kind": "py",
        "description": "示例流水线 2：打印当前 Python 版本和工作目录（无需入参）。",
        "takes_arg": False,
    },
    "3": {
        "script": "scripts/pipeline_3.sh",
        "kind": "sh",
        "description": "示例流水线 3：打印一条带时间戳的问候（带 1 个字符串入参）。",
        "takes_arg": True,
    },
}

"""项目入口：构建 supervisor 并运行一个或多个示例查询。

运行方式（任选其一，都在 langgraph_v1/ 根目录下执行）：

    # 方式 1：作为模块运行（推荐）
    python -m try.supervisor_app.main "你的问题"

    # 方式 2：直接当脚本运行
    python try/supervisor_app/main.py "你的问题"

不带参数则跑默认的 demo 问题。
"""

from __future__ import annotations

import sys
from pathlib import Path

# 让 `python try/supervisor_app/main.py` 也能找到 supervisor_app 包：
# 把 try/ 加到 sys.path，然后用绝对导入。
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from supervisor_app.registry import discover_agents  # noqa: E402
from supervisor_app.supervisor import build_supervisor  # noqa: E402


DEFAULT_QUERY = (
    "先算 (3+4)*5 等于多少，然后用一句话向产品经理解释这个结果，"
    "并把这句话保存成标题为 'demo' 的笔记。"
)


def main(argv: list[str]) -> None:
    query = " ".join(argv).strip() or DEFAULT_QUERY

    specs = discover_agents()
    print(f"[registry] 已发现 agent: {list(specs.keys())}")

    app = build_supervisor(specs)
    print(f"[supervisor] 已构建（含 {len(specs)} 个 agent）\n")
    print(f"[user] {query}\n")

    result = app.invoke(query)

    print("=== 完整对话过程 ===")
    for m in result["messages"]:
        m.pretty_print()


if __name__ == "__main__":
    main(sys.argv[1:])

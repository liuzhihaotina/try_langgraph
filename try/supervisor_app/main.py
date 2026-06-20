"""项目入口：构建 supervisor 并运行查询，或 --direct 跳过 supervisor 直接调子 agent。

运行方式（任选其一，都在 langgraph_v1/ 根目录下执行）：

    # 方式 1：作为模块运行（推荐）
    python -m try.supervisor_app.main "你的问题"

    # 方式 2：直接当脚本运行
    python try/supervisor_app/main.py "你的问题"

    # 方式 3：跳过 supervisor，直接把整段 query 喂给某一个子 agent
    # （省一半 LLM 调用，避开速率限制；常用于调试某个 agent）
    python try/supervisor_app/main.py --direct=pipeline "执行固定流水线，要求在 .../demo.txt"
    python try/supervisor_app/main.py --direct=shell    "看一下当前项目根目录有哪些文件"

不带参数则跑默认 demo。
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


def _parse_argv(argv: list[str]) -> tuple[str | None, str]:
    """支持 --direct=<agent_name> 作为第一个参数。"""
    direct: str | None = None
    rest = list(argv)
    if rest and rest[0].startswith("--direct="):
        direct = rest.pop(0).split("=", 1)[1].strip() or None
    query = " ".join(rest).strip() or DEFAULT_QUERY
    return direct, query


def main(argv: list[str]) -> None:
    direct, query = _parse_argv(argv)

    specs = discover_agents()
    print(f"[registry] 已发现 agent: {list(specs.keys())}")

    if direct:
        # 跳过 supervisor，直接调子 agent 的 run(query)
        if direct not in specs:
            print(f"[error] 未知 agent: {direct!r}，可选: {list(specs.keys())}")
            sys.exit(2)
        print(f"[direct] 直接调用 agent: {direct}\n")
        print(f"[user] {query}\n")
        answer = specs[direct].run(query)
        print("=== 子 agent 返回 ===")
        print(answer)
        return

    app = build_supervisor(specs)
    print(f"[supervisor] 已构建（含 {len(specs)} 个 agent）\n")
    print(f"[user] {query}\n")

    result = app.invoke(query)

    print("=== 完整对话过程 ===")
    for m in result["messages"]:
        m.pretty_print()


if __name__ == "__main__":
    main(sys.argv[1:])

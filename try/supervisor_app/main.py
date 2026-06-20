"""项目入口：构建 supervisor 并运行一个或多个示例查询。

运行方式（任选其一，都在 langgraph_v1/ 根目录下执行）：

    # 方式 1：作为模块运行（推荐）
    python -m try.supervisor_app.main "你的问题"

    # 方式 2：直接当脚本运行
    python try/supervisor_app/main.py "你的问题"

不带参数则跑默认的 demo 问题。

历史记录：
- 每次运行会把对话追加到 try/history/supervisor_app/<日期>.jsonl
- 下次启动会自动把最近 N 轮历史作为上下文喂回（默认 10 轮，
  可用环境变量 HISTORY_MAX_TURNS 控制）
- 清理：python try/history_store.py clear supervisor_app
"""

from __future__ import annotations

import sys
from pathlib import Path

# 让 `python try/supervisor_app/main.py` 也能找到 supervisor_app 包：
# 把 try/ 加到 sys.path，然后用绝对导入。
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from history_store import append_session, load_history_messages  # noqa: E402
from supervisor_app.registry import discover_agents  # noqa: E402
from supervisor_app.supervisor import build_supervisor  # noqa: E402


DEFAULT_QUERY = (
    "先算 (3+4)*5 等于多少，然后用一句话向产品经理解释这个结果，"
    "并把这句话保存成标题为 'demo' 的笔记。"
)

HISTORY_SOURCE = "supervisor_app"


def main(argv: list[str]) -> None:
    query = " ".join(argv).strip() or DEFAULT_QUERY

    specs = discover_agents()
    print(f"[registry] 已发现 agent: {list(specs.keys())}")

    app = build_supervisor(specs)
    print(f"[supervisor] 已构建（含 {len(specs)} 个 agent）\n")

    # 载入跨次执行的历史，拼到本次 messages 之前
    prior = load_history_messages(HISTORY_SOURCE)
    if prior:
        print(f"[history] 载入 {len(prior)} 条历史消息作为上下文")

    print(f"[user] {query}\n")

    result = app.invoke(query, prior_messages=prior)

    print("=== 完整对话过程 ===")
    for m in result["messages"]:
        m.pretty_print()

    # 落盘本次会话，供下次启动复用
    path = append_session(
        HISTORY_SOURCE,
        user_input=query,
        messages=result["messages"],
    )
    print(f"\n[history] 本次会话已追加到 {path}")


if __name__ == "__main__":
    main(sys.argv[1:])

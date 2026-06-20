"""跨脚本共用的对话历史存储模块。

无论执行的是 `try/test.py`、`try/test2.py` 还是
`try/supervisor_app/main.py`，都通过这里的 API 把本次 user_input + 完整
messages 落盘，并在下次启动时把最近若干轮历史作为上下文喂回 LLM，从而
形成"跨次执行可记忆"的对话体验。

目录结构（人类可读、可手动清理）::

    try/history/
        test/
            2026-06-20.jsonl
            2026-06-19.jsonl
        test2/
            2026-06-20.jsonl
        supervisor_app/
            2026-06-20.jsonl

每一行 JSON 代表"一次脚本执行"，结构如下::

    {
        "ts": "2026-06-20T15:30:00+08:00",
        "user_input": "...",          # 本次用户输入（可选，方便人类阅读）
        "messages": [                 # 这次执行结束时的完整 messages
            {"role": "user", "content": "..."},
            {"role": "assistant", "content": "..."},
            {"role": "tool",  "content": "...", "name": "...",
             "tool_call_id": "..."},
            {"role": "assistant", "content": "", "tool_calls": [...]}
        ]
    }

使用方式（脚本侧）::

    from history_store import load_history_messages, append_session

    prior = load_history_messages("test")          # list[BaseMessage]
    result = app.invoke({"messages": prior + [HumanMessage(content=q)]})
    append_session("test", user_input=q, messages=result["messages"])

清理历史（命令行）::

    python try/history_store.py list
    python try/history_store.py clear test
    python try/history_store.py clear test --date 2026-06-19
    python try/history_store.py clear all
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, List, Optional

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)

# ---------------------------------------------------------------------------
# 基础路径 / 配置
# ---------------------------------------------------------------------------

# 本文件位于 try/history_store.py，所以 try/ 就是 parent
TRY_DIR: Path = Path(__file__).resolve().parent
HISTORY_ROOT: Path = TRY_DIR / "history"

# 默认载入多少"轮" —— 一轮 ≈ 一次 user + 之后所有 assistant/tool 消息。
# 也允许通过环境变量覆盖：HISTORY_MAX_TURNS=5
DEFAULT_MAX_TURNS: int = int(os.getenv("HISTORY_MAX_TURNS", "10"))


# ---------------------------------------------------------------------------
# 内部工具：消息 <-> dict 互转
# ---------------------------------------------------------------------------
def _msg_to_dict(m: Any) -> dict:
    """把 LangChain BaseMessage 或 dict 序列化成可 JSON 化的 dict。"""
    if isinstance(m, dict):
        # 已经是 dict 直接返回（test.py 里有时直接传 {"role":..,"content":..}）
        return m

    role = getattr(m, "type", None)  # "human" / "ai" / "tool" / "system"
    role_map = {"human": "user", "ai": "assistant"}
    out: dict = {
        "role": role_map.get(role, role),
        "content": m.content if isinstance(m.content, str) else str(m.content),
    }
    # AIMessage 可能带 tool_calls
    tool_calls = getattr(m, "tool_calls", None)
    if tool_calls:
        out["tool_calls"] = [
            {
                "id": tc.get("id"),
                "name": tc.get("name"),
                "args": tc.get("args"),
            }
            for tc in tool_calls
        ]
    # ToolMessage 带 name / tool_call_id
    if isinstance(m, ToolMessage):
        out["name"] = m.name
        out["tool_call_id"] = m.tool_call_id
    return out


def _dict_to_msg(d: dict) -> Optional[BaseMessage]:
    """把存盘的 dict 反序列化成 BaseMessage；不识别的返回 None。"""
    role = d.get("role")
    content = d.get("content", "") or ""
    if role == "user":
        return HumanMessage(content=content)
    if role == "assistant":
        # 历史里曾调用过工具的 AIMessage：tool_calls 不回放，避免再次触发执行。
        # 我们把它转成纯文本说明，给 LLM 一个"我之前调过工具"的提示。
        tool_calls = d.get("tool_calls") or []
        if tool_calls and not content:
            calls_desc = "; ".join(
                f"{tc.get('name')}({json.dumps(tc.get('args'), ensure_ascii=False)})"
                for tc in tool_calls
            )
            content = f"[历史中曾调用工具: {calls_desc}]"
        return AIMessage(content=content)
    if role == "tool":
        # ToolMessage 必须有 tool_call_id，否则会和上下文匹配不上；
        # 历史回放时我们把它降级成 AIMessage 形式的总结，避免对齐问题。
        name = d.get("name") or "tool"
        return AIMessage(content=f"[历史工具 {name} 返回: {content}]")
    if role == "system":
        # system 一般每次都会重新拼，不复用历史里的
        return None
    return None


# ---------------------------------------------------------------------------
# 文件路径
# ---------------------------------------------------------------------------
def _source_dir(source: str) -> Path:
    safe = source.replace("/", "_").replace("\\", "_").strip() or "default"
    return HISTORY_ROOT / safe


def _today_file(source: str) -> Path:
    d = _source_dir(source)
    return d / f"{date.today().isoformat()}.jsonl"


def _all_jsonl_files(source: str) -> List[Path]:
    d = _source_dir(source)
    if not d.exists():
        return []
    files = [p for p in d.iterdir() if p.is_file() and p.suffix == ".jsonl"]
    # 按文件名（即日期）倒序：最新优先
    files.sort(key=lambda p: p.name, reverse=True)
    return files


# ---------------------------------------------------------------------------
# 公共 API
# ---------------------------------------------------------------------------
def append_session(
    source: str,
    *,
    user_input: str,
    messages: Iterable[Any],
) -> Path:
    """把本次会话追加到今天的 jsonl 文件，返回写入的文件路径。

    Args:
        source: 脚本来源标识，例如 "test" / "test2" / "supervisor_app"。
        user_input: 本次用户输入（仅用于人类查看）。
        messages: 本次执行结束时的完整消息列表（LangChain 消息或 dict）。
    """
    msg_dicts = [_msg_to_dict(m) for m in messages]
    record = {
        "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
        "user_input": user_input,
        "messages": msg_dicts,
    }
    path = _today_file(source)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False))
        f.write("\n")
    return path


def _iter_sessions_newest_first(source: str):
    """按"今天 → 昨天 → ..."顺序逐 session 产出（每个 session 内仍按写入顺序）。

    最终把它们反转回时间正序后再交给上层，避免上下文颠倒。
    """
    sessions: List[dict] = []
    for f in _all_jsonl_files(source):
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        # 同一天内：旧的在前、新的在后，保持原顺序即可
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                sessions.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        # 注意：上面我们是按文件倒序（新文件先打开），但我们想要的最终顺序是
        # "时间从旧到新"，所以这里先收集，最后统一交给调用方处理。
    return sessions


def load_history_messages(
    source: str,
    *,
    max_turns: int = DEFAULT_MAX_TURNS,
) -> List[BaseMessage]:
    """读取历史，返回可直接拼到本次 messages 前面的 BaseMessage 列表。

    Args:
        source: 与 append_session 对应的来源标识。
        max_turns: 最多保留多少"轮"——一轮指一次 HumanMessage 及其之后到
            下一条 HumanMessage 之前的所有消息。0 表示禁用历史。
    """
    if max_turns <= 0:
        return []

    # 收集所有 session（注意 _iter_sessions_newest_first 当前是"新文件先"，
    # 但 sessions 内顺序按写入；为了简单+正确，这里直接重新走一遍按"时间正序"）
    files = sorted(_all_jsonl_files(source))  # 文件名升序 = 时间正序
    all_msgs_dicts: List[dict] = []
    for f in files:
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            all_msgs_dicts.extend(rec.get("messages") or [])

    if not all_msgs_dicts:
        return []

    # 反向扫描：以 user 消息为"轮"分隔，取最近 max_turns 轮
    turns_start_idx: List[int] = [
        i for i, d in enumerate(all_msgs_dicts) if d.get("role") == "user"
    ]
    if not turns_start_idx:
        return []
    keep_from = turns_start_idx[-max_turns] if len(
        turns_start_idx
    ) > max_turns else turns_start_idx[0]

    selected = all_msgs_dicts[keep_from:]
    out: List[BaseMessage] = []
    for d in selected:
        m = _dict_to_msg(d)
        if m is not None:
            out.append(m)
    return out


# ---------------------------------------------------------------------------
# 清理 / 列表 API（也供命令行调用）
# ---------------------------------------------------------------------------
def list_history() -> List[Path]:
    """返回所有历史文件路径（按 source -> 日期排序）。"""
    if not HISTORY_ROOT.exists():
        return []
    files: List[Path] = []
    for sub in sorted(HISTORY_ROOT.iterdir()):
        if not sub.is_dir():
            continue
        for f in sorted(sub.iterdir()):
            if f.is_file() and f.suffix == ".jsonl":
                files.append(f)
    return files


def clear_history(
    source: Optional[str] = None,
    *,
    day: Optional[str] = None,
) -> List[Path]:
    """清理历史。

    - clear_history()              -> 删除整个 HISTORY_ROOT
    - clear_history("test")        -> 删除 try/history/test/ 整个目录
    - clear_history("test", day="2026-06-19") -> 只删那天的 jsonl

    返回被删除的路径列表。
    """
    removed: List[Path] = []
    if source is None:
        if HISTORY_ROOT.exists():
            shutil.rmtree(HISTORY_ROOT)
            removed.append(HISTORY_ROOT)
        return removed

    d = _source_dir(source)
    if not d.exists():
        return removed

    if day is None:
        shutil.rmtree(d)
        removed.append(d)
        return removed

    target = d / f"{day}.jsonl"
    if target.exists():
        target.unlink()
        removed.append(target)
    return removed


# ---------------------------------------------------------------------------
# CLI 入口
# ---------------------------------------------------------------------------
def _cli(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="history_store",
        description="管理 try/ 下各脚本的对话历史记录。",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="列出所有历史文件")

    p_clear = sub.add_parser("clear", help="清理历史（all 表示全清）")
    p_clear.add_argument(
        "target", help="来源名（如 test / test2 / supervisor_app），或 all"
    )
    p_clear.add_argument(
        "--date",
        dest="day",
        default=None,
        help="只清理指定日期文件（格式 YYYY-MM-DD）",
    )

    args = parser.parse_args(argv)

    if args.cmd == "list":
        files = list_history()
        if not files:
            print(f"(空) 历史目录: {HISTORY_ROOT}")
            return 0
        print(f"历史根目录: {HISTORY_ROOT}")
        for f in files:
            size = f.stat().st_size
            print(f"  {f.relative_to(HISTORY_ROOT)}  ({size} bytes)")
        return 0

    if args.cmd == "clear":
        if args.target.lower() == "all":
            removed = clear_history()
        else:
            removed = clear_history(args.target, day=args.day)
        if not removed:
            print("没有匹配的历史可删除。")
        else:
            for p in removed:
                print(f"已删除: {p}")
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))

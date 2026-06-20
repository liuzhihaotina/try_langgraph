"""human_input_agent 私有工具：读取任意 .txt 文件的全部文本内容。"""

from __future__ import annotations

import json
from pathlib import Path

from langchain_core.tools import tool

# 项目根：langgraph_v1/
PROJECT_ROOT = Path(__file__).resolve().parents[3]

MAX_FILE_BYTES = 1 * 1024 * 1024  # 单文件最多 1MB，避免误读巨大文件撑爆上下文


def _resolve(path: str) -> Path:
    """支持绝对路径或相对项目根的路径。"""
    p = Path(path).expanduser()
    if not p.is_absolute():
        p = (PROJECT_ROOT / p).resolve()
    else:
        p = p.resolve()
    return p


@tool
def read_text_file(path: str, encoding: str = "utf-8") -> str:
    """Read the full text of a .txt (or any text) file and return JSON.

    Args:
        path: Absolute path, or path relative to project root (langgraph_v1/).
        encoding: Text encoding. Defaults to utf-8.

    Returns:
        JSON string with keys: path, exists, size, encoding, content, error.
    """
    target = _resolve(path)
    if not target.exists():
        return json.dumps(
            {
                "path": str(target),
                "exists": False,
                "size": 0,
                "encoding": encoding,
                "content": "",
                "error": "文件不存在",
            },
            ensure_ascii=False,
        )
    if not target.is_file():
        return json.dumps(
            {
                "path": str(target),
                "exists": True,
                "size": 0,
                "encoding": encoding,
                "content": "",
                "error": "目标路径不是文件",
            },
            ensure_ascii=False,
        )
    size = target.stat().st_size
    if size > MAX_FILE_BYTES:
        return json.dumps(
            {
                "path": str(target),
                "exists": True,
                "size": size,
                "encoding": encoding,
                "content": "",
                "error": f"文件超过 {MAX_FILE_BYTES} 字节，已拒绝读取",
            },
            ensure_ascii=False,
        )
    try:
        content = target.read_text(encoding=encoding)
    except Exception as e:
        return json.dumps(
            {
                "path": str(target),
                "exists": True,
                "size": size,
                "encoding": encoding,
                "content": "",
                "error": f"读取失败: {e!r}",
            },
            ensure_ascii=False,
        )
    return json.dumps(
        {
            "path": str(target),
            "exists": True,
            "size": size,
            "encoding": encoding,
            "content": content,
            "error": "",
        },
        ensure_ascii=False,
    )


TOOLS = [read_text_file]

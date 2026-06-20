"""writer_agent 私有工具：把文本落盘到 try/supervisor_app/notes/ 下。"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from langchain_core.tools import tool

NOTES_DIR = Path(__file__).resolve().parents[2] / "notes"


def _safe_filename(name: str) -> str:
    name = re.sub(r"[^\w\-]+", "_", name.strip())
    return name[:64] or "note"


@tool
def save_note(title: str, content: str) -> str:
    """Save a piece of text to disk.

    Args:
        title: short note title; will be normalized to a safe filename.
        content: the full text to save.

    Returns:
        Absolute path of the saved file.
    """
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = NOTES_DIR / f"{ts}_{_safe_filename(title)}.txt"
    path.write_text(content, encoding="utf-8")
    return str(path)


TOOLS = [save_note]

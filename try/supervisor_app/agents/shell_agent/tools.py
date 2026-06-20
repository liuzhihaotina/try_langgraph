"""shell_agent 私有工具：执行终端命令（带安全护栏 + 超时 + 输出截断）。"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from langchain_core.tools import tool

# 默认工作目录：项目根 langgraph_v1/
DEFAULT_CWD = Path(__file__).resolve().parents[3]

# 输出最大字符数，避免把超大日志全部塞回 LLM
MAX_OUTPUT_CHARS = 4000

# 默认超时（秒）
DEFAULT_TIMEOUT = 30

# 命令黑名单（粗粒度正则，匹配命令子串即拒绝）。这是兜底，不能替代真正的沙箱。
_DANGEROUS_PATTERNS = [
    r"\brm\s+-rf\s+/",
    r"\brm\s+-rf\s+~",
    r":\(\)\s*\{\s*:\|:&\s*\};:",        # fork bomb
    r"\bmkfs\b",
    r"\bdd\s+if=.*of=/dev/",
    r"\bshutdown\b",
    r"\breboot\b",
    r"\bhalt\b",
    r"\bpoweroff\b",
    r"\bformat\s+[a-zA-Z]:",             # Windows format C:
    r"\bdel\s+/[sqf]\s+.*\\\*",          # del /s C:\*
    r"\brmdir\s+/s\s+/q\s+[a-zA-Z]:\\",  # rmdir /s /q C:\
    r"\bdiskpart\b",
    r"\bnetsh\b\s+firewall",
    r"\b>\s*/dev/sd[a-z]",
]

_DANGEROUS_RE = re.compile("|".join(_DANGEROUS_PATTERNS), re.IGNORECASE)


def _is_dangerous(command: str) -> bool:
    return bool(_DANGEROUS_RE.search(command))


def _truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    half = limit // 2
    return text[:half] + "\n...[truncated]...\n" + text[-half:], True


@tool
def run_command(
    command: str,
    cwd: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> str:
    """Execute a shell command and return a JSON string with its result.

    Args:
        command: The full command line to execute, passed to the system shell.
        cwd: Optional working directory. Defaults to the project root.
        timeout: Hard timeout in seconds (default 30).

    Returns:
        JSON string with keys: command, returncode, stdout, stderr, truncated.
        On obvious dangerous commands, returncode is -1 and stderr explains why.
    """
    command = (command or "").strip()
    if not command:
        return json.dumps(
            {
                "command": command,
                "returncode": -1,
                "stdout": "",
                "stderr": "空命令，已拒绝执行。",
                "truncated": False,
            },
            ensure_ascii=False,
        )

    if _is_dangerous(command):
        return json.dumps(
            {
                "command": command,
                "returncode": -1,
                "stdout": "",
                "stderr": (
                    "命令被安全策略拒绝（疑似破坏性操作）。"
                    "如果确实需要，请人工直接在终端执行。"
                ),
                "truncated": False,
            },
            ensure_ascii=False,
        )

    work_dir = Path(cwd).expanduser() if cwd else DEFAULT_CWD
    try:
        proc = subprocess.run(
            command,
            cwd=str(work_dir),
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=os.environ.copy(),
        )
        stdout, stdout_trunc = _truncate(proc.stdout or "")
        stderr, stderr_trunc = _truncate(proc.stderr or "")
        return json.dumps(
            {
                "command": command,
                "cwd": str(work_dir),
                "returncode": proc.returncode,
                "stdout": stdout,
                "stderr": stderr,
                "truncated": stdout_trunc or stderr_trunc,
            },
            ensure_ascii=False,
        )
    except subprocess.TimeoutExpired:
        return json.dumps(
            {
                "command": command,
                "cwd": str(work_dir),
                "returncode": -1,
                "stdout": "",
                "stderr": f"命令超过 {timeout} 秒未结束，已被终止。",
                "truncated": False,
            },
            ensure_ascii=False,
        )
    except Exception as e:
        return json.dumps(
            {
                "command": command,
                "cwd": str(work_dir),
                "returncode": -1,
                "stdout": "",
                "stderr": f"执行异常: {e!r}",
                "truncated": False,
            },
            ensure_ascii=False,
        )


TOOLS = [run_command]

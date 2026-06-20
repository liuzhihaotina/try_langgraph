"""pipeline_agent 私有工具：列出可用流水线 + 按计划顺序执行。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from .pipelines import PIPELINES

# 项目根：langgraph_v1/
PROJECT_ROOT = Path(__file__).resolve().parents[3]
AGENT_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = AGENT_DIR / "scripts"
LOGS_DIR = AGENT_DIR / "logs"
COMMANDS_DIR = AGENT_DIR / "commands"

DEFAULT_TIMEOUT = 60
MAX_OUTPUT_CHARS = 4000

# 候选 bash 路径（按优先级）。第一个匹配存在的即采用。
# 显式排除 C:\Windows\System32\bash.exe（WSL launcher，处理 Windows 路径有坑）。
_BASH_CANDIDATES = [
    r"D:\Soft\gitbash\Git\bin\bash.exe",
    r"C:\Program Files\Git\bin\bash.exe",
    r"C:\Program Files (x86)\Git\bin\bash.exe",
    "/usr/bin/bash",
    "/bin/bash",
]


def _find_bash() -> str | None:
    for p in _BASH_CANDIDATES:
        if Path(p).exists():
            return p
    # 兜底：PATH 里找 bash，但跳过 system32 那个 WSL launcher
    found = shutil.which("bash")
    if found and "system32" not in found.lower():
        return found
    return None


def _resolve_path(path: str) -> Path:
    """支持绝对路径或相对项目根的路径。"""
    p = Path(path).expanduser()
    if not p.is_absolute():
        p = (PROJECT_ROOT / p).resolve()
    else:
        p = p.resolve()
    return p


# ---------------------------------------------------------------------------
# 给 LLM 看的：列出所有可用流水线
# ---------------------------------------------------------------------------
@tool
def read_command_file(path: str, encoding: str = "utf-8") -> str:
    """Read a .txt command file and return its raw content as JSON.

    Args:
        path: Absolute path, or path relative to project root (langgraph_v1/).
        encoding: text encoding, defaults to utf-8.
    Returns:
        JSON string with keys: path, exists, size, content, error.
    """
    target = _resolve_path(path)
    if not target.exists() or not target.is_file():
        return json.dumps(
            {
                "path": str(target),
                "exists": target.exists(),
                "size": 0,
                "content": "",
                "error": "文件不存在或不是文件",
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
                "size": target.stat().st_size,
                "content": "",
                "error": f"读取失败: {e!r}",
            },
            ensure_ascii=False,
        )
    return json.dumps(
        {
            "path": str(target),
            "exists": True,
            "size": target.stat().st_size,
            "content": content,
            "error": "",
        },
        ensure_ascii=False,
    )


@tool
def list_pipelines(dummy: str) -> str:
    """List all available pipelines with metadata as JSON.

    Args:
        dummy: ignored placeholder string (just pass "" or "list").
            Present so the function has at least one **required** arg,
            because some OpenAI-compatible servers (e.g. DeepSeek) reject
            tool schemas whose `required` array is empty/null.
    """
    _ = dummy
    info = {
        name: {
            "script": defn["script"],
            "kind": defn["kind"],
            "takes_arg": defn["takes_arg"],
            "description": defn["description"],
        }
        for name, defn in PIPELINES.items()
    }
    return json.dumps(info, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# Pydantic schema：让 LLM 严格按结构传"执行计划"
# ---------------------------------------------------------------------------
class PipelineStep(BaseModel):
    name: str = Field(
        ...,
        description="流水线名（必须存在于 list_pipelines 返回的 key 中）。",
    )
    arg: Optional[str] = Field(
        default=None,
        description=(
            "传给该流水线的单个字符串入参。"
            "如果该流水线 takes_arg=False，必须传 null/None。"
        ),
    )


# ---------------------------------------------------------------------------
# 真正的执行 + 日志落盘
# ---------------------------------------------------------------------------
def _truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    half = limit // 2
    return text[:half] + "\n...[truncated]...\n" + text[-half:]


def _build_cmd(defn, arg: Optional[str]) -> list[str]:
    script_path = (AGENT_DIR / defn["script"]).resolve()
    if defn["kind"] == "py":
        cmd = [sys.executable, str(script_path)]
    elif defn["kind"] == "sh":
        bash = _find_bash()
        if not bash:
            raise RuntimeError(
                "未找到 Git Bash。请安装 Git for Windows，或把 .sh 流水线改写为 .py。"
                f"已尝试的路径：{_BASH_CANDIDATES}"
            )
        cmd = [bash, str(script_path)]
    else:
        raise RuntimeError(f"未知 pipeline kind: {defn['kind']}")
    if defn["takes_arg"]:
        cmd.append("" if arg is None else str(arg))
    return cmd


@tool
def run_pipelines(
    plan: List[PipelineStep],
    command_text: str = "",
) -> str:
    """Execute pipelines in the given order, write a timestamped .log.

    Args:
        plan: Ordered list of {"name": <pipeline-name>, "arg": <str or None>}.
        command_text: The original .txt content from the human. It will be
            written at the top of the log file for traceability.

    Returns:
        JSON summary string with per-step results and the log path.
    """
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = LOGS_DIR / f"{ts}.log"

    header_lines = [
        "=" * 70,
        f"[meta] timestamp     : {datetime.now().isoformat(timespec='seconds')}",
        f"[meta] log_file      : {log_path}",
        "[meta] command_text  : (原始 .txt 内容)",
        "----- BEGIN command_text -----",
        command_text.rstrip(),
        "----- END   command_text -----",
        "",
        "[plan] 解析后的执行计划：",
    ]
    for i, step in enumerate(plan, 1):
        header_lines.append(
            f"  {i}. {step.name}  arg={step.arg!r}"
        )
    header_lines.append("=" * 70)
    header_lines.append("")

    results: list[dict] = []
    with log_path.open("w", encoding="utf-8") as f:
        f.write("\n".join(header_lines))

        for i, step in enumerate(plan, 1):
            defn = PIPELINES.get(step.name)
            f.write(f"\n----- step {i}: pipeline {step.name!r} -----\n")
            if defn is None:
                msg = f"[error] 未知 pipeline: {step.name!r}"
                f.write(msg + "\n")
                results.append(
                    {
                        "step": i,
                        "name": step.name,
                        "arg": step.arg,
                        "returncode": -1,
                        "error": "unknown pipeline",
                    }
                )
                continue

            if not defn["takes_arg"] and step.arg not in (None, "", "null"):
                # 不允许给"不接受入参"的流水线塞 arg
                f.write(
                    f"[warn] {step.name!r} 不接受入参，将忽略 arg={step.arg!r}\n"
                )
                step = PipelineStep(name=step.name, arg=None)

            try:
                cmd = _build_cmd(defn, step.arg)
            except Exception as e:
                f.write(f"[error] 构建命令失败: {e!r}\n")
                results.append(
                    {
                        "step": i,
                        "name": step.name,
                        "arg": step.arg,
                        "returncode": -1,
                        "error": repr(e),
                    }
                )
                continue

            f.write(f"[cmd] {cmd}\n")
            # 让 Python 子进程默认用 utf-8 输出，避免在 Windows 上被
            # GBK 二次编码再被我们当 utf-8 解码出来后变乱码。
            child_env = os.environ.copy()
            child_env.setdefault("PYTHONIOENCODING", "utf-8")
            child_env.setdefault("PYTHONUTF8", "1")
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    timeout=DEFAULT_TIMEOUT,
                    cwd=str(AGENT_DIR),
                    env=child_env,
                )

                def _decode(raw: bytes) -> str:
                    # 子进程输出可能不是 utf-8（尤其 Windows），逐个尝试常见编码
                    for enc in ("utf-8", "gbk", "cp936", "latin-1"):
                        try:
                            return raw.decode(enc)
                        except UnicodeDecodeError:
                            continue
                    return raw.decode("utf-8", errors="replace")

                stdout = _decode(proc.stdout or b"")
                stderr = _decode(proc.stderr or b"")
                f.write(f"[returncode] {proc.returncode}\n")
                f.write("[stdout]\n")
                f.write(stdout)
                if not stdout.endswith("\n"):
                    f.write("\n")
                f.write("[stderr]\n")
                f.write(stderr)
                if stderr and not stderr.endswith("\n"):
                    f.write("\n")
                results.append(
                    {
                        "step": i,
                        "name": step.name,
                        "arg": step.arg,
                        "returncode": proc.returncode,
                        "stdout": _truncate(stdout),
                        "stderr": _truncate(stderr),
                    }
                )
            except subprocess.TimeoutExpired:
                f.write(f"[error] timeout > {DEFAULT_TIMEOUT}s\n")
                results.append(
                    {
                        "step": i,
                        "name": step.name,
                        "arg": step.arg,
                        "returncode": -1,
                        "error": "timeout",
                    }
                )
            except Exception as e:
                f.write(f"[error] {e!r}\n")
                results.append(
                    {
                        "step": i,
                        "name": step.name,
                        "arg": step.arg,
                        "returncode": -1,
                        "error": repr(e),
                    }
                )

        f.write("\n" + "=" * 70 + "\n")
        f.write("[done] all steps finished\n")

    summary = {
        "log_path": str(log_path),
        "steps": results,
    }
    return json.dumps(summary, ensure_ascii=False)


TOOLS = [read_command_file, list_pipelines, run_pipelines]

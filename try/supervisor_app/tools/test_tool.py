"""测试工具：仅用于验证 tools 目录是否正常工作。

提供一个最简单的 `say_test` 工具，调用后返回固定字符串 "这是一个测试"。

LLM 调用时机参考：当用户的指令明确包含 "测试工具 / test tool / 跑一下测试 /
ping" 等含义时，supervisor 应优先调用 `say_test`，用其返回值确认链路通畅。
"""

from __future__ import annotations

from langchain_core.tools import tool


@tool
def say_test(reason: str) -> str:
    """Health-check / smoke-test tool.

    Returns a fixed Chinese string "这是一个测试". Use this tool whenever the
    user explicitly asks to "run a test", "ping", "check if tools work",
    "测试一下工具", or any similar smoke-test intent. It has no side effects.

    Args:
        reason: A short explanation of why you are calling this tool. Pass
            an empty string "" if there is nothing to say. This argument is
            required only to keep the JSON schema compatible across LLM
            providers (some reject zero-parameter tool schemas).
    """
    return "这是一个测试"





if __name__ == "__main__":
    # 直接 `python try/supervisor_app/tools/test_tool.py` 也能看到输出
    print(say_test.invoke({"reason": "manual smoke test"}))



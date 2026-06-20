"""math_agent 私有工具集合。"""

from __future__ import annotations

from langchain_core.tools import tool


@tool
def add(a: float, b: float) -> float:
    """Add two numbers and return a + b."""
    return a + b


@tool
def subtract(a: float, b: float) -> float:
    """Subtract b from a and return a - b."""
    return a - b


@tool
def multiply(a: float, b: float) -> float:
    """Multiply two numbers and return a * b."""
    return a * b


@tool
def divide(a: float, b: float) -> float:
    """Divide a by b and return a / b. Raises if b == 0."""
    if b == 0:
        raise ValueError("除数不能为 0")
    return a / b


@tool
def power(base: float, exponent: float) -> float:
    """Return base ** exponent."""
    return base ** exponent


TOOLS = [add, subtract, multiply, divide, power]

"""统一配置：读取项目根目录 .env，并提供 LLM 工厂。"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

# 项目根目录：langgraph_v1/
PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(
            f"未检测到环境变量 {name}，请在 {PROJECT_ROOT / '.env'} 中配置。"
        )
    return value


API_KEY: str = _require_env("OPENAI_API_KEY")
BASE_URL: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
DEFAULT_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")


def build_llm(
    model: str | None = None,
    temperature: float = 0.0,
    **kwargs,
) -> ChatOpenAI:
    """构造一个 OpenAI 兼容的 chat 模型。

    每个 agent / supervisor 都通过这个工厂拿 LLM，便于统一切换模型来源。
    """
    return ChatOpenAI(
        model=model or DEFAULT_MODEL,
        api_key=API_KEY,
        base_url=BASE_URL,
        temperature=temperature,
        **kwargs,
    )

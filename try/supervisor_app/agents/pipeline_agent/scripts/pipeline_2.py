"""示例流水线 2：打印 Python 版本与当前工作目录，不接受入参。"""

from __future__ import annotations

import os
import sys


def main() -> int:
    print(f"[pipeline_2] python = {sys.version.split()[0]}")
    print(f"[pipeline_2] cwd    = {os.getcwd()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

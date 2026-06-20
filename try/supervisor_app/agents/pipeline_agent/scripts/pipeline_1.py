"""示例流水线 1：把第一个命令行参数回显并打印长度。"""

from __future__ import annotations

import sys


def main() -> int:
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    print(f"[pipeline_1] received arg = {arg!r}")
    print(f"[pipeline_1] length = {len(arg)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

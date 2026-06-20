#!/usr/bin/env bash
# 示例流水线 3：打印一条带时间戳的问候（接受 1 个入参作为消息内容）。
set -e
MSG="${1:-hello}"
NOW="$(date '+%Y-%m-%d %H:%M:%S')"
echo "[pipeline_3] now = $NOW"
echo "[pipeline_3] msg = $MSG"

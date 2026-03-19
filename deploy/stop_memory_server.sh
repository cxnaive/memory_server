#!/bin/bash
# Memory Server 停止脚本

WORKSPACE="/home/bot/.openclaw/workspace-arona"
PID_FILE="$WORKSPACE/.memory_server.pid"

if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if ps -p $PID > /dev/null 2>&1; then
        echo "停止 Memory Server (PID: $PID)..."
        kill $PID
        rm -f "$PID_FILE"
        echo "✅ 已停止"
    else
        echo "进程不存在，清理 PID 文件"
        rm -f "$PID_FILE"
    fi
else
    echo "PID 文件不存在"
    # 尝试通过端口查找
    fuser -k 8765/tcp 2>/dev/null && echo "✅ 已通过端口停止服务"
fi

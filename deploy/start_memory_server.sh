#!/bin/bash
# Memory Server 启动脚本

WORKSPACE="/home/bot/.openclaw/workspace-arona"
LOG_DIR="$WORKSPACE/logs"
PID_FILE="$WORKSPACE/.memory_server.pid"

cd "$WORKSPACE"

# 创建日志目录
mkdir -p "$LOG_DIR"

# 检查是否已经在运行
if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if ps -p $PID > /dev/null 2>&1; then
        echo "Memory Server 已在运行 (PID: $PID)"
        echo "访问: http://localhost:8765"
        echo "API 文档: http://localhost:8765/docs"
        exit 0
    fi
fi

echo "启动 Memory Server..."
source arona/bin/activate

# 后台运行
nohup python plugins/memory_manager/run_server.py > "$LOG_DIR/memory_server.log" 2>&1 &
echo $! > "$PID_FILE"

echo "   PID: $(cat $PID_FILE)"
echo "   日志: $LOG_DIR/memory_server.log"
echo ""
echo "⏳ 等待服务器启动（首次启动需要下载 tokenizer，可能需要几分钟）..."
echo "   可以用 'tail -f $LOG_DIR/memory_server.log' 查看进度"
echo ""

# 循环等待启动（最多等待 5 分钟）
MAX_WAIT=300
WAITED=0
while [ $WAITED -lt $MAX_WAIT ]; do
    if curl -s http://localhost:8765/health > /dev/null 2>&1; then
        echo ""
        echo "✅ Memory Server 启动成功! (等待了 ${WAITED}s)"
        echo "   访问: http://localhost:8765"
        echo "   API 文档: http://localhost:8765/docs"
        exit 0
    fi

    # 检查进程是否还在
    if ! ps -p $(cat $PID_FILE) > /dev/null 2>&1; then
        echo ""
        echo "❌ 进程已退出，请检查日志: $LOG_DIR/memory_server.log"
        exit 1
    fi

    sleep 5
    WAITED=$((WAITED + 5))
    echo -n "."
done

echo ""
echo "⚠️  等待超时 (${MAX_WAIT}s)，但进程仍在运行"
echo "   请检查日志: $LOG_DIR/memory_server.log"

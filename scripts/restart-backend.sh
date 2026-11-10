#!/usr/bin/env bash
# 重启 Agent Bricks 后端（FastAPI + uvicorn）
# 用法：./scripts/restart-backend.sh
# 可选参数：--reload  以自动重载模式启动（改代码保存后自动重启，学习开发时推荐）

set -e

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PORT=8000
RELOAD_FLAG=""
[ "$1" = "--reload" ] && RELOAD_FLAG="--reload"

echo "==> 停止旧进程..."
pkill -f "uvicorn app.main:app" 2>/dev/null || true
sleep 1

echo "==> 启动后端 (端口 $PORT${RELOAD_FLAG:+，自动重载})..."
cd "$PROJECT_ROOT/backend"
nohup uv run uvicorn app.main:app --port $PORT $RELOAD_FLAG > /tmp/agent-bricks-backend.log 2>&1 &

echo "==> 等待启动..."
for i in $(seq 1 15); do
  if curl -s -o /dev/null --max-time 2 "http://localhost:$PORT/health"; then
    echo "✅ 后端已就绪: http://localhost:$PORT"
    echo "   日志: tail -f /tmp/agent-bricks-backend.log"
    exit 0
  fi
  sleep 1
done

echo "❌ 启动失败，最近日志如下："
tail -20 /tmp/agent-bricks-backend.log
exit 1

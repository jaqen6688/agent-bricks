"""pretty_agui —— 录课/排障用的 AG-UI 事件流可视化小工具。

作用：把 curl 看到的一坨 JSON SSE 流，打印成逐行彩色事件，
现场演示"协议层发生了什么"（录课神器，也适合日常排障）。

用法（在 backend 目录下）：
  uv run python scripts/pretty_agui.py "现在几点？(3+5)*2 等于多少"
  uv run python scripts/pretty_agui.py "你好" --url http://localhost:8000/agui-chat
  uv run python scripts/pretty_agui.py "你好" --thread t-demo --raw   # 原始 JSON（对照用）

颜色约定（终端 256 色）：
  青色 = RUN 生命周期   绿色 = 消息内容   黄色 = 工具调用
  紫色 = 状态/快照      灰色 = RAW 调试事件（默认折叠计数）
"""

import argparse
import json
import sys
import time
import urllib.request
from datetime import datetime

# ANSI 颜色（macOS/Linux 终端通用；Windows 建议在 WSL 或新终端里跑）
CYAN, GREEN, YELLOW, MAGENTA, GRAY, RESET, BOLD = (
    "\033[36m", "\033[32m", "\033[33m", "\033[35m", "\033[90m", "\033[0m", "\033[1m",
)


def color_for(event_type: str) -> str:
    """按事件大类选颜色，一眼区分"这是哪一层的事"。"""
    if event_type.startswith("RUN"):
        return CYAN
    if event_type.startswith(("TEXT_MESSAGE", "MESSAGES_SNAPSHOT")):
        return GREEN
    if event_type.startswith("TOOL_CALL"):
        return YELLOW
    if event_type in {"STATE_SNAPSHOT", "STATE_DELTA", "STEP_STARTED", "STEP_FINISHED", "CUSTOM"}:
        return MAGENTA
    return GRAY


def fmt_line(event_type: str, detail: str) -> str:
    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    return f"{GRAY}{ts}{RESET} {color_for(event_type)}{BOLD}{event_type:<24}{RESET} {detail}"


def summarize(event: dict) -> str:
    """把一条 AG-UI 事件压缩成一行人话。"""
    t = event.get("type", "?")
    if t == "TEXT_MESSAGE_CONTENT":
        return repr(event.get("delta", ""))
    if t == "TOOL_CALL_START":
        name = event.get("toolCallName", "?")
        return f"LLM 举手要调工具 → {name}"
    if t == "TOOL_CALL_ARGS":
        return repr(event.get("delta", ""))
    if t == "TOOL_CALL_END":
        return "参数收齐"
    if t == "TOOL_CALL_RESULT":
        content = str(event.get("content", ""))[:80]
        return f"工具返回 → {content}"
    if t in {"RUN_STARTED", "RUN_FINISHED", "RUN_ERROR"}:
        extra = {k: v for k, v in event.items() if k not in {"type", "threadId", "runId"}}
        return str(extra) if extra else ""
    if t in {"STEP_STARTED", "STEP_FINISHED"}:
        return str(event.get("stepName", ""))
    if t == "MESSAGES_SNAPSHOT":
        return f"共 {len(event.get('messages', []))} 条消息"
    return ""


def main() -> None:
    parser = argparse.ArgumentParser(description="AG-UI 事件流可视化（录课/排障）")
    parser.add_argument("message", help="发给 agent 的消息")
    parser.add_argument("--url", default="http://localhost:8000/agui", help="AG-UI 端点")
    parser.add_argument("--thread", default=f"t-{int(time.time())}", help="thread_id")
    parser.add_argument("--raw", action="store_true", help="打印原始 JSON 而不是摘要")
    args = parser.parse_args()

    body = json.dumps(
        {
            "thread_id": args.thread,
            "run_id": f"r-{int(time.time())}",
            "messages": [{"id": "m1", "role": "user", "content": args.message}],
            "state": {},
            "tools": [],
            "context": [],
        }
    ).encode()

    req = urllib.request.Request(
        args.url, data=body, headers={"Content-Type": "application/json"}
    )

    print(f"{BOLD}▶ POST {args.url}  thread={args.thread}{RESET}")
    print(f"{BOLD}▶ 消息：{args.message}{RESET}\n")

    raw_count = 0
    with urllib.request.urlopen(req, timeout=120) as resp:
        for line in resp:
            line = line.decode().strip()
            if not line.startswith("data:"):
                continue
            try:
                event = json.loads(line[5:])
            except json.JSONDecodeError:
                continue
            t = event.get("type", "?")
            if t == "RAW":
                raw_count += 1
                if args.raw:
                    inner = event.get("rawEvent", {}).get("event", "?")
                    print(f"  {GRAY}RAW ({inner}){RESET}")
                continue
            if args.raw:
                print(json.dumps(event, ensure_ascii=False))
            else:
                print(fmt_line(t, summarize(event)))

    if raw_count and not args.raw:
        print(f"\n{GRAY}（另有 {raw_count} 条 RAW 调试事件已折叠，加 --raw 查看）{RESET}")
    sys.exit(0)


if __name__ == "__main__":
    main()

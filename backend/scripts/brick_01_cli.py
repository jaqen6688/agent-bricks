"""砖 1 终端 CLI：脱离前端，直接在终端和 brick_01 的 graph 对话。

用途：
  1. 验证 graph 本身能跑（排除前端/协议问题）
  2. 观察 LangGraph 的流式输出：stream_mode="messages" 逐 token 吐出

用法（在 backend 目录下）：
  uv run python scripts/brick_01_cli.py
  输入消息对话，输入 q 退出。
"""

import sys
from pathlib import Path

# 保证能 import 到 app 包（脚本在 scripts/ 下，需要把 backend 根目录加进路径）
sys.path.insert(0, str(Path(__file__).parent.parent))

from langchain_core.messages import HumanMessage

from app.graphs.brick_01_minimal_agent import graph


def main() -> None:
    print("=== 砖 1：最小 Agent 终端版（输入 q 退出）===")
    # 注意：这个 CLI 没有传 thread_id/checkpointer 配置，每次运行都是全新会话
    while True:
        try:
            user_input = input("\n你: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not user_input or user_input.lower() in {"q", "quit", "exit"}:
            break

        print("AI: ", end="", flush=True)
        # stream_mode="messages"：每产出一个消息片段（token）就吐一次，
        # 这是流式渲染的基础——前端看到的"打字机效果"就来自这种流。
        #
        # config 里的 thread_id：带 checkpointer 的图必须指定会话 ID
        # （存档按会话隔离）。CLI 里固定用一个，退出即作废。
        for chunk, meta in graph.stream(
            {"messages": [HumanMessage(content=user_input)]},
            config={"configurable": {"thread_id": "cli-session"}},
            stream_mode="messages",
        ):
            # meta 里带"这个片段来自哪个节点"，只打印模型节点的输出
            if chunk.content and meta.get("langgraph_node") == "call_model":
                print(chunk.content, end="", flush=True)
        print()


if __name__ == "__main__":
    main()

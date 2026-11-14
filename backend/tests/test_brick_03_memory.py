"""砖 3 测试：记忆（checkpointer 持久化）。

设计要点（延续砖 2）：不依赖网络、不花 token、不起数据库——
把 checkpointer 换成 InMemorySaver 来测"记忆机制"本身。

为什么不起 Postgres 也能测记忆？记忆的"机制"（同一个 thread_id 历史累积、
不同 thread_id 相互隔离）和记忆的"存储介质"（内存 or Postgres）是两回事。
机制用 InMemorySaver 测，介质是否可靠由验收时的重启实验保证——
分得清这两层，测试才写得又快又稳。
"""

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.graphs.brick_03_memory import build_graph


class ScriptedChatModel:
    """测试替身：按剧本顺序返回预写好的 AI 消息（与砖 2 相同的手法）。"""

    def __init__(self, responses: list[AIMessage]):
        self.responses = responses
        self.idx = 0

    def bind_tools(self, tools, **kwargs):
        return self  # 假模型不真正绑定工具：tool_calls 直接写在剧本消息里

    def invoke(self, messages, **kwargs):
        msg = self.responses[self.idx % len(self.responses)]  # 取模：剧本可循环使用
        self.idx += 1
        # 必须返回"新 id"的消息副本：add_messages 按 id 去重/更新，
        # 直接复用同一个 AIMessage 对象会让第二次回复"消失"（踩坑记录见讲义）
        fresh = msg.model_copy(deep=True)
        fresh.id = None  # 置空 id，让 add_messages 分配新的
        return fresh


# ---- 核心测试：同一个 thread 的历史会累积 ----


def test_same_thread_accumulates_history():
    """两次 invoke 用同一个 thread_id：剧本应被调用两次（图正确续上历史）。"""
    scripted = ScriptedChatModel([AIMessage(content="你好！")])
    graph = build_graph(scripted)  # checkpointer 默认 InMemorySaver
    config = {"configurable": {"thread_id": "t-1"}}

    graph.invoke({"messages": [HumanMessage(content="第一句")]}, config)
    graph.invoke({"messages": [HumanMessage(content="第二句")]}, config)

    assert scripted.idx == 2  # 两次 invoke 各触发一次 LLM


def test_same_thread_state_snapshot_restored():
    """invoke 两次后，从 checkpointer 读快照：消息数 = 用户 2 条 + AI 2 条。"""
    scripted = ScriptedChatModel([AIMessage(content="收到！")])
    graph = build_graph(scripted)
    config = {"configurable": {"thread_id": "t-2"}}

    graph.invoke({"messages": [HumanMessage(content="一")]}, config)
    graph.invoke({"messages": [HumanMessage(content="二")]}, config)

    # 模拟"服务重启后读回"：直接从 checkpointer 拿快照（/threads 端点的做法）
    snapshot = graph.checkpointer.get_tuple(config)
    assert snapshot is not None, "checkpointer 里必须有该 thread 的存档"
    messages = snapshot.checkpoint["channel_values"]["messages"]
    assert len(messages) == 4  # 2 条 Human + 2 条 AI
    assert messages[0].content == "一"
    assert messages[-1].content == "收到！"


def test_different_threads_are_isolated():
    """不同 thread_id 互相看不见：新 thread 的对话里没有旧 thread 的内容。"""
    scripted = ScriptedChatModel([AIMessage(content="好")])
    graph = build_graph(scripted)

    graph.invoke(
        {"messages": [HumanMessage(content="旧会话的秘密暗号是菠萝披萨")]},
        {"configurable": {"thread_id": "t-old"}},
    )
    graph.invoke(
        {"messages": [HumanMessage(content="我是谁？")]},
        {"configurable": {"thread_id": "t-new"}},  # 全新的 thread
    )

    # 新 thread 的存档只有 2 条消息（1 问 1 答），绝不能混入旧会话内容
    snapshot = graph.checkpointer.get_tuple({"configurable": {"thread_id": "t-new"}})
    messages = snapshot.checkpoint["channel_values"]["messages"]
    assert len(messages) == 2
    assert all("菠萝披萨" not in m.content for m in messages)


def test_memory_graph_still_runs_react_loop():
    """换 checkpointer 不破坏砖 2 的 ReAct 循环：调工具→结果喂回→回答。"""
    scripted = ScriptedChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"name": "calculator", "args": {"expression": "1+1"}, "id": "call_1"}],
            ),
            AIMessage(content="1+1 等于 2。"),
        ]
    )
    graph = build_graph(scripted, checkpointer=InMemorySaver())

    state = graph.invoke(
        {"messages": [HumanMessage(content="1+1 等于几？")]},
        config={"configurable": {"thread_id": "t-react"}},
    )

    assert state["messages"][-1].content == "1+1 等于 2。"

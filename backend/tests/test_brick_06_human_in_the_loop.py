"""砖 6 测试：人机协同（HITL）—— interrupt 暂停 + 批准执行 / 拒绝换方案 / 普通工具。

设计要点（延续砖 2~5）：不联网、不花 token、不起数据库——
- agent 的决策用剧本 AIMessage（含 tool_calls）替身扮演
- interrupt 的"人"用 Command(resume=value) 扮演（测试里没有真人）
- 删除副作用用模块级 _deleted_log 记录，断言"批准才真正执行"

interrupt 测试范式（LangGraph 标准写法）：
  第一次 invoke 跑到 interrupt 节点会暂停——同步接口抛 GraphInterrupt，
  我们用 try/except 接住；然后 Command(resume=value) 恢复，图从中断点继续。
"""

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.errors import GraphInterrupt
from langgraph.types import Command

from app.graphs.brick_06_human_in_the_loop import (
    _deleted_log,
    build_graph,
)


class ScriptedChatModel:
    """测试替身：按剧本顺序返回预写好的 AI 消息（砖 2 起的固定手法）。"""

    def __init__(self, responses: list[AIMessage]):
        self.responses = responses
        self.idx = 0

    def bind_tools(self, tools, **kwargs):
        return self

    def invoke(self, messages, **kwargs):
        msg = self.responses[self.idx % len(self.responses)]
        self.idx += 1
        fresh = msg.model_copy(deep=True)
        fresh.id = None  # 置空 id：add_messages 按 id 去重，复用会"消失"
        return fresh


def _clear_log():
    _deleted_log.clear()


def test_normal_tool_runs_without_interrupt():
    """普通工具（calculator）走标准 ToolNode，不经过 interrupt。"""
    _clear_log()
    scripted = ScriptedChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"name": "calculator", "args": {"expression": "12*12"}, "id": "c1"}],
            ),
            AIMessage(content="12 * 12 = 144。"),
        ]
    )
    graph = build_graph(scripted)
    state = graph.invoke(
        {"messages": [HumanMessage(content="12 乘 12 多少？")]},
        config={"configurable": {"thread_id": "t6-normal"}},
    )
    tool_msgs = [m for m in state["messages"] if isinstance(m, ToolMessage)]
    assert any("144" in str(m.content) for m in tool_msgs)
    assert state["messages"][-1].content == "12 * 12 = 144。"


def test_approve_executes_delete():
    """高危操作被批准 → delete_data 真的执行（副作用发生）。"""
    _clear_log()
    scripted = ScriptedChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "delete_data", "args": {"target": "演示数据", "reason": "测试"}, "id": "d1"}
                ],
            ),
            AIMessage(content="已为你删除演示数据。"),
        ]
    )
    graph = build_graph(scripted)
    config = {"configurable": {"thread_id": "t6-approve"}}

    # 第一次 invoke 跑到 human_approval 节点会 interrupt 暂停（抛 GraphInterrupt）
    try:
        graph.invoke({"messages": [HumanMessage(content="删掉演示数据")]}, config)
    except GraphInterrupt:
        pass

    # 人批准 → resume
    state = graph.invoke(Command(resume={"approved": True, "comment": ""}), config)

    # 删除确实执行了（副作用落进日志）
    assert "演示数据" in _deleted_log
    tool_msgs = [m for m in state["messages"] if isinstance(m, ToolMessage)]
    assert any("已删除数据：演示数据" in str(m.content) for m in tool_msgs)
    # agent 拿到工具结果后给出最终回复
    assert state["messages"][-1].content == "已为你删除演示数据。"


def test_reject_switches_to_safe_plan():
    """高危操作被拒绝 → 不执行删除，agent 收到"被拒"并换方案（不卡死）。"""
    _clear_log()
    scripted = ScriptedChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "delete_data", "args": {"target": "演示数据", "reason": "测试"}, "id": "d1"}
                ],
            ),
            AIMessage(content="理解，已取消删除操作，改向你说明：当前共有 1 份演示数据可保留。"),
        ]
    )
    graph = build_graph(scripted)
    config = {"configurable": {"thread_id": "t6-reject"}}

    try:
        graph.invoke({"messages": [HumanMessage(content="删掉演示数据")]}, config)
    except GraphInterrupt:
        pass

    # 人拒绝 → resume
    state = graph.invoke(Command(resume={"approved": False, "comment": "先别删"}), config)

    # 关键：删除没有真正执行（副作用未发生）
    assert "演示数据" not in _deleted_log
    tool_msgs = [m for m in state["messages"] if isinstance(m, ToolMessage)]
    assert any("用户拒绝了 delete_data" in str(m.content) for m in tool_msgs)
    # agent 收到拒绝信号后换了一个安全说法，没有再次尝试删除
    assert "取消删除" in state["messages"][-1].content


def test_memory_survives_interrupt():
    """中断点必须落库（checkpointer）：resume 后对话历史完整、工具结果能回到 agent。"""
    _clear_log()
    scripted = ScriptedChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "delete_data", "args": {"target": "演示数据", "reason": "测试"}, "id": "d1"}
                ],
            ),
            AIMessage(content="已删除并完成。"),
        ]
    )
    from langgraph.checkpoint.memory import InMemorySaver

    graph = build_graph(scripted, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "t6-mem"}}

    try:
        graph.invoke({"messages": [HumanMessage(content="删掉演示数据")]}, config)
    except GraphInterrupt:
        pass
    state = graph.invoke(Command(resume={"approved": True, "comment": ""}), config)

    # 整个过程中用户的提问、agent 的工具调用、工具结果、最终回复都在一条消息流里
    roles = [type(m).__name__ for m in state["messages"]]
    assert "HumanMessage" in roles
    assert "AIMessage" in roles
    assert "ToolMessage" in roles

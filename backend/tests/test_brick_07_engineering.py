"""砖 7 测试：工程化四件套（零 token，用替身模型）。

覆盖：
- 正常 ReAct 循环（工具调用 → 结果回灌 → 终态回复）
- 工具错误隔离：坏工具抛异常不会炸图，被包成 error ToolMessage
- 节点级重试：瞬断重试后成功（RetryPolicy 生效）
- 循环兜底：模型死循环倾向下，MAX_TOOL_ROUNDS 强制收尾不卡死
"""

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool

from app.graphs.brick_07_engineering import MAX_TOOL_ROUNDS, build_graph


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


def test_normal_loop():
    """普通工具循环：计算器算出结果，agent 给出终态回复。"""
    scripted = ScriptedChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"name": "calculator", "args": {"expression": "1+2"}, "id": "c1"}],
            ),
            AIMessage(content="1+2=3"),
        ]
    )
    graph = build_graph(scripted)
    state = graph.invoke({"messages": [HumanMessage(content="1加2")]})
    tool_msgs = [m for m in state["messages"] if isinstance(m, ToolMessage)]
    assert any("3" in str(m.content) for m in tool_msgs)
    assert state["messages"][-1].content == "1+2=3"


def test_tool_error_isolated():
    """工程化点②：单个工具崩了，错误被隔离成 ToolMessage，图继续跑完。"""

    @tool
    def boom(x: str) -> str:
        """一个会崩溃的测试工具（用于验证错误隔离）。"""
        raise RuntimeError("boom!")

    scripted = ScriptedChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"name": "boom", "args": {"x": "a"}, "id": "b1"}],
            ),
            AIMessage(content="工具崩了，我如实告诉你"),
        ]
    )
    # 注入坏工具，验证 ToolNode 的错误处理把异常变成 error ToolMessage
    graph = build_graph(scripted, tools=[boom])
    state = graph.invoke({"messages": [HumanMessage(content="boom")]})
    tool_msgs = [m for m in state["messages"] if isinstance(m, ToolMessage)]
    assert any("工具执行出错" in str(m.content) for m in tool_msgs)
    # 图没有因为异常崩溃，而是走到了 agent 的终态回复
    assert state["messages"][-1].content == "工具崩了，我如实告诉你"


def test_retry_eventually_succeeds():
    """工程化点①：LLM 瞬断两次后重试成功，RetryPolicy 生效。"""

    class FlakyModel:
        def __init__(self):
            self.calls = 0

        def bind_tools(self, tools, **kwargs):
            return self

        def invoke(self, messages, **kwargs):
            self.calls += 1
            if self.calls < 3:
                raise ConnectionError(f"瞬断 #{self.calls}")
            return AIMessage(content="重试后成功")

    model = FlakyModel()
    graph = build_graph(model)
    state = graph.invoke({"messages": [HumanMessage(content="hi")]})
    # 重试发生：前两次失败、第三次成功，共调用 3 次
    assert model.calls == 3
    assert state["messages"][-1].content == "重试后成功"


def test_loop_capped():
    """工程化点④：模型一直想调工具（死循环倾向），MAX_TOOL_ROUNDS 兜底强制收尾。"""
    scripted = ScriptedChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"name": "calculator", "args": {"expression": "1"}, "id": "c1"}],
            ),
        ]
    )
    graph = build_graph(scripted)
    state = graph.invoke({"messages": [HumanMessage(content="loop")]})
    tool_msgs = [m for m in state["messages"] if isinstance(m, ToolMessage)]
    assert len(tool_msgs) <= MAX_TOOL_ROUNDS

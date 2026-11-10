"""砖 2 测试：工具 + ReAct 循环。

设计要点：测试不依赖网络、不花 token——把真实 LLM 换成"剧本替身"
ScriptedChatModel，让它按我们写好的剧本返回 AI 消息。

这能测出什么？
  - LLM 决定调工具时（剧本里写了 tool_calls），图会不会正确路由到 tools 节点
  - 工具真的被执行，结果以 ToolMessage 喂回
  - 第二轮 LLM（剧本第二条消息）生成最终回答，循环正确结束
  - 工具函数本身的正确性
"""

from langchain_core.messages import AIMessage, HumanMessage

from app.graphs.brick_02_tools import build_graph, calculator, get_weather


class ScriptedChatModel:
    """测试替身：按剧本顺序返回预写好的 AI 消息。

    为什么不用真 LLM？测试要快、稳定、免费。graph 只关心"模型返回了什么"，
    根本不知道对面是真模型还是剧本——这就是"依赖替换"思想。
    """

    def __init__(self, responses: list[AIMessage]):
        self.responses = responses
        self.idx = 0

    def bind_tools(self, tools, **kwargs):
        return self  # 假模型不真正绑定工具：tool_calls 直接写在剧本消息里

    def invoke(self, messages, **kwargs):
        msg = self.responses[self.idx]
        self.idx += 1
        return msg


# ---- 工具函数单测 ----


def test_calculator_basic():
    assert calculator.invoke({"expression": "(3+5)*2"}) == "(3+5)*2 = 16"


def test_calculator_rejects_injection():
    # 试图注入代码的表达式必须被拒绝，而不是执行
    result = calculator.invoke({"expression": "__import__('os').system('echo hacked')"})
    assert result.startswith("计算失败")


def test_get_weather_known_and_unknown_city():
    assert "晴" in get_weather.invoke({"city": "北京"})
    assert "暂无" in get_weather.invoke({"city": "火星"})


# ---- ReAct 循环测试（用剧本替身跑完整图）----


def test_react_loop_calls_tool_then_answers():
    # 剧本：第一轮 LLM 要求调时间工具 → 工具执行 → 第二轮 LLM 给最终回答
    scripted = ScriptedChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"name": "get_current_time", "args": {}, "id": "call_1"}],
            ),
            AIMessage(content="根据工具返回，现在是下午三点。"),
        ]
    )
    graph = build_graph(scripted)

    state = graph.invoke(
        {"messages": [HumanMessage(content="现在几点了？")]},
        config={"configurable": {"thread_id": "test"}},
    )

    # 断言 1：消息序列里有工具结果（ToolMessage）
    tool_messages = [m for m in state["messages"] if m.type == "tool"]
    assert len(tool_messages) == 1
    assert "20" in tool_messages[0].content or ":" in tool_messages[0].content  # 时间格式

    # 断言 2：最后一条是剧本第二条消息（说明循环回到了 agent 并正确结束）
    assert state["messages"][-1].content == "根据工具返回，现在是下午三点。"


def test_react_loop_skips_tools_when_no_tool_calls():
    # 剧本：LLM 第一轮就直接回答（不调工具）→ 图应直接 END，不进 tools 节点
    scripted = ScriptedChatModel([AIMessage(content="你好呀！")])
    graph = build_graph(scripted)

    state = graph.invoke(
        {"messages": [HumanMessage(content="打个招呼")]},
        config={"configurable": {"thread_id": "test"}},
    )

    assert state["messages"][-1].content == "你好呀！"
    assert not [m for m in state["messages"] if m.type == "tool"]  # 没有工具被调用

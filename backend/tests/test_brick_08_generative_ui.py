"""砖 8 测试：Generative UI（零 token，用替身模型）。

覆盖砖 8 的两条数据通道：
- 后端 → 前端：get_weather 返回结构化 JSON（前端据此渲染卡片）
- 前端 → 后端：useAgentContext 的 context 被 agent 读取、解析、注入提示词，
  并回写 weather_prefs 供 STATE_SNAPSHOT 同步

测试替身 ScriptedChatModel 按剧本返回预写消息，不消耗任何 token。
"""

import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.graphs.brick_08_generative_ui import (
    _parse_prefs,
    build_graph,
    get_weather,
)


class ScriptedChatModel:
    """替身：按剧本顺序返回预写消息（砖 2 起的固定手法）。"""

    def __init__(self, responses: list[AIMessage]):
        self.responses = responses
        self.idx = 0
        self.seen_systems: list[str] = []

    def bind_tools(self, tools, **kwargs):
        return self

    def invoke(self, messages, **kwargs):
        if messages and hasattr(messages[0], "content"):
            self.seen_systems.append(str(messages[0].content))
        msg = self.responses[self.idx % len(self.responses)]
        self.idx += 1
        fresh = msg.model_copy(deep=True)
        fresh.id = None
        return fresh


def _ctx(city: str, unit: str) -> dict:
    """构造 ag-ui-langgraph 写入 state 的 context 结构（前端 useAgentContext 的产物）。"""
    return {
        "context": [
            {
                "description": "weather_prefs",
                "value": json.dumps({"city": city, "unit": unit}, ensure_ascii=False),
            }
        ]
    }


def test_get_weather_returns_structured_json():
    """后端 → 前端：工具返回可被前端渲染的结构化 JSON（而非纯文字）。"""
    raw = get_weather.invoke({"city": "上海", "unit": "C"})
    data = json.loads(raw)  # 前端 useRenderTool 的 render 就是这么 parse 的
    assert data["city"] == "上海"
    assert data["unit"] == "C"
    assert data["temperature"] == 22
    assert data["condition"] == "晴"
    assert data["icon"]
    assert data["humidity"] and data["wind"] and data["tip"]


def test_parse_prefs_reads_context():
    """前端 → 后端：从 ag-ui context 解析出表单偏好。"""
    assert _parse_prefs({"ag-ui": _ctx("广州", "F")}) == {"city": "广州", "unit": "F"}
    # 无 context / 描述不匹配 / value 非 JSON：都容错返回空，不让图崩
    assert _parse_prefs({}) == {}
    assert _parse_prefs({"ag-ui": {"context": [{"description": "other", "value": "{}"}]}}) == {}
    assert _parse_prefs({"ag-ui": {"context": [{"description": "weather_prefs", "value": "bad"}]}}) == {}

    # 适配层实际传入的是 Pydantic Context 对象（属性访问），不是 dict——必须兼容
    class Ctx:
        description = "weather_prefs"
        value = '{"city": "杭州", "unit": "C"}'

    assert _parse_prefs({"ag-ui": {"context": [Ctx()]}}) == {"city": "杭州", "unit": "C"}


def test_agent_uses_prefs_in_prompt_and_echoes_state():
    """agent 节点读偏好注入提示词，并回写 weather_prefs（供 STATE_SNAPSHOT 回前端）。"""
    model = ScriptedChatModel([AIMessage(content="好的")])
    graph = build_graph(model)
    state = graph.invoke(
        {
            "messages": [HumanMessage(content="天气怎么样")],
            "ag-ui": _ctx("深圳", "F"),
        }
    )
    # 提示词里带上了前端偏好
    assert "深圳" in model.seen_systems[0] and "F" in model.seen_systems[0]
    # 偏好回写进 state，随 STATE_SNAPSHOT 流回前端
    assert state["weather_prefs"] == {"city": "深圳", "unit": "F"}


def test_agent_defaults_without_context():
    """没有前端 context 时容错：用默认值，不崩。"""
    model = ScriptedChatModel([AIMessage(content="你好")])
    graph = build_graph(model)
    state = graph.invoke({"messages": [HumanMessage(content="hi")]})
    assert state["weather_prefs"] == {}
    assert "未指定" in model.seen_systems[0]


def test_react_loop_calls_weather_tool():
    """完整 ReAct：agent 调 get_weather → 结构化结果回灌 → 终态回复。"""
    model = ScriptedChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"name": "get_weather", "args": {"city": "北京", "unit": "C"}, "id": "w1"}],
            ),
            AIMessage(content="北京今天晴，22°C"),
        ]
    )
    graph = build_graph(model)
    state = graph.invoke(
        {
            "messages": [HumanMessage(content="北京天气")],
            "ag-ui": _ctx("北京", "C"),
        }
    )
    tool_msgs = [m for m in state["messages"] if isinstance(m, ToolMessage)]
    assert len(tool_msgs) == 1
    # 工具结果是结构化 JSON（前端据此渲染天气卡片）
    assert json.loads(tool_msgs[0].content)["city"] == "北京"
    assert state["messages"][-1].content == "北京今天晴，22°C"

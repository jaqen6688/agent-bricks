"""砖 8：前端进阶——Generative UI（Agent 不只回文字，还能"生成界面"）。

> 本文件是砖 7（工程化工具循环）的**独立副本改造**：ReAct 骨架照搬，
> 按"老砖只能看、新砖复制再改"约定不 import 砖 7。新增的是"前后端双向数据通道"。

砖 8 要打通两条前面没走过的路（这也是 Generative UI 的本质）：

1. **后端 → 前端：结构化工具结果 → React 组件**
   砖 2/7 的 get_weather 返回一句文字（"北京晴 20°C"），前端只能显示文字。
   本砖让 get_weather 返回一个 **JSON 对象**（温度/天气/湿度/图标…），AG-UI 的
   TOOL_CALL_RESULT 事件把它带到前端，前端 `useRenderTool` 注册的同名渲染器
   （weather-card.tsx）识别工具名，把 JSON 渲染成一张卡片——这就是"生成界面"。

2. **前端 → 后端：页面表单状态 → agent 上下文**
   前端表单（城市/单位）用 `useAgentContext` 传进来，ag-ui-langgraph 适配层把它
   放进 `state["ag-ui"]["context"]`。agent 节点读出来注入系统提示词，让 LLM 用
   用户选的参数调工具。这就是"前端表单作为 agent 的输入源"+"双向同步"。

关键坑（本砖踩过，详见讲义）：
- `ag-ui` 这个键带连字符，Python 类语法的 TypedDict 写不了，必须用 functional
  语法 `TypedDict("GenUiState", {"ag-ui": ...})`；且必须在 state schema 里声明，
  否则 ag-ui-langgraph 会按 input schema 过滤掉它（DEFAULT_SCHEMA_KEYS 只有 tools），
  前端传的 context 就到不了节点。
- context 条目结构是 `{"description": str, "value": str}`（value 始终是字符串，
  前端 useAgentContext 会把对象 JSON.stringify）。

全链路位置：前端 WeatherPrefs 表单 → useAgentContext → AG-UI RunAgentInput.context
→ FastAPI(main.py /agui-genui) → ag-ui-langgraph 写入 state["ag-ui"]["context"]
→ 本图 agent 节点读 context → 调 get_weather（返回 JSON）→ TOOL_CALL_RESULT
→ 前端 useRenderTool("get_weather") → 天气卡片。
"""

import json
from typing import Annotated, Any, NotRequired

from langchain_core.messages import AnyMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from typing_extensions import TypedDict

# 系统提示词：告诉 LLM 前端可能通过 context 指定城市/单位，优先用它们。
AGENT_PROMPT = (
    "你是一个天气助手。规则：\n"
    "1. 用户询问天气时必须调用 get_weather 工具。\n"
    "2. 如果'当前用户偏好'里给了城市或温度单位，且用户本次没有明确说别的，"
    "   就用偏好里的值作为工具参数。\n"
    "3. 工具的返回是结构化数据，你只需用自然语言总结，不要复述原始 JSON。"
)


# 图状态：MessagesState 的消息字段 + 砖 8 新增两个字段。
# 用 functional TypedDict 语法（而非 class）有两个原因：
#   1. `ag-ui` 键带连字符，类语法的标识符写法不合法，只能写在字符串键的字典里；
#   2. `messages` 必须带 add_messages reducer（MessagesState 的核心），
#      这里用 Annotated 手动标注即可保留"追加消息"语义。
#
# 字段说明：
# - messages：对话消息（带 add_messages reducer）
# - ag-ui：ag-ui-langgraph 适配层写入的前端 context 落点。**必须声明**，
#   否则输入过滤会丢掉它（DEFAULT_SCHEMA_KEYS 只有 tools），前端表单值到不了 agent。
# - weather_prefs：agent 从 context 解析出的偏好，回写进 state 后会随
#   STATE_SNAPSHOT 事件流回前端，形成"表单 → agent → 前端展示"的闭环（双向同步）。
GenUiState = TypedDict(
    "GenUiState",
    {
        "messages": Annotated[list[AnyMessage], add_messages],
        "ag-ui": NotRequired[dict[str, Any]],
        "weather_prefs": NotRequired[dict[str, Any]],
    },
)


@tool
def get_weather(city: str, unit: str = "C") -> str:
    """获取指定城市的天气。返回结构化 JSON 字符串（供前端渲染天气卡片）。

    注意返回值是 **JSON 字符串**而不是自然语言：AG-UI 的 TOOL_CALL_RESULT 只承载
    字符串，所以把结构化数据 JSON.stringify 后放进 result，前端 useRenderTool 的
    render 回调拿到 result 再 JSON.parse 还原成对象渲染卡片。
    """
    # 模拟数据：真实项目这里调用天气 API。字段设计成卡片需要的样子。
    data = {
        "city": city,
        "temperature": 22,
        "unit": unit.upper(),
        "condition": "晴",
        "icon": "☀️",
        "humidity": 45,
        "wind": "东南风 2 级",
        "tip": "适合外出，注意防晒",
    }
    return json.dumps(data, ensure_ascii=False)


TOOLS = [get_weather]


def _parse_prefs(state: dict) -> dict:
    """从 state["ag-ui"]["context"] 解析前端表单偏好。

    context 条目在适配层里是 ag_ui 的 Context 对象（Pydantic model，属性访问
    `.description`/`.value`），但直接 invoke 图时可能是 dict。这里两者兼容。
    value 始终是 JSON 字符串（useAgentContext 会把对象 stringify）。

    约定 useAgentContext 传的 description="weather_prefs"，value 是
    {"city": ..., "unit": ...} 的 JSON。解析失败返回空 dict（容错，不让图崩）。
    """
    agui = state.get("ag-ui") or {}
    contexts = agui.get("context") or []
    for item in contexts:
        # 兼容 Pydantic Context 对象（属性）与普通 dict（键）
        desc = getattr(item, "description", None) or (
            item.get("description") if isinstance(item, dict) else None
        )
        value = getattr(item, "value", None) or (
            item.get("value") if isinstance(item, dict) else None
        )
        if desc == "weather_prefs":
            try:
                return json.loads(value or "{}")
            except (ValueError, TypeError):
                return {}
    return {}


def _agent(state: dict, *, model):
    """agent 节点：读前端偏好 → 注入提示词 → 调 LLM → 回写 weather_prefs。"""
    prefs = _parse_prefs(state)
    city = prefs.get("city") or "未指定"
    unit = prefs.get("unit") or "C"
    # 把偏好回写进 state：随 STATE_SNAPSHOT 流回前端（weather-prefs.tsx 订阅展示）
    system = SystemMessage(
        content=f"{AGENT_PROMPT}\n\n当前用户偏好：城市={city}，温度单位={unit}°{unit}"
    )
    reply = model.bind_tools(TOOLS).invoke([system, *state["messages"]])
    return {"messages": [reply], "weather_prefs": prefs}


def _should_continue(state: dict) -> str:
    """标准 ReAct 路由：agent 想调工具就去 tools，否则结束（归一成 END 常量）。"""
    route = tools_condition(state)
    return "tools" if route == "tools" else END


def build_graph(model, checkpointer=None):
    """工厂：注入 LLM 模型（测试时换成替身，零 token）。

    结构复制砖 7 的 agent ↔ tools 循环，State 换成带 ag-ui 通道的 GenUiState。
    """
    def agent(state, config=None):
        return _agent(state, model=model)

    graph_builder = StateGraph(GenUiState)
    graph_builder.add_node("agent", agent)
    graph_builder.add_node("tools", ToolNode(TOOLS))
    graph_builder.add_edge(START, "agent")
    graph_builder.add_conditional_edges(
        "agent", _should_continue, {"tools": "tools", END: END}
    )
    graph_builder.add_edge("tools", "agent")
    return graph_builder.compile(checkpointer=checkpointer)

"""砖 2：工具调用（ReAct 循环）—— Agent 第一次"能动手"。

砖 1 的 agent 只会"说话"（LLM 直接生成答案）。本砖让 LLM 可以决定
"先调用某个工具拿到事实，再基于工具结果回答"——这就是 ReAct 模式
（Reasoning + Acting：先推理要不要动手，再行动，拿到结果继续推理）。

执行流程（重点：不再是直线，而是"循环"）：
  用户消息 → agent 节点（LLM 思考）
                ↓ 决定调用工具？              ↓ 不需要工具
          tools 节点（真正执行工具）              ↓
                ↓ 结果喂回                    END（直接回答）
            回到 agent 节点（继续思考）...

核心学习点：
  1. @tool 装饰器：把普通 Python 函数变成"LLM 能看懂的工具"
     （函数名 + docstring + 参数类型，就是 LLM 的"工具说明书"）
  2. llm.bind_tools(TOOLS)：把工具清单交给模型，它才"知道"有哪些工具可调
  3. ToolNode + tools_condition：LangGraph 内置的循环积木
  4. docstring 很重要：LLM 靠它判断"什么情况该用这个工具"
"""

import ast
import operator
from datetime import datetime

from langchain.chat_models import init_chat_model
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app.core.config import get_settings

settings = get_settings()

llm = init_chat_model(
    settings.llm_model,
    model_provider="openai",
    api_key=settings.llm_api_key,
    base_url=settings.llm_base_url,
)

# ---- 工具定义：三个 @tool 函数 ----
# 写工具 = 写普通函数 + 好的 docstring。docstring 是给 LLM 看的使用说明，
# 写得越清楚，LLM 调用得越准。


@tool
def get_current_time() -> str:
    """获取当前的本地时间，格式为 YYYY-MM-DD HH:MM:SS。凡是需要知道"现在几点"的问题都必须调用本工具，禁止凭记忆猜测时间。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# 计算器的"安全求值"：绝不能用 eval() 直接算 LLM 传来的字符串（有代码注入风险）。
# 这里用 ast 解析成语法树，只放行四则运算节点，其他一律拒绝。
_ALLOWED_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,  # 负号
}


def _safe_eval(node: ast.expr) -> float:
    """递归求值：只允许数字和四则运算。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_OPERATORS:
        return _ALLOWED_OPERATORS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_OPERATORS:
        return _ALLOWED_OPERATORS[type(node.op)](_safe_eval(node.operand))
    raise ValueError(f"不支持的表达式元素：{type(node).__name__}")


@tool
def calculator(expression: str) -> str:
    """计算一个算术表达式的值，支持 + - * / ** % 和括号。所有数学计算必须调用本工具，禁止心算。示例输入：'(3+5)*2'"""
    try:
        result = _safe_eval(ast.parse(expression, mode="eval").body)
        return f"{expression} = {result:g}"
    except (ValueError, ZeroDivisionError, SyntaxError) as e:
        return f"计算失败：{e}"  # 工具失败也返回字符串，让 LLM 自己决定下一步怎么办


@tool
def get_weather(city: str) -> str:
    """查询指定城市的天气（模拟数据）。支持：北京、上海、广州、杭州。其他城市会返回无数据。"""
    mock_data = {
        "北京": "晴，12°C，西北风 3 级",
        "上海": "多云，18°C，湿度 65%",
        "广州": "小雨，25°C，湿度 80%",
        "杭州": "阴，16°C，湿度 70%",
    }
    return mock_data.get(city, f"{city}：暂无天气数据（本工具仅支持模拟的 4 个城市）")


TOOLS = [get_current_time, calculator, get_weather]

# ---- 组装 ReAct 图：agent 和 tools 两个节点来回循环 ----


def build_graph(model) -> object:
    """组装 ReAct 图。抽出成函数是为了测试：测试时传入"假模型"，不花 token。

    循环的读法（这是本砖最重要的一张图）：
      agent --tools_condition--> tools（LLM 回复里带 tool_calls 时）
      agent --tools_condition--> END  （LLM 直接给答案时）
      tools --> agent（工具结果喂回去，LLM 继续思考，可能再次调用工具）

    注意节点命名：tools_condition 默认把"要调工具"路由到名为 "tools" 的节点。
    """
    builder = StateGraph(MessagesState)
    builder.add_node(
        "agent",
        lambda state: {"messages": [model.bind_tools(TOOLS).invoke(state["messages"])]},
    )
    builder.add_node("tools", ToolNode(TOOLS))  # 真正执行工具的节点
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition)  # 分岔口：调工具 or 结束
    builder.add_edge("tools", "agent")  # 循环的"回去"那条边
    return builder.compile(checkpointer=InMemorySaver())


# 供 AG-UI / main.py 使用的正式图（真实 LLM）
graph = build_graph(llm)

"""砖 3：记忆（持久化）—— 重启服务后对话还能续上。

复制自砖 2 的 ReAct 循环（老砖只能看不能复用，所以整文件复制再改）。
本砖唯一的新增：**checkpointer 从内存换成 Postgres**，图结构一行没改。

砖 2 的记忆问题：InMemorySaver 把对话历史存在进程内存里，uvicorn 一重启
全丢——砖 1 的"记忆幻觉"实验（我叫小王→重启→不记得）根源就在这。

砖 3 的解法（三步）：
  1. AsyncPostgresSaver：State 快照写入 Postgres（表由 setup() 自动建）
  2. thread_id：每个会话一个独立档案柜。AG-UI 适配层自动把前端传来的
     threadId 塞进 config["configurable"]["thread_id"]，graph 不用自己管
  3. checkpointer 由 main.py 的 lifespan 创建后注入 build_graph()——
     异步资源要跟应用生命周期绑定，不能在模块顶层随手建

执行流程（和砖 2 完全一样，再看一遍巩固）：
  用户消息 → agent 节点（LLM 思考）
                ↓ 决定调用工具？              ↓ 不需要工具
          tools 节点（真正执行工具）              ↓
                ↓ 结果喂回                    END（直接回答）
            回到 agent 节点（继续思考）...

LangSmith 可观测性：只要 .env 里 LANGSMITH_TRACING=true + LANGSMITH_API_KEY，
langchain-core 自动把每轮对话的完整 trace（每次 LLM 调用、每个工具执行）
上报到 smith.langchain.com——本文件零代码，这就是"配置即接入"。
"""

import ast
import operator
from datetime import datetime

from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver  # 保留：测试用内存版（快、不用数据库）
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

# ---- 工具定义：三个 @tool 函数（与砖 2 相同——老砖只能看，所以复制过来） ----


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


# ---- 组装 ReAct 图：和砖 2 的唯一区别是 checkpointer 由外部注入 ----


def build_graph(model, checkpointer=None) -> object:
    """组装 ReAct 图，checkpointer 决定"记忆存在哪"。

    参数：
      model        —— LLM 实例（测试时传剧本替身，不花 token）
      checkpointer —— 记忆存档器：
        - None                → InMemorySaver（默认，测试用，重启即丢）
        - AsyncPostgresSaver  → 存 Postgres（正式版，重启不丢，砖 3 的主角）

    为什么抽成参数而不是在图里写死？两个理由：
      1. 测试可以传 InMemorySaver，不用为单测起数据库
      2. "记忆存在哪"和"图怎么跑"是两件独立的事——这就是可替换的依赖注入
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
    return builder.compile(checkpointer=checkpointer or InMemorySaver())


# 正式图不在这里创建！砖 3 的 checkpointer 需要异步初始化（连数据库、建表），
# 所以 graph 由 main.py 的 lifespan 在应用启动时组装——这是和砖 2 的重要结构差异。

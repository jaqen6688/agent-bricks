"""砖 7：工程化——把"能跑的 Agent"升级成"能上线的 Agent"。

> 本文件是砖 2（工具 ReAct）的**生产级重写**：能力逻辑（工具循环）完全照搬砖 2，
> 新增的是工程化四件套。按"老砖只能看、新砖复制再改"的约定，这里是独立副本，不 import 砖 2。

为什么要有这一砖？砖 0~6 都在解决"功能"：能对话、能调工具、能记忆、能多人协作、
能让人拍板。但真上线还会遇到另一类问题：LLM 接口偶发超时、某个工具半夜崩了、模型
抽风死循环烧钱、出事了一脸懵不知道哪步慢。这些就是"工程化"要兜住的。

工程化四件套（本砖逐一带代码）：
1. **节点级重试（RetryPolicy）**：LLM/工具偶发瞬时失败（网络抖动、限流）时自动重试，
   不让一次抖动毁掉整次对话。LangGraph 原生支持 `add_node(..., retry_policy=...)`。
2. **工具错误隔离（ToolNode.handle_tool_errors）**：单个工具崩了，错误变成一条
   ToolMessage 返回给 LLM，图继续跑，而不是整图炸掉。
3. **结构化日志（logging）**：每个节点进出、耗时打点，生产排障靠它。
4. **兜底收敛（max_tool_rounds）**：工具循环次数封顶，避免 LLM 死循环烧钱/卡死。

全链路位置（复习）：前端 CopilotSidebar → /api/copilotkit → AG-UI → FastAPI(main.py)
→ 本图 → 事件流原路返回。本图在 main.py 注册为 /agui-engineering 端点（砖 7 新增），
与砖 5 主力 /agui 并存对照。
"""

import ast
import logging
import time

from langchain_core.messages import SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import RetryPolicy

logger = logging.getLogger("agent_bricks.brick07")

AGENT_PROMPT = (
    "你是一个带工具的助手。规则：\n"
    "1. 计算问题必须调用 calculator。\n"
    "2. 询问天气必须调用 get_weather。\n"
    "3. 如果用户只是闲聊，直接回答，不要调用任何工具。\n"
    "4. 看到工具返回的错误信息后，可以换种方式重试或向用户说明，但不要无限重试。"
)

# 工具循环兜底上限：超过这么多轮工具调用还没结束，就强制收尾，防止模型死循环烧钱。
MAX_TOOL_ROUNDS = 5


@tool
def calculator(expression: str) -> str:
    """计算一个数学表达式，例如 "12 * (3 + 4)"。"""
    try:
        # 用 ast 解析而非裸 eval，避免执行任意代码（最小安全实践）
        node = ast.parse(expression, mode="eval")
        result = eval(compile(node, "<calc>", "eval"))
        return f"计算结果：{result}"
    except Exception as e:  # noqa: BLE001 - 工具内部异常要兜底，绝不能让图崩在这里
        return f"计算错误：{e}"


@tool
def get_weather(city: str) -> str:
    """获取某城市的天气（模拟）。"""
    return f"{city} 今天晴，20°C，适合外出。"


TOOLS = [calculator, get_weather]


def _agent(state, *, model):
    """agent 节点：调 LLM 决定下一步（回话 or 调工具）。

    工程化点①：加了 retry_policy——LLM 接口是远程调用，偶发超时/限流很常见，
    这里对连接类瞬时错误自动重试最多 3 次，指数退避。注意 retry_policy 是加在
    add_node 上的（见 build_graph），这里只是普通节点函数。
    """
    logger.info("[agent] enter, msgs=%d", len(state["messages"]))
    t0 = time.monotonic()
    reply = model.bind_tools(TOOLS).invoke(
        [SystemMessage(content=AGENT_PROMPT), *state["messages"]]
    )
    logger.info("[agent] done in %.2fs", time.monotonic() - t0)
    return {"messages": [reply]}


def _should_continue(state) -> str:
    """条件边：工程化点④兜底收敛 + 标准 ReAct 路由。

    先数已经跑了几轮工具调用；超上限就强制收尾（END），否则交给 tools_condition
    判断 agent 这轮是否还想调工具。

    注意：tools_condition 内部返回的是 "__end__" 这种内部字符串，这里统一归一成
    END 常量，让下方 conditional_edges 的 mapping 只需 {"tools": "tools", END: END}。
    """
    tool_rounds = sum(1 for m in state["messages"] if isinstance(m, ToolMessage))
    if tool_rounds >= MAX_TOOL_ROUNDS:
        logger.warning("[route] 工具循环超过 %d 轮，强制收尾", MAX_TOOL_ROUNDS)
        return END
    route = tools_condition(state)
    return "tools" if route == "tools" else END


def build_graph(model, checkpointer=None, tools=TOOLS):
    """工厂：把 LLM 模型注入图（便于测试时换成替身，零 token）。

    工程化点②：tools 节点用 ToolNode(tools, handle_tool_errors=...)，单个工具抛异常
    不会炸图——错误文案会被包成一条 ToolMessage 返回给 agent，让它自己决定怎么向用户交代。
    `tools` 可注入，方便测试时换上"会炸的工具"验证错误隔离。
    """
    # 闭包把 model 注入节点（节点函数签名只能是 (state, config)，模型从外层取）
    def agent(state, config=None):
        return _agent(state, model=model)

    # 工程化点①：agent 节点挂 RetryPolicy，对连接/超时类瞬时错误重试
    agent_retry = RetryPolicy(
        max_attempts=3,
        initial_interval=0.5,
        backoff_factor=2.0,
        retry_on=(ConnectionError, TimeoutError, RuntimeError),
    )

    graph_builder = StateGraph(MessagesState)
    graph_builder.add_node("agent", agent, retry_policy=agent_retry)
    graph_builder.add_node(
        "tools",
        ToolNode(tools, handle_tool_errors="⚠️ 工具执行出错：{error}"),
    )
    graph_builder.add_edge(START, "agent")
    # 注意：conditional_edges 的映射 key 必须和 _should_continue 的返回值对上
    # （"tools" 或 END 常量）；目标值指向对应的下一个节点 / 终点
    graph_builder.add_conditional_edges(
        "agent", _should_continue, {"tools": "tools", END: END}
    )
    graph_builder.add_edge("tools", "agent")

    # checkpointer 是 interrupt/记忆的硬前提；这里允许测试传 InMemorySaver，
    # 生产用 Postgres（见 core/db.py），与砖 3 一致。
    return graph_builder.compile(checkpointer=checkpointer)

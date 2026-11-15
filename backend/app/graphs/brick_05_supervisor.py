"""砖 5：多 Agent 协作（supervisor）—— 一个调度员指挥多个专家。

复制自砖 4 的能力件（老砖只能看不能复用），本砖的新增：
  1. supervisor 节点：用 LLM 做"路由决策"——下一个轮到谁、什么时候结束
  2. 三个专家各为一棵**子图**（subgraph）：chat 专家（纯对话）、tools 专家
     （计算/时间/天气）、rag 专家（知识库检索）
  3. Command 路由：节点返回 Command(goto=...) 动态决定下一条边
  4. handoff 事件：每次调度决策发一个 CustomEvent 给前端（谁 → 谁 + 理由）

砖 4 的问题：一个 agent 身上挂着全部工具（时间/计算器/天气/检索）——
提示词要兼顾所有职责，工具多了 LLM 选择错误率上升，职责边界模糊。

砖 5 的解法（supervisor 模式，LangGraph 官方多 Agent 架构之一）：
  单一调度员 + 多个专家。supervisor 不干活，只看对话现状决定：
    闲聊 → 交给 chat 专家；要算数 → tools 专家；查文档 → rag 专家；
    问题已答完 → FINISH。每个专家只挂自己的工具、只写自己的提示词。

执行流程（handoff = 调度权交接）：
  用户消息 → supervisor（决策：交给谁？）
                ↓ Command(goto="expert_rag")
           rag 专家子图（内部自己跑 ReAct 循环）→ 回到 supervisor
                ↓ 再决策：还差什么？→ Command(goto="expert_tools")
           tools 专家子图 → 回到 supervisor
                ↓ 问题答完了 → Command(goto=END)

子图与消息合并（本砖关键设计）：
  专家子图和父图共用 MessagesState——父图把 messages 传进去，子图内部的
  ReAct 循环照常追加 AI/Tool 消息，返回后 add_messages reducer 把新消息
  合并回父图。所以前端消息流里能看到每个专家的完整工具调用过程，
  而各专家的系统提示词都是"临时拼装"不进 State（砖 4 同款手法）。

  State 隔离：子图只声明 messages——父图 Future state 里其他字段
  （如 handoff_count）子图看不见也改不了，天然隔离。

LangSmith：延续零代码接入，supervisor 的每轮决策、每个专家的内部循环
都各自成一段 trace，比砖 4 的单 agent 更好观察调度行为。
"""

import ast
import json
import operator
import re
from datetime import datetime
from typing import NotRequired

from langchain_core.callbacks import dispatch_custom_event
from langchain_core.messages import SystemMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Command
from psycopg_pool import AsyncConnectionPool

from app.core.rag import embed_texts, search_similar


class SupervisorState(MessagesState):
    """父图 State：messages 之外只加一个调度计数。

    handoff_count 是 supervisor 模式的"防死循环保险"：LLM 决策有随机性，
    可能反复把任务转给同一个专家（实测发生过连续 4 次）。提示词只能
    降低概率，代码计数才是确定性兜底——这是多 Agent 系统的工程纪律。
    专家子图只声明 MessagesState，看不见也改不了这个字段（状态隔离）。
    """

    handoff_count: NotRequired[int]

# ---- 专家可用的工具（复制自砖 2/4，老砖只能看） ----

_ALLOWED_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,  # 负号
}


def _safe_eval(node) -> float:
    """递归求值：只允许数字和四则运算（和砖 2 相同）。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_OPERATORS:
        return _ALLOWED_OPERATORS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_OPERATORS:
        return _ALLOWED_OPERATORS[type(node.op)](_safe_eval(node.operand))
    raise ValueError(f"不支持的表达式元素：{type(node).__name__}")


@tool
def get_current_time() -> str:
    """获取当前的本地时间，格式为 YYYY-MM-DD HH:MM:SS。凡是需要知道"现在几点"的问题都必须调用本工具，禁止凭记忆猜测时间。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@tool
def calculator(expression: str) -> str:
    """计算一个算术表达式的值，支持 + - * / ** % 和括号。所有数学计算必须调用本工具，禁止心算。示例输入：'(3+5)*2'"""
    try:
        result = _safe_eval(ast.parse(expression, mode="eval").body)
        return f"{expression} = {result:g}"
    except (ValueError, ZeroDivisionError, SyntaxError) as e:
        return f"计算失败：{e}"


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


# 砖 4 的检索工具工厂（依赖注入 search_fn，测试传假函数）
def make_rag_search(search_fn):
    @tool
    def rag_search(query: str) -> str:
        """在用户上传的知识库文档中检索与 query 最相关的内容片段。凡是关于用户上传文档、课程笔记、内部资料的问题，或需要查证具体事实细节时，都应该先调用本工具。返回内容包含来源文件名和相似度分数。"""
        import asyncio

        results = asyncio.run(search_fn(query, 4))
        if not results:
            return "（知识库中没有找到相关内容）"
        parts = [f"[来源: {r['filename']} | 相似度: {r['score']}]\n{r['content']}" for r in results]
        return "\n\n---\n\n".join(parts)

    return rag_search


# ---- 专家子图：每个专家 = 一个独立的小 ReAct 图 ----


def _build_react_expert(tools: list, system_prompt: str, model):
    """通用专家子图工厂：agent + tools 循环（砖 2 的 ReAct 结构）。

    每个专家都是独立编译的子图，随后作为"一个节点"嵌进父图——
    对父图来说它就是个黑盒节点，内部循环再复杂也只是一个 super-step。
    """
    builder = StateGraph(MessagesState)
    builder.add_node(
        "agent",
        lambda state: {
            "messages": [
                model.bind_tools(tools).invoke(
                    [SystemMessage(content=system_prompt)] + list(state["messages"])
                )
            ]
        },
    )
    builder.add_node("tools", ToolNode(tools))
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    return builder.compile()


def _build_chat_expert(system_prompt: str, model):
    """chat 专家：单节点子图（不挂工具，闲聊问答不需要）。"""
    builder = StateGraph(MessagesState)
    builder.add_node(
        "agent",
        lambda state: {
            "messages": [
                model.invoke(
                    [SystemMessage(content=system_prompt)] + list(state["messages"])
                )
            ]
        },
    )
    builder.add_edge(START, "agent")
    builder.add_edge("agent", END)
    return builder.compile()

EXPERT_CHAT_PROMPT = (
    "你是通用问答专家，负责闲聊、寒暄和常识问答。回答简洁友好。"
    "还有一种情况：调度员可能在其他专家完成后让你收尾总结——这时请基于"
    "对话历史里各专家的汇报，对用户的完整问题给出一段总结回答。"
    "如果你判断问题需要计算、查时间天气或查用户的知识库文档，"
    "直接回答'这个问题超出我的职责范围'——调度员会转给合适的专家。"
)

EXPERT_TOOLS_PROMPT = (
    "你是计算与实用信息专家，擅长调用工具完成计算、查时间、查天气。"
    "必须用工具完成任务，禁止心算或猜测。完成后用一句话报告结果。"
    "你只负责计算与实用信息：即使问题里夹带知识库查询等其他任务，也只回答本职责部分，"
    "并说明'其余任务请转交其他专家'。"
)

EXPERT_RAG_PROMPT = (
    "你是知识库检索专家。回答知识库相关问题前必须先调 rag_search；"
    "引用的内容必须来自检索结果并标注来源文件名，格式如（来源: xxx.md）。"
    "检索不到就回答'知识库中没有相关内容'，禁止编造。"
    "你只负责查资料：即使问题里夹带计算等其他任务，也只回答知识库部分，"
    "并说明'计算等其他任务请转交其他专家'——调度员会安排后续步骤。"
)

# supervisor 路由表：决策字段 → 节点名
EXPERT_ROUTES = {"expert_chat", "expert_tools", "expert_rag"}

SUPERVISOR_PROMPT = (
    "你是调度员（supervisor），不亲自回答问题，只决定下一步谁来做。\n"
    "团队成员：\n"
    "- expert_chat：闲聊、寒暄、常识问答\n"
    "- expert_tools：计算、查时间、查天气\n"
    "- expert_rag：查用户上传的知识库文档\n"
    "规则：\n"
    "1. 看对话最后是谁说的：如果是某位专家刚汇报完，检查用户的问题是否已完全解答；\n"
    "   解答了 → FINISH；还差一部分（比如先查了资料还需要计算）→ 转给对应专家。\n"
    "2. 绝对不要把任务重复转给同一个专家：如果对话里该专家已经汇报过这部分，"
    "   说明任务已完成，直接 FINISH。\n"
    "3. 如果最后是用户提问，按问题性质选专家。\n"
    "3. 只输出一个 JSON 对象，格式："
    '{"next": "expert_chat|expert_tools|expert_rag|FINISH", "reason": "一句话理由"}'
)


def _parse_decision(text: str) -> dict:
    """从 LLM 输出里解析路由决策（容错：模型可能裹 markdown 代码块）。"""
    match = re.search(r"\{[^{}]*\}", text, re.DOTALL)
    if not match:
        return {"next": "FINISH", "reason": "无法解析调度输出，默认结束"}
    try:
        decision = json.loads(match.group())
    except json.JSONDecodeError:
        return {"next": "FINISH", "reason": "调度输出不是合法 JSON，默认结束"}
    nxt = decision.get("next")
    if nxt not in EXPERT_ROUTES and nxt != "FINISH":
        return {"next": "FINISH", "reason": f"未知路由目标 {nxt}，默认结束"}
    return decision


def build_graph(
    model,
    checkpointer=None,
    search_fn=None,
    pool: AsyncConnectionPool | None = None,
    on_handoff=None,
) -> object:
    """组装 supervisor 多 Agent 图。

    参数：
      model        —— LLM 实例（supervisor 和所有专家共用；测试传剧本替身）
      checkpointer —— 记忆存档器（None → InMemorySaver；正式版由 lifespan 注入）
      search_fn    —— rag 专家的检索函数（None → 用 pool 走 pgvector，砖 4 同款）
      pool         —— Postgres 连接池（search_fn 为 None 时必传）
      on_handoff   —— 调度事件回调 callable({from, to, reason})：
        - None  → 用 langchain 的 dispatch_custom_event 发 AG-UI CustomEvent
                  （适配层转发给前端，前端"当前专家"指示条消费）
        - 传函数 → 测试里收集 handoff 事件做断言
    """
    if on_handoff is None:
        def on_handoff(payload: dict) -> None:
            # AG-UI 适配层把 LangGraph 的 on_custom_event 原样转发给前端，
            # 前端 agent.subscribe({onCustomEvent}) 消费——handoff 徽章的数据源
            dispatch_custom_event("handoff", payload)
    notify = on_handoff

    if search_fn is None:
        if pool is None:
            raise ValueError("search_fn 和 pool 至少给一个（正式版传 pool，测试版传 search_fn）")

        async def default_search(query: str, top_k: int) -> list[dict]:
            embedding = (await embed_texts([query]))[0]
            return await search_similar(pool, embedding, top_k)

        search_fn = default_search

    # 三个专家子图（各自独立编译，随后作为节点嵌入父图）
    expert_chat = _build_chat_expert(EXPERT_CHAT_PROMPT, model)
    expert_tools = _build_react_expert(
        [get_current_time, calculator, get_weather], EXPERT_TOOLS_PROMPT, model
    )
    expert_rag = _build_react_expert([make_rag_search(search_fn)], EXPERT_RAG_PROMPT, model)

    def supervisor(state: SupervisorState):
        """调度节点：LLM 决策 → Command 路由。

        决策消息不进 State（临时构造），对话流里只有专家的回复——
        调度过程通过 handoff 事件告知前端，不污染对话。

        metadata={"emit-messages": False}：AG-UI 适配层会转发所有 LLM 的流式
        输出（supervisor 调 LLM 也算！），不关掉的话决策 JSON 会以 assistant
        消息的形态泄漏进前端对话流。适配层认这个开关（emit-messages/emit-tool-calls）。

        防死循环：handoff_count 超过上限（5）时不再信任 LLM 决策，强制转
        chat 专家做收尾总结——确定性代码兜底，提示词只是降低概率。
        """
        count = state.get("handoff_count", 0)
        if count >= 5:
            payload = {"from": "supervisor", "to": "expert_chat", "reason": "调度次数超限，强制收尾"}
            notify(payload)
            return Command(
                goto="expert_chat",
                update={"handoff_count": count + 1},
            )

        response = model.invoke(
            [SystemMessage(content=SUPERVISOR_PROMPT)] + list(state["messages"]),
            config={"metadata": {"emit-messages": False}},
        )
        decision = _parse_decision(str(response.content))
        nxt = decision["next"]
        payload = {"from": "supervisor", "to": nxt, "reason": decision.get("reason", "")}
        notify(payload)
        if nxt == "FINISH":
            return Command(goto=END)
        return Command(goto=nxt, update={"handoff_count": count + 1})

    builder = StateGraph(SupervisorState)
    builder.add_node("supervisor", supervisor)
    builder.add_node("expert_chat", expert_chat)  # 子图直接作为节点
    builder.add_node("expert_tools", expert_tools)
    builder.add_node("expert_rag", expert_rag)
    builder.add_edge(START, "supervisor")
    # 专家处理完回到 supervisor 再决策——handoff 的"交接回来"这一半
    for name in EXPERT_ROUTES:
        builder.add_edge(name, "supervisor")
    return builder.compile(checkpointer=checkpointer or InMemorySaver())

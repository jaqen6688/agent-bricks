"""砖 4：RAG —— Agent 能基于自有知识库回答，还能"知道自己不知道"。

复制自砖 3 的记忆图（老砖只能看不能复用），本砖的新增：
  1. rag_search 工具：把知识库检索注册成 @tool，agent 自主决定"要不要查资料"
  2. 系统提示词：约束 LLM 只基于检索结果回答，查不到就直说（拒答）

砖 3 的问题：agent 只"知道"训练时见过的通用知识。你上传的课程笔记、公司文档，
它一无所知——硬问就一本正经地胡编（幻觉）。

砖 4 的解法（RAG = Retrieval-Augmented Generation，检索增强生成）：
  知识不放模型肚子里，放数据库里（documents 表 + pgvector 向量）。
  agent 遇到"知识库里可能有答案"的问题时，调 rag_search 工具查几块最相似的
  文档片段，把它们塞进上下文再回答——回答有了事实依据，还能标引用来源。

为什么检索做成工具而不是固定节点？（本砖最重要的架构取舍）
  工具版：agent 自己判断——"你好"不检索，"课件里怎么说的"才检索。
          灵活，且前端复用砖 2 的工具调用可视化，引用来源天然可见。
  节点版：每次提问都先检索再生成（retrieve → generate 固定管线）。
          流程可控、不依赖 LLM 判断力，但"闲聊也查库"既慢又费 token。
  教学项目选工具版，节点版改法见讲义 FAQ（动手实验）。

执行流程（比砖 3 多一个工具，循环结构不变）：
  用户消息 → agent 节点（LLM 思考）
                ↓ 知识库问题？
          rag_search（向量检索）→ 检索块喂回 → agent 带着资料回答
                ↓ 普通问题
          time/calculator/weather 照旧 / 直接回答

LangSmith：延续砖 3 的零代码接入，rag_search 的入参出参也会出现在 trace 里。
"""

import ast
import asyncio
import operator
from datetime import datetime

from langchain_core.messages import SystemMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from psycopg_pool import AsyncConnectionPool

from app.core.rag import embed_texts, search_similar

# ---- 复用砖 3 的三个基础工具（老砖只能看，所以整段复制过来） ----

_ALLOWED_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,  # 负号
}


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


# ---- 本砖主角：检索工具 ----


def make_rag_search(search_fn):
    """工厂：把"检索函数"包装成 @tool（依赖注入，砖 2/3 的同款思路）。

    为什么不直接 @tool 装饰一个函数？因为工具执行需要访问连接池（正式版查
    pgvector）或内存假数据（测试版）——闭包捕获注入的 search_fn，工具签名
    只暴露给 LLM 看的参数。
    """

    @tool
    def rag_search(query: str) -> str:
        """在用户上传的知识库文档中检索与 query 最相关的内容片段。凡是关于用户上传文档、课程笔记、内部资料的问题，或需要查证具体事实细节时，都应该先调用本工具。返回内容包含来源文件名和相似度分数。"""
        results = asyncio.run(search_fn(query, 4))
        if not results:
            # 明确告诉 LLM"没查到"——配合系统提示词，这是拒答的触发条件
            return "（知识库中没有找到相关内容）"
        # 把结果拼成带来源标注的文本块——LLM 回答时据此标注引用
        parts = [f"[来源: {r['filename']} | 相似度: {r['score']}]\n{r['content']}" for r in results]
        return "\n\n---\n\n".join(parts)

    return rag_search


# ---- 系统提示词：拒答纪律写在这里（prompt 工程是 RAG 可靠性的一半） ----

SYSTEM_PROMPT = (
    "你是一个助教，可以回答通用问题，也可以查询用户上传的知识库文档。\n"
    "回答知识库相关问题时的纪律：\n"
    "1. 先调 rag_search 检索，再回答；回答中引用的知识库内容必须来自检索结果，"
    "并标注来源文件名，格式如（来源: xxx.md）。\n"
    "2. 检索不到相关内容，或检索结果与问题明显无关时，直接回答"
    "'知识库中没有相关内容'，禁止编造。通用常识（如数学、时间）不受此限。"
)


def _safe_eval(node) -> float:
    """递归求值：只允许数字和四则运算（和砖 2/3 相同）。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_OPERATORS:
        return _ALLOWED_OPERATORS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_OPERATORS:
        return _ALLOWED_OPERATORS[type(node.op)](_safe_eval(node.operand))
    raise ValueError(f"不支持的表达式元素：{type(node).__name__}")


def build_graph(
    model,
    checkpointer=None,
    search_fn=None,
    pool: AsyncConnectionPool | None = None,
) -> object:
    """组装 RAG 记忆图。

    参数：
      model        —— LLM 实例（测试传剧本替身，不花 token）
      checkpointer —— 记忆存档器（None → InMemorySaver；正式版 PostgresSaver 由 lifespan 注入）
      search_fn    —— 检索函数 async (query, top_k) -> list[dict]：
        - None   → 用 pool 走 pgvector 真检索（正式版）
        - 传函数  → 测试版假数据（不碰 embedding 服务和数据库）
      pool         —— Postgres 连接池（正式版必传）

    每轮对话都临时拼一条 SystemMessage 再喂给模型（不会存进 State——
    State 更新只包含模型返回的 AIMessage），所以重启恢复后系统提示词依然生效。
    """
    if search_fn is None:
        if pool is None:
            raise ValueError("search_fn 和 pool 至少给一个（正式版传 pool，测试版传 search_fn）")

        async def default_search(query: str, top_k: int) -> list[dict]:
            embedding = (await embed_texts([query]))[0]
            return await search_similar(pool, embedding, top_k)

        search_fn = default_search

    rag_tool = make_rag_search(search_fn)
    tools = [get_current_time, calculator, get_weather, rag_tool]

    builder = StateGraph(MessagesState)
    builder.add_node(
        "agent",
        lambda state: {
            "messages": [
                model.bind_tools(tools).invoke(
                    [SystemMessage(content=SYSTEM_PROMPT)] + list(state["messages"])
                )
            ]
        },
    )
    builder.add_node("tools", ToolNode(tools))  # 真正执行工具的节点
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition)  # 分岔口：调工具 or 结束
    builder.add_edge("tools", "agent")  # 循环的"回去"那条边
    return builder.compile(checkpointer=checkpointer or InMemorySaver())

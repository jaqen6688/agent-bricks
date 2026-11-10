"""砖 1：最小 Agent —— 第一个真正"有大脑"的图。

和砖 0 的唯一区别：echo 节点换成了 call_model 节点——
不再由我们写死回复逻辑，而是把全部对话历史交给 LLM，让它来生成回复。

执行过程（还是单节点，但节点里是真实的智能）：
  用户消息进入 → call_model 节点调用 LLM → LLM 回复追加进 messages → 结束

核心学习点：
  1. 怎么创建一个 LLM 实例（init_chat_model，OpenAI 兼容接口可换任何厂商）
  2. 节点函数里怎么调用 LLM：llm.invoke(全部历史消息)
  3. 为什么传"全部历史"而不是只传最后一条——LLM 本身没有记忆，
     每次都是把完整对话历史重新给它，它才知道聊到哪了。
"""

from langchain.chat_models import init_chat_model  # 统一的模型工厂，支持各家厂商
from langchain_core.messages import SystemMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph

from app.core.config import get_settings

settings = get_settings()

# ---- 创建 LLM 实例（模块加载时创建一次，全图复用）----
# init_chat_model 是 LangChain 的"模型工厂"：换厂商只改 .env 里的三个配置，
# 代码不用动。因为走的是 OpenAI 兼容接口，DeepSeek、Kimi、Qwen 等都能直接用。
llm = init_chat_model(
    settings.llm_model,  # 模型名，如 gpt-4o-mini / deepseek-chat
    model_provider="openai",  # 用 OpenAI 兼容协议
    api_key=settings.llm_api_key,  # 密钥（来自 .env，绝不硬编码）
    base_url=settings.llm_base_url,  # 接口地址（换厂商 = 换这个）
)


def call_model(state: MessagesState) -> dict:
    """call_model 节点：把整个对话历史交给 LLM，拿回回复。

    state["messages"] 包含完整历史（AG-UI 适配层会把前端传来的
    历史消息都装进来）。llm.invoke 返回一条 AIMessage。
    """
    # reply = llm.invoke(state["messages"])

    system = SystemMessage(content="你是一个说话简短的皮卡丘，每句话不超过20个字，句尾带'皮卡'。")
    reply = llm.invoke([system, *state["messages"]])

    return {"messages": [reply]}


# ---- 组装图：结构和砖 0 完全一样，只是节点换人了 ----
builder = StateGraph(MessagesState)
builder.add_node("call_model", call_model)  # 入口 → call_model
builder.add_edge(START, "call_model")
builder.add_edge("call_model", END)

# checkpointer：AG-UI 适配层要求（砖 0 已学过），砖 3 换 Postgres 版
graph = builder.compile(checkpointer=InMemorySaver())

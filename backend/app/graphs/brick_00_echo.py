"""砖 0：echo graph。

这是整个项目的核心文件，也是你学习 LangGraph 的起点。
全链路：前端聊天框 → CopilotKit → AG-UI → 【本文件】 → 原路返回。

一个 LangGraph 由三样东西组成（先记住这个心智模型）：
  1. State（状态）：图里流动的数据。这里用现成的 MessagesState，本质是
     一个 {"messages": [...]} 字典，聊天消息按顺序存在里面。
  2. Node（节点）：一个普通 Python 函数，收到 State，返回对 State 的增量更新。
  3. Edge（边）：规定节点之间的执行顺序。START 是入口，END 是出口。

本图的执行过程：
  用户消息进入 → echo 节点把它加上 "[echo] " 前缀 → 结果追加进 messages → 结束。
"""

from langchain_core.messages import AIMessage  # AI 角色的消息类型（相对的还有 HumanMessage）
from langgraph.checkpoint.memory import InMemorySaver  # 内存版"存档器"，把每步状态存下来
from langgraph.graph import END, START, MessagesState, StateGraph


def echo_node(state: MessagesState) -> dict:
    """echo 节点：取出最后一条用户消息，加工后作为 AI 回复。

    约定：节点函数返回一个 dict，LangGraph 会把它合并进 State。
    messages 字段的合并规则是"追加"（由 MessagesState 内置的 add_messages
    reducer 决定），所以这里返回的 AIMessage 会被追加到历史消息末尾。
    """
    last = state["messages"][-1].content  # 最后一条消息 = 刚进来的用户消息
    #return {"messages": [AIMessage(content=f"[echo] {last}")]}
    return {"messages": [AIMessage(content=f"[hello] {last}")]}

def count_node(state: MessagesState) -> dict:
    last = state["messages"][-1].content
    return {"messages": [AIMessage(content=f"（上条回复共 {len(last)} 个字符）")]}

# ---- 组装图：三个动作，add_node / add_edge / compile ----
builder = StateGraph(MessagesState)  # 声明一张图，State 类型为 MessagesState
builder.add_node("echo", echo_node)  # 注册节点，起名叫 "echo"
builder.add_edge(START, "echo")  # 入口 → echo
builder.add_edge("echo", END)  # echo → 出口

builder.add_node("count", count_node)
builder.add_edge(START, "echo")
builder.add_edge("echo", "count")   # 串起来：echo → count
builder.add_edge("count", END)

# compile() 把"图纸"编译成可运行的对象。
# checkpointer 是"存档器"：AG-UI 适配层要求图必须带它（它靠存档恢复会话）。
# 砖 0 先用内存版（重启即丢），砖 3 会换成 Postgres 版实现持久记忆。
graph = builder.compile(checkpointer=InMemorySaver())

"""砖 5 测试：supervisor 调度（路由决策 / handoff 轨迹 / 消息合并）。

设计要点（延续砖 2~4）：不联网、不花 token、不起数据库——
- supervisor 的决策用剧本 JSON 文本（LLM 输出），专家的 tool_calls 写在剧本里
- rag 检索用假 search_fn（砖 4 同款）
- handoff 事件用注入的 on_handoff 回调收集（正式版走 dispatch_custom_event）

一个 model 实例同时扮演 supervisor 和所有专家——剧本就是"整场戏的顺序脚本"：
supervisor 决策 → 专家行动 → 汇报 → supervisor 再决策……直到 FINISH。
"""

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.graphs.brick_05_supervisor import build_graph


class ScriptedChatModel:
    """测试替身：按剧本顺序返回预写好的 AI 消息（砖 2 起的固定手法）。"""

    def __init__(self, responses: list[AIMessage]):
        self.responses = responses
        self.idx = 0

    def bind_tools(self, tools, **kwargs):
        return self

    def invoke(self, messages, **kwargs):
        msg = self.responses[self.idx % len(self.responses)]
        self.idx += 1
        fresh = msg.model_copy(deep=True)
        fresh.id = None  # 置空 id：add_messages 按 id 去重，复用会"消失"
        return fresh


def _decision(to: str, reason: str) -> AIMessage:
    """supervisor 的剧本消息：决策 JSON（正则可解析的最小形态）。"""
    return AIMessage(content=f'{{"next": "{to}", "reason": "{reason}"}}')


async def fake_search_hit(query: str, top_k: int) -> list[dict]:
    return [
        {
            "filename": "课件.md",
            "chunk_index": 0,
            "content": "课程内部代号是蓝鲸计划。",
            "score": 0.9,
        }
    ]


# ---- 单次 handoff：闲聊路由给 chat 专家 ----


def test_routes_to_chat_expert_and_finishes():
    """闲聊 → supervisor 交给 expert_chat → 专家回答 → supervisor FINISH。"""
    scripted = ScriptedChatModel(
        [
            _decision("expert_chat", "闲聊问题"),
            AIMessage(content="你好呀！"),  # chat 专家的回复
            _decision("FINISH", "问题已回答"),
        ]
    )
    handoffs: list[dict] = []
    graph = build_graph(scripted, search_fn=fake_search_hit, on_handoff=handoffs.append)

    state = graph.invoke(
        {"messages": [HumanMessage(content="你好")]},
        config={"configurable": {"thread_id": "t-sup-chat"}},
    )

    # handoff 轨迹：→ chat 专家 → 结束（两次调度）
    assert [h["to"] for h in handoffs] == ["expert_chat", "FINISH"]
    assert handoffs[0]["from"] == "supervisor"
    assert "闲聊" in handoffs[0]["reason"]
    # 最终回复就是 chat 专家那句话（经父图 State 合并回来）
    assert state["messages"][-1].content == "你好呀！"


# ---- 单次 handoff + 工具循环：计算问题 ----


def test_routes_to_tools_expert_with_tool_loop():
    """计算问题 → tools 专家内部跑 ReAct（calculator）→ 汇报 → FINISH。

    重点：工具消息（AIMessage tool_calls + ToolMessage）来自子图内部，
    合并回父图 State 后仍然完整——前端可视化依赖这一点。
    """
    scripted = ScriptedChatModel(
        [
            _decision("expert_tools", "数学计算"),
            AIMessage(
                content="",
                tool_calls=[{"name": "calculator", "args": {"expression": "12*12"}, "id": "c1"}],
            ),
            AIMessage(content="12 * 12 = 144。"),
            _decision("FINISH", "计算已完成"),
        ]
    )
    handoffs: list[dict] = []
    graph = build_graph(scripted, search_fn=fake_search_hit, on_handoff=handoffs.append)

    state = graph.invoke(
        {"messages": [HumanMessage(content="12 乘 12 等于多少？")]},
        config={"configurable": {"thread_id": "t-sup-tools"}},
    )

    assert [h["to"] for h in handoffs] == ["expert_tools", "FINISH"]
    assert state["messages"][-1].content == "12 * 12 = 144。"
    # 子图内部的工具消息保留在父图消息流里（消息合并的教学点）
    tool_msgs = [m for m in state["messages"] if isinstance(m, ToolMessage)]
    assert any("144" in str(m.content) for m in tool_msgs)


# ---- 两次 handoff：混合问题（先查资料再计算）——roadmap 验收场景 ----


def test_mixed_question_triggers_two_handoffs():
    """'课件里说的代号名称有 3 个字，帮我算下每个字平均多少笔画里的 3 个字占比'
    —— 简化为：先 rag 查代号，再 tools 算数。两次 handoff 后 FINISH。"""
    scripted = ScriptedChatModel(
        [
            _decision("expert_rag", "先查知识库"),
            AIMessage(
                content="",
                tool_calls=[{"name": "rag_search", "args": {"query": "课程代号"}, "id": "r1"}],
            ),
            AIMessage(content="课件说：内部代号是'蓝鲸计划'（来源: 课件.md）。"),
            _decision("expert_tools", "再算个数"),
            AIMessage(
                content="",
                tool_calls=[{"name": "calculator", "args": {"expression": "4/2"}, "id": "c2"}],
            ),
            AIMessage(content="代号 4 个字（含引号 6 个），除以 2 = 2。"),
            _decision("FINISH", "查资料和计算都完成了"),
        ]
    )
    handoffs: list[dict] = []
    graph = build_graph(scripted, search_fn=fake_search_hit, on_handoff=handoffs.append)

    state = graph.invoke(
        {"messages": [HumanMessage(content="课件里的代号是什么？把它字数除以 2。")]},
        config={"configurable": {"thread_id": "t-sup-mixed"}},
    )

    # 两次 handoff 到不同专家 + 最后结束（共 3 次调度）
    assert [h["to"] for h in handoffs] == ["expert_rag", "expert_tools", "FINISH"]
    # 两种工具的调用痕迹都在消息流里
    tool_names = [m.name for m in state["messages"] if isinstance(m, ToolMessage)]
    assert "rag_search" in tool_names and "calculator" in tool_names


# ---- 容错：supervisor 输出不是合法 JSON → 默认 FINISH ----


def test_unparseable_decision_defaults_to_finish():
    """模型输出乱文本时不得崩溃或乱路由：直接结束（安全兜底）。"""
    scripted = ScriptedChatModel([AIMessage(content="我觉得应该交给……嗯……")])
    handoffs: list[dict] = []
    graph = build_graph(scripted, search_fn=fake_search_hit, on_handoff=handoffs.append)

    state = graph.invoke(
        {"messages": [HumanMessage(content="随便说点什么")]},
        config={"configurable": {"thread_id": "t-sup-bad"}},
    )

    assert [h["to"] for h in handoffs] == ["FINISH"]
    assert "默认结束" in handoffs[0]["reason"]
    # 对话流里只有用户消息（没有专家被叫起来）
    assert len(state["messages"]) == 1


# ---- 结构：search_fn/pool 双缺报错（参数校验前移） ----


def test_build_graph_requires_search_fn_or_pool():
    import pytest

    with pytest.raises(ValueError, match="search_fn 和 pool"):
        build_graph(ScriptedChatModel([AIMessage(content="x")]))


# ---- checkpointer 注入不受多 Agent 结构影响（砖 3 的记忆机制照常工作） ----


def test_memory_works_across_supervised_turns():
    """同一 thread 两轮对话，历史累积（supervisor 第二轮能看到第一轮内容）。"""
    scripted = ScriptedChatModel(
        [
            _decision("expert_chat", "闲聊"),
            AIMessage(content="我叫小王。"),
            _decision("FINISH", "已回答"),
            _decision("FINISH", "无事可做（演示：实际会交给 chat 专家复述）"),
        ]
    )
    graph = build_graph(scripted, search_fn=fake_search_hit, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "t-sup-mem"}}

    graph.invoke({"messages": [HumanMessage(content="我叫小王")]}, config)
    graph.invoke({"messages": [HumanMessage(content="你好")]}, config)

    snapshot = graph.checkpointer.get_tuple(config)
    assert snapshot is not None
    assert any("小王" in str(m.content) for m in snapshot.checkpoint["channel_values"]["messages"])

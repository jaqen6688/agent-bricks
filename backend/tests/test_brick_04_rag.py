"""砖 4 测试：RAG（切分 + 检索工具 + 拒答触发条件）。

设计要点（延续砖 2/3）：不联网、不花 token、不起数据库、不调 embedding 服务——
- 检索"机制"（查到→喂回→回答，查不到→拒答触发）用注入的假 search_fn 测
- 检索"介质"（pgvector + HNSW 索引真的能查）由验收实验保证（上传→提问）
- 切分是纯函数，直接断言输入输出

分不清这两层，测试就得为每个用例起真库真模型——又慢又飘。
"""

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.core.rag import chunk_text
from app.graphs.brick_04_rag import build_graph


class ScriptedChatModel:
    """测试替身：按剧本顺序返回预写好的 AI 消息（砖 2 起的固定手法）。"""

    def __init__(self, responses: list[AIMessage]):
        self.responses = responses
        self.idx = 0

    def bind_tools(self, tools, **kwargs):
        return self  # tool_calls 直接写在剧本消息里，不用真绑定

    def invoke(self, messages, **kwargs):
        msg = self.responses[self.idx % len(self.responses)]
        self.idx += 1
        fresh = msg.model_copy(deep=True)
        fresh.id = None  # 置空 id：add_messages 按 id 去重，复用会"消失"
        return fresh


async def fake_search_hit(query: str, top_k: int) -> list[dict]:
    """假检索（命中版）：返回固定的文档块，模拟 pgvector 查到了。"""
    return [
        {
            "filename": "课件.md",
            "chunk_index": 3,
            "content": "LangGraph 的 checkpointer 负责在超级步之间保存 State 快照。",
            "score": 0.91,
        }
    ]


async def fake_search_miss(query: str, top_k: int) -> list[dict]:
    """假检索（未命中版）：知识库没这块内容。"""
    return []


# ---- 切分：纯函数，直接测 ----


def test_chunk_text_short_paragraphs():
    """短段落一段一块，不合并不切分。"""
    chunks = chunk_text("第一段内容。\n\n第二段内容。\n\n第三段内容。")
    assert len(chunks) == 3
    assert chunks[0] == "第一段内容。"


def test_chunk_text_long_paragraph_overlaps():
    """长段落按窗口硬切，相邻块有重叠（重叠区内容应同时出现在两块里）。"""
    para = "字" * 1000  # 1000 字的长段落（默认 chunk_size=500, overlap=80）
    chunks = chunk_text(para)
    assert len(chunks) == 3  # step=420 → 0..500 / 420..920 / 840..1340（截到 1000）
    # 重叠区：第 1 块的尾部 80 字 == 第 2 块的开头 80 字
    assert chunks[0][-80:] == chunks[1][:80]
    assert chunks[1][-80:] == chunks[2][:80]
    # 拼回去的内容不该丢字：三块覆盖了整段（中间有重叠所以总和 > 1000）
    assert sum(len(c) for c in chunks) >= 1000


# ---- 检索工具：查到 / 查不到两条路径 ----


def test_rag_search_hit_feeds_result_back():
    """agent 调 rag_search → 假检索命中 → ToolMessage 带来源与内容 → LLM 回答。"""
    scripted = ScriptedChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"name": "rag_search", "args": {"query": "checkpointer"}, "id": "call_1"}],
            ),
            AIMessage(content="课件说：checkpointer 负责保存 State 快照（来源: 课件.md）。"),
        ]
    )
    graph = build_graph(scripted, search_fn=fake_search_hit)

    state = graph.invoke(
        {"messages": [HumanMessage(content="课件里 checkpointer 是什么？")]},
        config={"configurable": {"thread_id": "t-rag-hit"}},
    )

    messages = state["messages"]
    # 第二条应是 ToolMessage（rag_search 的执行结果）
    tool_msg = next(m for m in messages if isinstance(m, ToolMessage))
    assert tool_msg.name == "rag_search"
    assert "课件.md" in tool_msg.content  # 来源标注
    assert "0.91" in tool_msg.content  # 相似度分数
    assert "checkpointer 负责在超级步之间保存" in tool_msg.content  # 检索内容喂回
    assert messages[-1].content == "课件说：checkpointer 负责保存 State 快照（来源: 课件.md）。"


def test_rag_search_miss_signals_rejection():
    """检索无结果 → ToolMessage 明确说"没有找到"——这是拒答的触发条件。"""
    scripted = ScriptedChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"name": "rag_search", "args": {"query": "不存在的主题"}, "id": "call_1"}],
            ),
            AIMessage(content="知识库中没有相关内容。"),
        ]
    )
    graph = build_graph(scripted, search_fn=fake_search_miss)

    state = graph.invoke(
        {"messages": [HumanMessage(content="知识库里有没有讲量子力学的？")]},
        config={"configurable": {"thread_id": "t-rag-miss"}},
    )

    tool_msg = next(m for m in state["messages"] if isinstance(m, ToolMessage))
    assert "没有找到相关内容" in tool_msg.content
    assert state["messages"][-1].content == "知识库中没有相关内容。"


def test_build_graph_requires_search_fn_or_pool():
    """search_fn 和 pool 都不给 → 直接报错（而不是运行时才炸）。"""
    with pytest.raises(ValueError, match="search_fn 和 pool"):
        build_graph(ScriptedChatModel([AIMessage(content="hi")]))

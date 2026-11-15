"""后端唯一入口：FastAPI 应用。

角色定位：HTTP 服务员。它自己不懂 Agent 逻辑，只负责：
  1. 接住前端的 HTTP 请求（并处理跨域）
  2. 把 /agui 路径的请求交给 AG-UI 适配层，适配层再调用我们的 graph
  3. 提供 /health 健康检查、/threads 会话列表（砖 3）、/documents 文档上传（砖 4）

启动方式：uv run uvicorn app.main:app --port 8000

砖 3 的结构变化：记忆 graph 需要 Postgres 连接池和建表（异步操作），
所以 agent 改在 lifespan（应用生命周期钩子）里组装——
应用启动时建连接池 → 建表 → 组装 graph → 注册端点；应用关闭时归还连接。

砖 4 的结构变化：主力端点 /agui 换成 rag_agent（= 砖 3 记忆图 + 检索工具）；
新增 /documents 上传接口（文档 → 切分 → embedding → pgvector）。

砖 5 的结构变化：主力端点 /agui 换成 supervisor_agent（调度员指挥三个专家
子图），rag_agent 降级为历史端点 /agui-rag。

砖 6 的结构变化：新增 /agui-hitl 端点（人机协同：高危操作前 interrupt 暂停
等人审批）。主力端点 /agui 仍是砖 5 的 supervisor_agent，本砖作为独立对照保留。

砖 7 的结构变化：新增 /agui-engineering 端点（工程化：重试/工具错误隔离/日志/兜底，
见 brick_07_engineering.py）。它也是一块独立对照砖，主力 /agui 不变。本砖还补齐了
工程化外围（集成测试、evals、Docker 化），集中在 README/讲义说明。

砖 8 的结构变化：新增 /agui-genui 端点（Generative UI：结构化工具结果 → 前端天气卡片 +
前端表单 context → agent）。它是独立对照砖，主力 /agui 不变。本砖的图用带 `ag-ui` 键的
自定义 State 接收前端 context（见 brick_08_generative_ui.py）。
"""

from contextlib import asynccontextmanager
from typing import Annotated

# AG-UI 适配层：把 LangGraph 的输出翻译成前端能懂的标准事件流（SSE）
from ag_ui_langgraph import LangGraphAgent, add_langgraph_fastapi_endpoint
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.db import create_pool_and_checkpointer, list_threads_summary
from app.core.llm import get_llm
from app.core.rag import ensure_documents_table, ingest_document
from app.graphs.brick_00_echo import graph as echo_graph
from app.graphs.brick_01_minimal_agent import graph as chat_graph
from app.graphs.brick_02_tools import graph as tools_graph
from app.graphs.brick_04_rag import build_graph as build_rag_graph
from app.graphs.brick_05_supervisor import build_graph as build_supervisor_graph
from app.graphs.brick_06_human_in_the_loop import build_graph as build_hitl_graph
from app.graphs.brick_07_engineering import build_graph as build_engineering_graph
from app.graphs.brick_08_generative_ui import build_graph as build_genui_graph

settings = get_settings()  # 读取 .env 里的配置


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时准备"带记忆 + 带知识库的 graph"，关闭时释放连接。

    为什么需要 lifespan？AsyncPostgresSaver 要连数据库、建表（异步操作），
    必须等这些就绪后才能组装 graph——lifespan 是做这件事的标准位置。
    """
    pool, checkpointer = await create_pool_and_checkpointer()
    app.state.pool = pool  # 关闭时用；rag 检索和文档入库共用这个池子
    app.state.checkpointer = checkpointer  # /threads 端点读记忆时用

    # 砖 4：建知识库表（幂等）——documents 表 + HNSW 向量索引
    await ensure_documents_table(pool)

    # 主力图：砖 5 supervisor_agent = 调度员 + 三个专家子图（chat/tools/rag）。
    # checkpointer 注入父图——整棵多 Agent 树共用一份会话记忆；
    # 检索走 pgvector（search_fn 不传，build_graph 内部用 pool 组装默认实现）。
    rag_graph = build_rag_graph(get_llm(), checkpointer=checkpointer, pool=pool)
    rag_agent = LangGraphAgent(name="rag_agent", graph=rag_graph)
    add_langgraph_fastapi_endpoint(app, rag_agent, "/agui-rag")

    supervisor_graph = build_supervisor_graph(get_llm(), checkpointer=checkpointer, pool=pool)
    supervisor_agent = LangGraphAgent(name="supervisor_agent", graph=supervisor_graph)
    add_langgraph_fastapi_endpoint(app, supervisor_agent, "/agui")

    # 砖 6：人机协同（HITL）。高危操作前 interrupt 暂停，前端弹审批卡等人批准/拒绝。
    # 独立端点 /agui-hitl，不替换主力 /agui——作为对照学习用（前端切 agentId 体验）。
    #
    # 关键配置：LangGraphAgent 默认发 legacy 的 on_interrupt CustomEvent 且 RUN_FINISHED
    # 不带 outcome；为了前端 ApprovalCard 能用标准的 onRunFinishedEvent(outcome="interrupt")
    # 拿到中断列表，这里关掉 legacy 事件、打开结构化 outcome（ag-ui-langgraph 文档明确要求）。
    hitl_graph = build_hitl_graph(get_llm(), checkpointer=checkpointer)
    hitl_agent = LangGraphAgent(
        name="hitl_agent",
        graph=hitl_graph,
        enable_legacy_on_interrupt_event=False,  # 发标准 AG-UI interrupt 事件
        emit_interrupt_outcome=True,  # RUN_FINISHED 携带 outcome=interrupt
    )
    add_langgraph_fastapi_endpoint(app, hitl_agent, "/agui-hitl")

    # 砖 7：工程化（生产级 Agent 样板）。重试 + 工具错误隔离 + 日志 + 循环兜底，
    # 独立端点 /agui-engineering 对照用；主力 /agui 仍是砖 5 supervisor。
    engineering_graph = build_engineering_graph(get_llm(), checkpointer=checkpointer)
    engineering_agent = LangGraphAgent(name="engineering_agent", graph=engineering_graph)
    add_langgraph_fastapi_endpoint(app, engineering_agent, "/agui-engineering")

    # 砖 8：Generative UI（结构化工具结果 → 天气卡片 + 前端表单 context → agent）。
    # 独立端点 /agui-genui 对照用；主力 /agui 仍是砖 5 supervisor。
    # 三方同名约束：这里 name="genui_agent" = route.ts agents 键名 = 前端组件 agentId。
    genui_graph = build_genui_graph(get_llm(), checkpointer=checkpointer)
    genui_agent = LangGraphAgent(name="genui_agent", graph=genui_graph)
    add_langgraph_fastapi_endpoint(app, genui_agent, "/agui-genui")

    yield  # 应用运行中……

    await pool.close()  # 应用关闭：归还全部数据库连接


app = FastAPI(title="Agent Bricks", version="0.4.0", lifespan=lifespan)

# CORS：浏览器的安全机制。前端(localhost:3000)和后端(localhost:8000)端口不同，
# 浏览器会拦截跨端口请求，必须在这里明确放行前端来源。
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],  # 只允许前端地址访问
    allow_credentials=True,
    allow_methods=["*"],  # 允许所有 HTTP 方法
    allow_headers=["*"],  # 允许所有请求头
)

# ---- 把 graph 暴露成 AG-UI 端点 ----
# LangGraphAgent 给 graph 起个名字（前端用这个名字找到它），
# add_langgraph_fastapi_endpoint 把它挂到指定路径上。
#
# 历史端点全部保留（对照学习用），主端点 /agui 始终是最新一块砖：
#   /agui        ← 砖 5 supervisor_agent（多 Agent 调度，当前主力，lifespan 里注册）
#   /agui-rag    ← 砖 4 rag_agent（单 agent 记忆 + 检索，lifespan 里注册）
#   /agui-hitl   ← 砖 6 hitl_agent（人机协同：高危操作前暂停审批，lifespan 里注册）
#   /agui-tools  ← 砖 2 tools_agent（无持久记忆的工具循环）
#   /agui-chat   ← 砖 1 chat_agent（只会说话的最小 agent）
#   /agui-echo   ← 砖 0 echo_agent（哑巴回显）
tools_agent = LangGraphAgent(name="tools_agent", graph=tools_graph)
add_langgraph_fastapi_endpoint(app, tools_agent, "/agui-tools")

chat_agent = LangGraphAgent(name="chat_agent", graph=chat_graph)
add_langgraph_fastapi_endpoint(app, chat_agent, "/agui-chat")

echo_agent = LangGraphAgent(name="echo_agent", graph=echo_graph)
add_langgraph_fastapi_endpoint(app, echo_agent, "/agui-echo")


# ---- 砖 3 新增：会话列表 + 会话详情（前端热身） ----
# 前端"历史会话列表"和"当前 thread 消息数"都从这里读。
# 注意：读的是 checkpointer（Postgres 里的 State 快照）——重启后端数据仍在。


@app.get("/threads")
async def list_threads(request: Request) -> dict:
    """列出所有会话（thread）及各自的消息数，最新会话在前。"""
    summary = await list_threads_summary(request.app.state.checkpointer)
    return {"threads": summary}


@app.get("/threads/{thread_id}")
async def get_thread(thread_id: str, request: Request) -> dict:
    """查询单个会话的消息数（前端热身：页面上展示这个来自后端的字段）。"""
    checkpointer = request.app.state.checkpointer
    snapshot = await checkpointer.aget_tuple(
        {"configurable": {"thread_id": thread_id}}
    )
    if snapshot is None:
        raise HTTPException(status_code=404, detail=f"thread {thread_id} 不存在")
    messages = snapshot.checkpoint["channel_values"].get("messages", [])
    return {"thread_id": thread_id, "message_count": len(messages)}


# ---- 砖 4 新增：知识库文档管理 ----
# 上传 Markdown/TXT → 切分 → embedding → 存 pgvector（documents 表）。
# 上传和对话是两条独立链路：上传走普通 HTTP 接口，检索发生在对话的
# rag_search 工具里——agent 自己决定什么时候查库。


@app.post("/documents")
async def upload_document(
    request: Request, file: Annotated[UploadFile, File()]  # Annotated 写法：FastAPI 依赖注入的现代标准，不触发 B008
) -> dict:
    """上传文档进知识库（只收 .md/.markdown/.txt，单文件上限 1MB）。

    流程：读文件 → chunk_text 切分 → embedding 向量化 → 写 documents 表。
    返回 {"filename", "chunks"}（切了几块，给前端回显）。
    """
    filename = file.filename or "untitled"
    if not filename.lower().endswith((".md", ".markdown", ".txt")):
        raise HTTPException(status_code=415, detail="只支持 .md / .markdown / .txt 文件")

    raw = await file.read()
    if len(raw) > 1024 * 1024:
        raise HTTPException(status_code=413, detail="文件超过 1MB 上限")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise HTTPException(status_code=415, detail=f"文件不是 UTF-8 文本：{e}") from None
    if not text.strip():
        raise HTTPException(status_code=422, detail="文件内容为空")

    result = await ingest_document(request.app.state.pool, filename, text)
    return result


@app.get("/health")
def health() -> dict:
    """健康检查：部署时用来探活，也方便你确认服务起没起来。"""
    return {"status": "ok"}

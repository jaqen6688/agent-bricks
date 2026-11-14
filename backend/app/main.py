"""后端唯一入口：FastAPI 应用。

角色定位：HTTP 服务员。它自己不懂 Agent 逻辑，只负责：
  1. 接住前端的 HTTP 请求（并处理跨域）
  2. 把 /agui 路径的请求交给 AG-UI 适配层，适配层再调用我们的 graph
  3. 提供 /health 健康检查、/threads 会话列表（砖 3 新增）

启动方式：uv run uvicorn app.main:app --port 8000

砖 3 的结构变化：记忆 graph 需要 Postgres 连接池和建表（异步操作），
所以砖 3 的 agent 改在 lifespan（应用生命周期钩子）里组装——
应用启动时建连接池 → 建表 → 组装 graph → 注册端点；应用关闭时归还连接。
"""

from contextlib import asynccontextmanager

# AG-UI 适配层：把 LangGraph 的输出翻译成前端能懂的标准事件流（SSE）
from ag_ui_langgraph import LangGraphAgent, add_langgraph_fastapi_endpoint
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.db import create_pool_and_checkpointer, list_threads_summary
from app.core.llm import get_llm
from app.graphs.brick_00_echo import graph as echo_graph
from app.graphs.brick_01_minimal_agent import graph as chat_graph
from app.graphs.brick_02_tools import graph as tools_graph
from app.graphs.brick_03_memory import build_graph as build_memory_graph

settings = get_settings()  # 读取 .env 里的配置


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时准备"带记忆的 graph"，关闭时释放数据库连接。

    为什么砖 3 开始需要 lifespan？砖 2 的 InMemorySaver 是纯内存对象，
    随手 new 就行；砖 3 的 AsyncPostgresSaver 要连数据库、建表（都是异步
    操作），必须等这些就绪后才能组装 graph——lifespan 是做这件事的标准位置。
    """
    pool, checkpointer = await create_pool_and_checkpointer()
    app.state.pool = pool  # 关闭时用
    app.state.checkpointer = checkpointer  # /threads 端点读记忆时用

    # 砖 3 主力图：复用砖 2 的工具循环能力（本砖文件是复制砖 2 再改的），
    # 记忆存档器换成 AsyncPostgresSaver——重启不丢。
    memory_graph = build_memory_graph(get_llm(), checkpointer=checkpointer)
    memory_agent = LangGraphAgent(name="memory_agent", graph=memory_graph)
    add_langgraph_fastapi_endpoint(app, memory_agent, "/agui")

    yield  # 应用运行中……

    await pool.close()  # 应用关闭：归还全部数据库连接


app = FastAPI(title="Agent Bricks", version="0.2.0", lifespan=lifespan)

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
#   /agui        ← 砖 3 memory_agent（带 Postgres 记忆，当前主力，lifespan 里注册）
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


@app.get("/health")
def health() -> dict:
    """健康检查：部署时用来探活，也方便你确认服务起没起来。"""
    return {"status": "ok"}

"""后端唯一入口：FastAPI 应用。

角色定位：HTTP 服务员。它自己不懂 Agent 逻辑，只负责：
  1. 接住前端的 HTTP 请求（并处理跨域）
  2. 把 /agui 路径的请求交给 AG-UI 适配层，适配层再调用我们的 graph
  3. 提供 /health 健康检查

启动方式：uv run uvicorn app.main:app --port 8000
"""

# AG-UI 适配层：把 LangGraph 的输出翻译成前端能懂的标准事件流（SSE）
from ag_ui_langgraph import LangGraphAgent, add_langgraph_fastapi_endpoint
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.graphs.brick_00_echo import graph as echo_graph
from app.graphs.brick_01_minimal_agent import graph as chat_graph
from app.graphs.brick_02_tools import graph as tools_graph

settings = get_settings()  # 读取 .env 里的配置

app = FastAPI(title="Agent Bricks", version="0.1.0")

# CORS：浏览器的安全机制。前端(localhost:3000)和后端(localhost:8000)端口不同，
# 浏览器会拦截跨端口请求，必须在这里明确放行前端来源。
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],  # 只允许前端地址访问
    allow_credentials=True,
    allow_methods=["*"],  # 允许所有 HTTP 方法
    allow_headers=["*"],  # 允许所有请求头
)

# ---- 核心：把 graph 暴露成 AG-UI 端点 ----
# LangGraphAgent 给 graph 起个名字（前端用这个名字找到它），
# add_langgraph_fastapi_endpoint 把它挂到指定路径上。
# 之后前端发消息到该路径，适配层自动：解析请求 → 运行 graph → 流式吐出事件。
#
# 历史端点全部保留（对照学习用），主端点 /agui 始终是最新一块砖：
#   /agui       ← 砖 2 tools_agent（当前主力）
#   /agui-chat  ← 砖 1 chat_agent（只会说话的最小 agent）
#   /agui-echo  ← 砖 0 echo_agent（哑巴回显）
tools_agent = LangGraphAgent(name="tools_agent", graph=tools_graph)
add_langgraph_fastapi_endpoint(app, tools_agent, "/agui")

chat_agent = LangGraphAgent(name="chat_agent", graph=chat_graph)
add_langgraph_fastapi_endpoint(app, chat_agent, "/agui-chat")

echo_agent = LangGraphAgent(name="echo_agent", graph=echo_graph)
add_langgraph_fastapi_endpoint(app, echo_agent, "/agui-echo")


@app.get("/health")
def health() -> dict:
    """健康检查：部署时用来探活，也方便你确认服务起没起来。"""
    return {"status": "ok"}

# Agent Bricks 技术栈文档

> 项目定位：从 0 到 1、从 1 到 10，像砌砖一样逐块搭建一个 Agent。每块砖解决一个核心问题，后端基于 LangGraph。

## 1. 总体架构

```
┌─────────────────────────────┐
│  前端 Next.js + CopilotKit   │  聊天 UI / 流式渲染 / 工具调用可视化 / 审批 UI
└──────────────┬──────────────┘
               │  AG-UI 协议（SSE 事件流）
┌──────────────▼──────────────┐
│  FastAPI（统一入口）          │  /agui 路由挂 AG-UI 适配层 + 自有 API（鉴权、文件上传等）
└──────────────┬──────────────┘
               │
┌──────────────▼──────────────┐
│  LangGraph Agent            │  StateGraph 编排 / 工具调用 / 记忆 / RAG / 多 Agent
└──────────────┬──────────────┘
               │
┌──────────────▼──────────────┐
│  PostgreSQL 16 + pgvector   │  checkpoint/记忆 + 向量检索 + 业务数据
└─────────────────────────────┘
```

## 2. 技术选型

| 层 | 选型 | 说明 |
|---|---|---|
| 后端语言 | Python 3.12+ | |
| 包管理 | uv | |
| Agent 编排 | LangGraph | `StateGraph`、工具调用、checkpointer、interrupt |
| HTTP 服务 | FastAPI + uvicorn | 统一入口，AG-UI 端点挂载于此 |
| AG-UI 适配 | `ag-ui-langgraph[fastapi]`（后端）+ AG-UI 协议（前端） | 后端暴露标准事件流 |
| 前端 | Next.js + CopilotKit | React SDK，聊天组件、状态同步、Human-in-the-Loop UI |
| 数据库 | PostgreSQL 16 + pgvector（HNSW 索引） | 一库三用：记忆 / RAG 向量 / 业务数据 |
| 持久化 | `langgraph-checkpoint-postgres` + psycopg | 多轮会话、interrupt 恢复 |
| LLM 接入 | `langchain-openai`（OpenAI 兼容）+ `langchain-deepseek`（DeepSeek 专用） | 换厂商只改环境变量；模型名以 deepseek 开头自动走 ChatDeepSeek（见 `core/llm.py`，避免思考模型 reasoning_content 回传 400） |
| 基础设施 | Docker Compose | 本地一键起 Postgres |
| 调试追踪 | LangSmith | **砖 3 已接入**：纯环境变量开关（`.env` 的 LANGSMITH_* 三行），代码零改动；不填 KEY 完全不生效 |

### 2.1 LangChain 的使用边界

只使用 LangChain 的"内核"，不引入全家桶：

| 包 | 是否引入 | 用途 |
|---|---|---|
| `langgraph` | ✅ 核心 | Agent 编排 |
| `langchain-core` | ✅（LangGraph 间接依赖，自动安装） | `HumanMessage`/`AIMMessage`、`@tool`、模型抽象 |
| `langchain-openai` | ✅ | LLM 接入（OpenAI 兼容接口） |
| `langchain-deepseek` | ✅（砖 5 起） | DeepSeek 专用：思考模型 reasoning_content 多轮回传必须用 ChatDeepSeek |
| `langchain`（主包） | ❌ | 遗留 Chain、AgentExecutor 已被 LangGraph 取代，禁止混用 |
| `langchain-community` | ❌（用到再议） | 优先用轻量库替代（如 `pypdf`） |

### 2.2 数据库选型依据

- **为什么 Postgres 一库走全程**：checkpoint/记忆（`langgraph-checkpoint-postgres` 官方支持，含 thread 与 interrupt 恢复）、向量检索（pgvector，百万级以内 + HNSW 索引足够）、业务数据（普通 SQL），避免中途更换存储。
- **不选专用向量库**（Qdrant/Milvus/Chroma）：多一个组件多一分运维成本；等向量规模真正上千万再引入。
- 云托管备选：Supabase / Neon（免费层均自带 pgvector）。

## 3. 砖块路线

每块砖一个独立图文件（`backend/app/graphs/brick_XX_*.py`），可独立运行、可对照学习；共享基础设施放 `backend/app/core/`（config/llm/db/rag），老砖只读不复用。一块砖 = 一个 git 标签（`brick-00` ~ `brick-08`）。

| # | 砖 | 核心问题 | 关键知识点 |
|---|---|---|---|
| 0 | 项目骨架 | 前后端打通 | 目录结构、docker-compose、`.env`、FastAPI 挂载 AG-UI、CopilotKit 连通 |
| 1 | 最小 Agent | LLM 会跑 | `StateGraph`、节点、边、编译运行 |
| 2 | 工具调用 | Agent 能动手 | `@tool`、`ToolNode`、`tools_condition`、ReAct 循环 |
| 3 | 记忆 | 会话能续 | Postgres checkpointer、thread、多轮会话 |
| 4 | RAG | 知识可查 | 文档切分/embedding、pgvector 检索**工具**、拒答纪律（工具 vs 节点取舍见讲义） |
| 5 | 多 Agent | 分工协作 | supervisor + 3 专家子图、Command 路由、handoff CustomEvent 前端可视化（**砖 5 已砌**） |
| 6 | 人机协同 | 关键操作可控 | interrupt/resume、AG-UI 标准中断事件、前端审批卡（**砖 6 已砌**） |
| 7 | 工程化 | 能上线、可维护 | 节点重试/错误隔离/日志/兜底、集成测试、evals、Docker 一键起（**砖 7 已砌**） |
| 8 | 前端进阶 | 体验加分 | Generative UI（结构化工具结果→天气卡片）+ 表单 context 双向同步（**砖 8 已砌**） |

## 4. 依赖清单（后端）

```toml
[project]
requires-python = ">=3.12"
dependencies = [
    "langgraph>=0.4",
    "langchain-openai>=0.3",
    "langchain-deepseek>=1.1.1",
    "ag-ui-langgraph[fastapi]>=0.0.47",
    "langgraph-checkpoint-postgres>=3.2.1",
    "fastapi>=0.115",
    "uvicorn[standard]>=0.30",
    "psycopg[binary,pool]>=3.2",
    "pydantic-settings>=2.6",
    "python-dotenv>=1.0",
    "python-multipart>=0.0.33",  # 砖 4 文件上传
]

[dependency-groups]
dev = ["ruff>=0.8", "pytest>=8"]
```

> 实际依赖以 `backend/pyproject.toml` 为准，此表随版本更新同步。

## 5. 环境变量约定（`.env`）

```bash
# LLM（OpenAI 兼容接口，换厂商只改这三项）
LLM_API_KEY=sk-xxx
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini

# 数据库
DATABASE_URL=postgresql://agent:agent@localhost:5432/agent_bricks

# CORS
FRONTEND_ORIGIN=http://localhost:3000

# LangSmith 可观测性（砖 3 起，免费注册 smith.langchain.com 拿 KEY）
# 注意：langchain-core 认的是 LANGSMITH_ 前缀变量（不是旧的 LANGCHAIN_*）
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_pt_xxx
LANGSMITH_PROJECT=agent-bricks

# Embedding（砖 4 RAG；DeepSeek 无 embedding 接口，走阿里 DashScope 兼容模式）
EMBEDDING_API_KEY=
EMBEDDING_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
EMBEDDING_MODEL=text-embedding-v3
```

> 完整可用的变量模板见 `backend/.env.example`。示例里的 LLM_MODEL 是 OpenAI 兼容默认值；
> 项目实际使用 DeepSeek（`deepseek-flash`），换厂商只改 `LLM_*` 三行。

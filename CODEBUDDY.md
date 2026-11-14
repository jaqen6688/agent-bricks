# CODEBUDDY.md This file provides guidance to CodeBuddy when working with code in this repository.

这是一个"像砌砖一样学 Agent 开发"的教学项目：**一块砖 = 一节课 = 一个 git 标签**，每块砖可独立运行、可回看。当前已完成砖 0~2，砖 3~8 待砌（见 README 课程目录）。

## 常用命令

```bash
# 数据库（Postgres 16 + pgvector）
docker compose up -d

# 后端（先 cp backend/.env.example backend/.env 并填 LLM key）
cd backend && uv sync && uv run uvicorn app.main:app --port 8000

# 前端
cd frontend && npm install && npm run dev

# 重启后端（pkill + nohup + /health 探活）
./scripts/restart-backend.sh

# Lint（在 backend/ 下）
uv run ruff check app/
uv run ruff check --fix app/

# 测试（在 backend/ 下；跑单个用例加 ::路径::用例名）
uv run pytest
uv run pytest tests/test_brick_02_tools.py::test_calculator_basic -v

# AG-UI 事件流彩色演示（排障/录课核心工具，在 backend/ 下）
uv run python scripts/pretty_agui.py "现在几点？"
uv run python scripts/pretty_agui.py "你好" --url http://localhost:8000/agui-echo

# 回看某块砖
git show brick-02:backend/app/graphs/brick_02_tools.py
git diff brick-01 brick-02
git switch --detach brick-01   # 检出历史砖状态
```

验证后端是否活着：`curl -s http://localhost:8000/health` → `{"status":"ok"}`。

## 架构

### 分层与消息流（全链路）

```
CopilotSidebar (frontend/app/chat.tsx)
  → /api/copilotkit (route.ts: CopilotRuntime + agents 注册表)
  → AG-UI 协议（SSE 事件流）→ FastAPI (backend/app/main.py)
  → LangGraph graph (backend/app/graphs/brick_XX_*.py)
  → 事件流原路返回，前端逐字渲染
```

- **前端（约 158 行）**：`route.ts` 是 Runtime 层，agents 注册表里的键名必须与后端 `LangGraphAgent(name=...)` 三方一致（键名、后端 name、providers.tsx 的 agentId），改一处要同步三处。`providers.tsx` 的 agentId 决定前端当前对话的 agent。前端当前是"黑盒预热区"，砖 6/8 才深入。
- **main.py（约 57 行）**：纯 HTTP 层，不懂 Agent 逻辑。CORS 只放行 `.env` 的 `frontend_origin`。三个历史端点并存供对照：`/agui`（砖 2 tools_agent，主力）、`/agui-chat`（砖 1 chat_agent）、`/agui-echo`（砖 0 echo_agent）。
- **graphs/ 一砖一文件**：`brick_00_echo.py`（单节点直线）、`brick_01_minimal_agent.py`（节点调 LLM，`init_chat_model` 读 .env）、`brick_02_tools.py`（@tool 三件套 + ToolNode/tools_condition ReAct 循环，`build_graph(model)` 工厂抽出以便测试注入替身）。所有 graph 都带 `InMemorySaver`（砖 3 换 Postgres）。
- **config.py**：pydantic-settings + `@lru_cache`，密钥只进 `.env` 不进代码。
- **测试**：`backend/tests/`，用 ScriptedChatModel 测试替身（不花 token）；`conftest.py` 用 `sys.path.insert` 让 tests 能 import app 包。测试是砖 2 起的硬性要求。

### AG-UI 协议要点（排障必懂）

事件流类型：RUN_STARTED/FINISHED（FINISHED 带 usage token 统计）、TEXT_MESSAGE_*（分片≠token，按到达批次合并）、TOOL_CALL_START/ARGS/END/RESULT（砖 2）、STEP_*、STATE_SNAPSHOT/MESSAGES_SNAPSHOT、RAW（LangChain 原始回调透传，仅调试用，前端不消费）。协议层（ag-ui-langgraph 适配层）负责把 LangChain 事件翻译成 AG-UI 事件。

## 本项目硬性约定（必须遵守）

1. **收尾流程（每块砖必做五步）**：①验证（跑 pytest + ruff + 端到端 curl）→ ②写讲义 `docs/brick-XX-guide.md`（自学区在前、授课区垫底）→ ③代码补详细中文注释（文件头标角色与链路位置，小白可读）→ ④git 提交（格式 `brick-XX: 描述`；文档/修复用 `docs:` / `fix:` 前缀）→ ⑤打标签 `git tag brick-XX`。
2. **git add 必须带明确路径**（如 `git add docs/`），禁止无脑 `git add -A`——曾发生实验残留被误扫入库的事故。
3. **用词规范**：全项目统一"砖 / 砌砖"，禁用"积木"。
4. **老砖只能看，不能复用**：graphs/ 里旧砖代码不抽公共逻辑、不重构，保持每块砖独立完整（砖 0/1 无测试也是既定决策）。例外：基础设施（如未来砖 3 的公共 LLM 工厂）可以复用。
5. **标签历史**：brick-00/01 标签内含实验残留（建仓库前实验已做），以 main 分支最新代码为准；brick-02 起标签即干净版。
6. 砖 3 计划：Postgres checkpointer + LangSmith 可观测性 + 前端热身实验（细节见 docs/bricks-roadmap.md）。

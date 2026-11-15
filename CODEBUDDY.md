# CODEBUDDY.md This file provides guidance to CodeBuddy when working with code in this repository.

这是一个"像砌砖一样学 Agent 开发"的教学项目：**一块砖 = 一节课 = 一个 git 标签**，每块砖可独立运行、可回看。当前已完成砖 0~8（见 README 课程目录）。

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

- **前端**：`route.ts` 是 Runtime 层，agents 注册表里的键名必须与后端 `LangGraphAgent(name=...)` 三方一致（键名、后端 name、providers.tsx 的 agentId），改一处要同步三处。`providers.tsx` 的 agentId 决定前端当前对话的 agent（当前 main 默认 genui_agent，即砖 8；录其他课时按讲义提示切到对应 agent，如砖 5 主力 supervisor_agent）。砖 3 起 `providers.tsx` 持有受控 threadId，经 `ThreadStateProvider` 下发给 `thread-panel.tsx`（会话新建/切换/列表，数据来自后端 `/threads`）和 `chat.tsx`（`<CopilotSidebar threadId={...}>`）。砖 6/8 才深入前端。
- **main.py（约 160 行）**：HTTP 层 + lifespan（应用生命周期：启动时建 Postgres 连接池、建 checkpointer 表、建 documents 知识库表、组装 supervisor graph；关闭时归还连接）。CORS 只放行 `.env` 的 `frontend_origin`。五个历史端点并存供对照：`/agui`（砖 5 supervisor_agent，主力，lifespan 里注册）、`/agui-rag`（砖 4）、`/agui-tools`（砖 2）、`/agui-chat`（砖 1）、`/agui-echo`（砖 0）。另有 `GET /threads`、`GET /threads/{id}` 会话查询（读 checkpointer）和 `POST /documents` 知识库上传（砖 4，.md/.txt，1MB 上限，需 python-multipart）。
- **graphs/ 一砖一文件**：`brick_00_echo.py`（单节点直线）、`brick_01_minimal_agent.py`（节点调 LLM，`init_chat_model` 读 .env）、`brick_02_tools.py`（@tool 三件套 + ToolNode/tools_condition ReAct 循环，`build_graph(model)` 工厂抽出以便测试注入替身）、`brick_03_memory.py`（复制砖 2 改造，checkpointer 参数注入）、`brick_04_rag.py`（复制砖 3 + `rag_search` 检索工具 + 拒答系统提示词）、`brick_05_supervisor.py`（复制砖 4 能力件 + supervisor Command 路由 + 三个专家子图工厂（`_build_react_expert`/`_build_chat_expert`）+ `handoff_count` 防死循环（State 计数 + 超限强制 chat 专家收尾）+ `dispatch_custom_event("handoff")` 推前端；supervisor 决策 LLM 调用必须带 `metadata={"emit-messages": False}` 防决策 JSON 泄漏进对话流）。砖 0~4 的老砖不动。
- **core/ 基础设施**（砖 3 起）：`config.py`（pydantic-settings + `@lru_cache` + `load_dotenv()`——后者必须保留，LangSmith 等 SDK 读进程环境变量而非 pydantic Settings；含 EMBEDDING_* 三项）、`llm.py`（公共 LLM 工厂 `get_llm()`；**模型名 deepseek 开头必须走 langchain-deepseek**——ChatOpenAI 不保留 reasoning_content，思考模型多轮回传直接 400）、`db.py`（AsyncConnectionPool + AsyncPostgresSaver + 会话扫描 + 表注释）、`rag.py`（砖 4：切分/embedding/入库/检索四件套 + documents 表 HNSW 索引；`check_embedding_ctx_length=False` 对接 DashScope 必须保留）。
- **测试**：`backend/tests/`，用 ScriptedChatModel 测试替身（不花 token）；`conftest.py` 用 `sys.path.insert` 让 tests 能 import app 包。测试是砖 2 起的硬性要求（砖 2 工具循环 5 例 + 砖 3 记忆机制 4 例 + 砖 4 RAG 5 例 + 砖 5 supervisor 6 例 + 砖 6 HITL 4 例 + 砖 7 工程化 4 例 + 砖 8 GenUI 5 例 + 集成测试 2 例，共 35 例）。
- **可观测性**：LangSmith 已接入（`.env` 的 LANGSMITH_* 三行，代码零改动）。验证 trace 是否上云用 langsmith SDK：`Client().list_runs(project_name="agent-bricks")`。

### AG-UI 协议要点（排障必懂）

事件流类型：RUN_STARTED/FINISHED（FINISHED 带 usage token 统计）、TEXT_MESSAGE_*（分片≠token，按到达批次合并）、TOOL_CALL_START/ARGS/END/RESULT（砖 2）、STEP_*、STATE_SNAPSHOT/MESSAGES_SNAPSHOT、RAW（LangChain 原始回调透传，仅调试用，前端不消费）。协议层（ag-ui-langgraph 适配层）负责把 LangChain 事件翻译成 AG-UI 事件。

## 本项目硬性约定（必须遵守）

1. **收尾流程（每块砖必做六步）**：①验证（跑 pytest + ruff + 端到端 curl）→ ②写讲义 `docs/brick-XX-guide.md`（**只含自学区**：解决问题→心智地图→逐文件导读→动手实验→FAQ→踩坑→自查，不含授课内容）→ ③写教案 `docs/brick-XX-teaching-plan.md`（讲师专用：教案头/重难点/课前准备/逐段脚本 5 要素/板书/演示脚本/作业/录后回写）→ ④代码补详细中文注释（文件头标角色与链路位置，小白可读）→ ⑤git 提交（格式 `brick-XX: 描述`；文档/修复用 `docs:` / `fix:` 前缀）→ ⑥打标签 `git tag brick-XX`。讲义与教案职责严格分离：讲义纯自学、教案纯执讲，勿在讲义里写授课区。样板见 `docs/brick-08-teaching-plan.md`。
2. **git add 必须带明确路径**（如 `git add docs/`），禁止无脑 `git add -A`——曾发生实验残留被误扫入库的事故。
3. **用词规范**：全项目统一"砖 / 砌砖"，禁用"积木"。
4. **老砖只能看，不能复用**：graphs/ 里旧砖代码不抽公共逻辑、不重构，保持每块砖独立完整（砖 0/1 无测试也是既定决策）。例外：基础设施（砖 3 已落地公共 LLM 工厂 `core/llm.py`，后续砖直接复用）可以复用。
5. **标签历史**：brick-00/01 标签内含实验残留（建仓库前实验已做），以 main 分支最新代码为准；brick-02 起标签即干净版。
6. 砖 8 已完成（Generative UI：brick_08_generative_ui.py 的结构化天气工具 + 带 `ag-ui` 键的自定义 State + context 解析/回写；前端 weather-card.tsx 用 `useRenderTool` 渲染天气卡片、weather-prefs.tsx 用 `useAgentContext` 传表单 + 订阅 STATE_SNAPSHOT 回显；`/agui-genui` 端点 + route.ts `genui_agent`；35 测试全绿）。v2 无 useCoAgent，共享 state 靠 useAgentContext + onStateSnapshotEvent。注意 context 条目是 Pydantic Context 对象（属性访问）不是 dict，`_parse_prefs` 两者兼容。路线图到砖 8 已收官，暂无砖 9 规划。

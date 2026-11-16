# Agent Bricks 砖块路线规划

> 每块砖 = 一个可独立运行的最小项目。原则：先跑通再深入，每块砖复用前面的产出，验收标准全部是"能跑、能看到"。

## 目录约定

```
agent-bricks/
├── docs/                  # 技术栈、路线文档
├── backend/               # 后端（砖 0 起就统一入口）
│   ├── pyproject.toml     # uv 管理
│   ├── .env               # 环境变量（LLM/DB/LangSmith 等，不入 git）
│   ├── app/
│   │   ├── main.py        # FastAPI 入口：所有端点都在这（AG-UI + /health 等自有 API）
│   │   ├── core/          # 基础设施：config/llm/db/rag（砖 3 起）
│   │   └── graphs/        # 一砖一文件：brick_00_echo.py / brick_01_minimal_agent.py / ...
│   └── tests/
├── frontend/              # Next.js + CopilotKit（砖 0 创建，持续演进）
└── docker-compose.yml     # Postgres 起步
```

---

## 砖 0：项目骨架（前后端打通）

**目标**：一个能跑的空壳——前端聊天框发出消息，后端原样回显（还不接 LLM）。

**内容**：
- 初始化 `backend/`（uv + FastAPI + ruff）与 `frontend/`（Next.js + CopilotKit）
- Docker Compose 起 PostgreSQL 16 + pgvector（初始化脚本建库 + 启用扩展）
- FastAPI 挂载 AG-UI 适配层，接一个"echo graph"（单节点，返回固定文本）
- CopilotKit 连通 AG-UI 端点，消息流式显示

**知识点**：AG-UI 事件流结构、FastAPI 挂载方式、CopilotKit Runtime 接线。

**验收**：浏览器打开前端 → 发消息 → 看到流式回显；`docker compose ps` 中 Postgres 健康。

---

## 砖 1：最小 Agent

**目标**：理解 LangGraph 三件套：State、节点、边。接通真实 LLM。

**内容**：
- 定义 `MessagesState`，接 `init_chat_model`（OpenAI 兼容接口）
- 单节点 graph：收消息 → LLM → 回消息
- 学习编译（`compile`）、调用（`invoke` / `stream`）、流式事件
- 替换砖 0 的 echo graph

**知识点**：StateGraph 数据流、reducer（`add_messages`）、`stream_mode` 差异、AG-UI 消息事件如何由 graph 流生成。

**验收**：前端提问 → LLM 真实回答；终端能 `uv run` 独立跑通同一 graph。

---

## 砖 2：工具调用（ReAct）

**目标**：Agent 能"动手"——调用工具并把结果喂回 LLM 循环。

**内容**：
- `@tool` 定义 2~3 个工具（如：时间查询、计算器、模拟天气）
- `ToolNode` + `tools_condition` 组成标准 ReAct 循环
- 前端展示工具调用过程（CopilotKit 的工具事件渲染）
- **从本砖起每砖带测试**：用 `FakeChatModel` 替身单测 graph（不依赖网络），工具调用循环至少 1 个测试用例

**知识点**：工具绑定、多轮 tool→LLM 循环终止条件、AG-UI 的工具事件（TOOL_CALL_START/ARGS/END）、测试替身（FakeChatModel）。

**验收**：问"北京现在几点+3小时是几点"→ 前端能看到工具被调用两次并给出正确答案；`uv run pytest` 通过。

---

## 砖 3：记忆（持久化）

**目标**：重启服务后对话还能续上。

**内容**：
- 接入 `langgraph-checkpoint-postgres`（AsyncPostgresSaver）
- thread 概念：每个会话一个 thread_id，前端传给后端
- 前端支持新建/切换/历史会话列表
- **可观测性提前接入**：LangSmith 接入（配置已在 `.env` 约定中），能看每轮对话的完整执行 trace——从本砖起调试先看 trace 再猜
- （前端热身，30 分钟）：在页面上显示一个来自后端的字段（如当前 thread 的消息数），为砖 6 的审批 UI 铺垫，避免前端代码一次性憋到砖 6
- （进阶）`InMemoryStore` 跨 thread 的长期记忆

**知识点**：checkpointer 原理、thread vs store、state 快照恢复、LangSmith trace。

**验收**：聊几轮 → 重启后端 → 刷新页面选回原 thread → 上下文仍在；LangSmith 里能看到本次会话的 trace。

---

## 砖 4：RAG（pgvector 检索）

**目标**：Agent 能基于自有知识库回答。

**内容**：
- 文档管道：加载（PDF/Markdown）→ 切分 → embedding → 写入 pgvector
- 检索节点：作为 graph 中的一个节点（retrieve → generate），或注册为工具（二选一，对比学习）
- FastAPI 上传文档接口
- 前端展示"引用来源"

**知识点**：chunking 策略、HNSW 索引、相似度检索、RAG 挂在节点 vs 挂在工具的取舍。

**验收**：上传一篇文档 → 提问其中内容 → 回答附引用；问文档外内容不胡编。

---

## 砖 5：多 Agent 协作（supervisor）

**目标**：拆分职责，多个专家 agent 由一个 supervisor 调度。

**内容**：
- 2~3 个子 agent（如：问答专家、工具专家、RAG 专家）各为一棵子图
- supervisor 节点：决定路由给谁、何时结束
- 子图间共享 State 的设计（消息合并策略）
- 前端展示当前在哪个 agent 手里

**知识点**：subgraph、Command 路由、handoff 模式、状态隔离与传递。

**验收**：一个混合问题（先查资料再计算）→ 前端显示两次 handoff，最终答案正确。

---

## 砖 6：人机协同（Human-in-the-Loop）

**目标**：关键操作前暂停，等人批准。

**内容**：
- 高危工具（如"删除数据"模拟工具）加 `interrupt`
- AG-UI interrupt 事件 → CopilotKit 渲染审批卡片 → 用户点批准/拒绝 → `Command(resume=...)` 恢复
- 结构化输出（`with_structured_output`）用于生成审批表单数据

**知识点**：interrupt/resume 机制、checkpointer 与 interrupt 的配合（依赖砖 3）、前端审批流。

**验收**：让 agent 执行高危操作 → 前端弹出审批卡 → 批准后继续执行，拒绝则 agent 换方案。

---

## 砖 7：工程化

**目标**：从"能跑"到"能维护、能上线"。

**内容**：
- pytest 扩展：API 集成测试（FastAPI TestClient）；graph 单测在砖 2 起已积累，这里补齐覆盖
- LangSmith 进阶：trace 分析、评估（evals）
- 错误处理与重试（节点级 retry policy）
- Docker 化 backend + frontend，compose 一键全起
- 生产部署要点（多 worker、SSE 反代配置）

**知识点**：集成测试、评估（evals）、retry/fallback、容器化。

**验收**：`docker compose up` 一条命令全栈起；CI 跑通全部测试。

---

## 砖 8：前端进阶（Generative UI）

**目标**：Agent 不只回文字，还能"生成界面"。

**内容**：
- 自定义工具渲染：工具结果映射为 React 组件（如天气卡片、图表）
- Agent 与页面状态双向同步（CopilotKit v2：`useAgentContext` 写 + `onStateSnapshotEvent` 读；v1 的 `useCoAgent` 已废弃）
- 共享 state：前端表单作为 agent 的输入源

**知识点**：AG-UI STATE 事件、generative UI 模式、受控组件。

**验收**：问天气 → 前端内联渲染天气卡片；用户在页面改参数 → agent 感知并使用。

---

## 建议节奏

- 每块砖 1~2 个学习单元，砖 0~2 是地基（打好后端心智模型），砖 3~4 是标配能力，砖 5~8 按兴趣顺序可调。
- 每块砖完成后在 `docs/` 补一篇简短笔记（踩坑记录），积少成多。

---

## 每块砖的收尾流程（硬性要求，每砖必做）

砌完一块砖后，必须依次完成以下六步，缺一不可：

1. **验证可运行**：按该砖的"验收"标准实测通过（能跑、能看到，不接受"应该没问题"）；自砖 2 起，`uv run pytest` 必须通过
2. **写讲义** `docs/brick-XX-guide.md`，**只含自学区**（解决问题→心智地图→消息流向→逐文件分级导读→动手实验→FAQ→踩坑记录→自查清单）。讲义服务自学者，不写任何授课内容。
3. **写教案** `docs/brick-XX-teaching-plan.md`，讲师专用（导演分镜）：教案头/重难点地图/课前准备/**逐段脚本**（每段含口播要点+屏幕板书动作+互动提问+预判卡点+过渡语）/板书设计/演示脚本/作业预告/录后回写。**讲义与教案职责严格分离**，勿在讲义里塞授课区（历史上两者混在一份，已拆分）。样板见 `docs/brick-08-teaching-plan.md`。
4. **补充中文注释**：本砖新增/修改的每个文件，文件头部标注角色与链路位置，核心逻辑逐行讲解，保持小白可读
5. **git 提交**：提交信息格式 `brick-XX: 一句话描述`（文档修正等小改动用 `docs:` / `fix:` 前缀）；**git add 必须带明确路径**（如 `git add docs/`），禁止无脑 `git add -A`——曾发生实验残留被 docs 提交误扫入库的事故
6. **打 git 标签**：`git tag brick-XX`，让 `git show brick-XX:...`、`git diff brick-XX brick-YY` 等回看命令始终可用。注意：brick-00/01 的标签内含实验残留（建仓库前实验已做，初始化提交捕获了实验后的工作区），以 main 分支最新代码为准；brick-02 起标签即干净版

> 用词规范：全项目统一说"砖 / 砌砖"，不使用"积木"。
> 复用原则：**老砖只能看，不能复用**——新砖需要旧能力时复制一份再改，不 import 旧砖的图（新旧图假设可能不同，避免隐蔽 bug）。

# 砖 7 教案：工程化（从"能跑"到"能上线"）

> 讲师专用教案（导演分镜），指导你照着把第 8 课讲下来。
> 自学版在 [brick-07-guide.md](brick-07-guide.md)。用词约定：全项目统一"砖/砌砖"。

---

## 1. 教案头

| 项 | 内容 |
|---|---|
| 课程序号 | 第 8 课（砖 7） |
| 主题 | 工程化——重试/错误隔离/日志/兜底 + 测试金字塔 + Docker 一键起 |
| 时长 | 40 分钟（1 节） |
| 前置 | 砖 2（工具）、砖 3（checkpointer）、砖 5（多 Agent） |
| 核心道具 | `/agui-engineering` 端点（对照用，主力 `/agui` 仍是砖 5 supervisor） |

**教学目标**（录完课，学员应能）：

1. 说得出工程化四件套各解决什么（重试/隔离/日志/兜底）。
2. 解释为什么 conditional_edges 的 key 要用 `END` 常量而非字符串 `"end"`；RetryPolicy 挂在哪。
3. 说出测试金字塔三层（图单测/集成测试/evals）各测什么、集成测试为什么可能 skip。
4. 说出 Docker 里前端怎么找到后端（服务名 + AGENT_BACKEND_URL）。

---

## 2. 重难点地图

| 类型 | 内容 | 来源 |
|---|---|---|
| **教学重点** | 工程化四件套；测试金字塔；Docker compose 一键全栈；赛车安全带类比 | 讲义第 2、3、4、6 节 |
| **教学难点** | 测试三层边界（不崩 vs 质量）；生产部署要点（SSE 反代、多 worker） | 讲义第 5、7 节 |
| **易错点** | ① `KeyError: '__end__'`；② RetryPolicy 导入位置；③ 工具自己吞异常绕过隔离；④ Docker 内 localhost 不互通 | 讲义踩坑①②⑥ |

**讲法策略**：踩坑①（conditional_edges 的 `__end__`）是最好教的"默认陷阱"——**先演示 `KeyError: '__end__'`，再改成 `END` 常量见证通过**。Docker 一键起是收尾亮点，务必提前验证 compose 可用。

---

## 3. 课前准备（讲师自查，录课前跑通）

- [ ] `uv run pytest` 全绿（30 例，含砖 7 新增 6 例）
- [ ] `uv run python scripts/evaluate.py` 离线 2/2 通过
- [ ] 改 `max_attempts=1` 跑重试测试看它变红，再改回
- [ ] `docker compose up -d` 后浏览器开 localhost:3000 能聊天（**这条务必实测**）
- [ ] Dockerfile 两段式 + compose 服务名衔接可展示
- [ ] 白板就绪（四件套表 + 测试金字塔 + 三服务图）

---

## 4. 教学流程（逐段脚本·核心）

> 5 要素：**口播** / **动作** / **提问** / **卡点** / **过渡**。

#### 4.1 开场 + 赛车类比（0-4min）

- **口播**："功能跑通 ≠ 能上线。功能代码像一辆能跑的赛车；工程化是安全带、气囊、黑匣子、拖车——平时没感觉，出事时决定你能不能活着到终点、事后能不能复盘。"
- **动作**：白板画四件套表（板书设计见第 5 节）。
- **提问**："工程化解决什么？"预期答：稳定性 + 可观测 + 可维护。
- **卡点**：无。
- **过渡**："四件套逐一带代码。"

#### 4.2 工程化四件套走读（4-12min）★

- **口播**："重试、隔离、日志、兜底——每件解决一个具体的痛。"
- **动作**（编辑器为主）：
  1. **① 节点级重试**：`RetryPolicy` on `add_node`（**踩坑②**：`from langgraph.types import RetryPolicy`，不是 `langgraph.graph`；`retry_on` 传异常元组，`max_attempts` 含首次）。
  2. **② 工具错误隔离**：`ToolNode(handle_tool_errors="⚠️...{error}")`——单工具崩≠整图炸（**踩坑③**：工具自己 try/except 吞异常就不触发这层）。
  3. **③ 结构化日志**：每节点进出/耗时打点，生产排障靠它。
  4. **④ 循环兜底**：`_should_continue` 数 ToolMessage 数量，超 `MAX_TOOL_ROUNDS`（默认 5）强制收尾。
- **提问**："重试和兜底区别？"预期答：重试解决瞬时失败，兜底解决逻辑死循环——"两者都配才稳。"
- **卡点（踩坑④）**：`@tool` 必须带 docstring，否则 `ValueError: Function must have a docstring`。
- **过渡**："代码好了，怎么证明它不崩、质量够？测试金字塔。"

#### 4.3 测试金字塔（12-19min）★

- **口播**："三层：图单测（替身，零 token）→ 集成测试（TestClient 打真实 API）→ evals（评估质量）。"
- **动作**（白板 + 编辑器）：
  1. **图单测**：本砖新增 4 例（正常循环/工具错误隔离/重试生效/循环兜底）。
  2. **集成测试**（`tests/test_integration.py`）：`TestClient` 触发完整 lifespan（连 Postgres、建表、装配全部 graph），验证 `/health`、`/threads`（**踩坑⑤**：无库 `pytest.skip` 兜底）。
  3. **evals**（`scripts/evaluate.py`）：用例→跑→评分→报告；离线版零 token，LangSmith 版是模板。
- **提问**："evals 和单测区别？"预期答：单测测"不崩"，evals 评估"质量"。
- **卡点（踩坑①，最好教的一幕）**：conditional_edges 映射 key 必须匹配路由返回值——`tools_condition` 内部返回 `"__end__"` 内部字符串。先演示 `{"tools":"tools","end":END}` 报 `KeyError: '__end__'`，再改成 `_should_continue` 归一成 `END` 常量、映射 `{"tools":"tools", END: END}` 见证通过。
- **过渡**："测试过了，怎么部署？Docker 一键起。"

#### 4.4 Docker 化（19-27min）

- **口播**："之前 compose 只有 Postgres。本砖补齐 backend + frontend，`docker compose up -d` 一条命令起全套。"
- **动作**（编辑器 + 演示）：
  1. 三服务图：postgres（pgvector）/ backend（8000）/ frontend（3000）。
  2. **服务名衔接（踩坑⑥）**：前端容器内 `localhost:8000` 指自己——用服务名 `backend:8000`（经 `AGENT_BACKEND_URL` 注入，route.ts 已读）；后端 `DATABASE_URL` 指向 `postgres:5432`。
  3. **两段式 Dockerfile（踩坑⑦）**：先 COPY 依赖清单装包、再 COPY 源码，命中缓存层——"实测 `docker compose build backend` 2.3s（依赖层已缓存）"。
- **提问**："Docker 里前端怎么找到后端？"预期答：服务名 `backend:8000` + AGENT_BACKEND_URL，不是 localhost。
- **卡点**：容器名迷惑——`docker ps` 看到健康容器可能属于别的项目，用 `cd 项目根 && docker compose ps`。
- **过渡**："能起了，生产部署还有几个要点。"

#### 4.5 生产部署要点 + 实测（27-38min）

- **口播**："三个要点：SSE 反代、多 worker、重试 vs 兜底。"
- **动作**（白板 + 终端）：
  1. **SSE 反代**：Nginx 必须 `proxy_buffering off; proxy_read_timeout 3600s;`，否则流式被缓冲、前端卡住。
  2. **多 worker**：`uvicorn --workers N` 没问题因为状态在 checkpointer（Postgres）；用 InMemorySaver 就不能多进程。
  3. **实测**：pytest 全绿 → evaluate.py → `docker compose up -d` 浏览器能聊天。
- **提问**："为什么多 worker 需要 Postgres checkpointer？"预期答：状态不在进程内存，多进程才能共享。
- **卡点**：Docker compose 若命令超时/限流，讲义把它留作动手实验——要诚实说明"镜像能 build + compose 语法 OK"，不假装全栈实测过。
- **过渡**："八块砖串起来，收尾。"

#### 4.6 收尾串讲（38-40min）

- **口播**："砖 0 echo→砖 1 接 LLM→砖 2 工具→砖 3 记忆→砖 4 RAG→砖 5 多 Agent→砖 6 审批→砖 7 能上线。从玩具到生产级 Agent，齐了。"
- **动作**：切 README 课程目录，展示完整 9 行表格。
- **卡点**：无。
- **过渡**："作业 + 下一课砖 8 前端进阶（Generative UI），体验提升。"

---

## 5. 板书设计

```
工程化四件套：
  ① 节点重试 RetryPolicy(add_node)      —— 瞬时抖动
  ② 工具隔离 ToolNode(handle_tool_errors) —— 单工具崩≠整图炸
  ③ 结构化日志 logging                   —— 可观测
  ④ 循环兜底 _should_continue 计数        —— 逻辑死循环

测试金字塔：
     /\   evals（质量）
    /  \  集成测试（TestClient + lifespan，无库 skip）
   /----\ 图单测（替身，零 token）

Docker 三服务：postgres(5432) ← backend(8000) ← frontend(3000)
  衔接：前端用服务名 backend:8000（AGENT_BACKEND_URL），别用 localhost
生产三要点：SSE 反代 proxy_buffering off / 多 worker 靠 Postgres / 重试+兜底都配
```

---

## 6. 演示脚本（录课前跑通，按序执行）

| # | 命令 / 操作 | 预期输出 | 讲评要点 |
|---|---|---|---|
| 1 | `KeyError: '__end__'` 现场 | 报错 | 最好教的默认陷阱 |
| 2 | 改 `END` 常量 | pytest 通过 | 见证修复 |
| 3 | `max_attempts=1` 跑重试测试 | 变红，改回变绿 | 重试生效证明 |
| 4 | `uv run pytest` | 全绿（30 例） | 测试金字塔底层 |
| 5 | `uv run python scripts/evaluate.py` | 离线 2/2 | evals 骨架 |
| 6 | `docker compose up -d` + 浏览器 localhost:3000 | 能聊天 | 一键全栈亮点 |

**排障清单**：① `KeyError: '__end__'` → 映射用 `END` 常量；② RetryPolicy import 报错 → `langgraph.types`；③ 容器 frontend 连不上 backend → 服务名 + AGENT_BACKEND_URL；④ 集成测试 skip → Postgres 没起（正常兜底）。

---

## 7. 作业与预告

- **作业**：讲义实验 1-5（看重试 / 看隔离 / 集成测试 / 跑 eval / 一键起），自查清单全勾。
- **思考题**：工程化四件套各解决什么？Docker 里前端怎么找到后端？evals 和单测的区别？
- **预告**：砖 8 前端进阶 Generative UI——工具结果内联渲染天气卡片 + 表单 context 双向同步，体验提升而非工程底线。

---

## 8. 录后回写（录完如实填写）

- **实际耗时**：____ 分钟（计划 40）
- **最容易卡住的一点**：____（候选：`__end__` 陷阱 / 服务名衔接 / 测试三层边界 / SSE 反代）
- **演示翻车或临时发挥**：____（如 Docker 命令超时、compose 实测状况）
- **下次改进**：____

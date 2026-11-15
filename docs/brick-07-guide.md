"""砖 7：工程化——从"能跑"到"能上线"。

> 自学区在前（自学者按顺序读），授课区垫底在文末（录课用，自学可跳过）。

## 1. 一句话导读

砖 0~6 都在解决"功能"：能对话、能调工具、能记忆、能多人协作、能让人拍板。但真上线
还会遇到另一类问题：LLM 接口偶发超时、某个工具半夜崩了、模型抽风死循环烧钱、出事了
一脸懵不知道哪步慢。砖 7 就是把"能跑的 Agent"升级成"能上线的 Agent"——补四样工程化
基本功：重试、错误隔离、日志、以及一键容器化。

## 2. 心智模型：给赛车装安全带

功能代码像一辆能跑的赛车；工程化是安全带、气囊、黑匣子、拖车——平时没感觉，出事时
决定你能不能活着到终点、以及事后是能复盘还是两眼一抹黑。

## 3. 工程化四件套（本砖逐一带代码）

| 件套 | 解决什么 | 落点 |
|---|---|---|
| ① 节点级重试 | LLM/工具瞬时抖动（限流、超时）自动重试，不毁整次对话 | `RetryPolicy` on `add_node` |
| ② 工具错误隔离 | 单个工具崩了≠整图炸，错误变成一条 ToolMessage 给 LLM | `ToolNode(handle_tool_errors=...)` |
| ③ 结构化日志 | 每节点进出/耗时打点，生产排障靠它 | `logging` |
| ④ 循环兜底 | 工具循环次数封顶，防模型抽风死循环烧钱 | `_should_continue` 计数 |

## 4. 图结构（一张图看懂 engineering graph）

```
START → agent（带 RetryPolicy，挂 LLM）
          ├─ 想调工具 → tools 节点（错误隔离）→ 回 agent
          └─ 不想调/兜底触顶 → END
route 处数 ToolMessage 数量：超 MAX_TOOL_ROUNDS（默认 5）强制收尾
```

注册的独立端点：**`/agui-engineering`**（对照用，主力 `/agui` 仍是砖 5 supervisor）。

## 5. 测试金字塔（本砖补齐"集成测试"这条线）

```
        /\   evals（评估质量，砖 7 scripts/evaluate.py）
       /  \  集成测试（TestClient 打真实 API：health/threads）
      /----\ 图单测（ScriptedChatModel 替身，零 token，砖 2 起积累）
```

- **图单测**：仍用替身模型，零 token。本砖新增 4 例：正常循环、工具错误隔离、重试生效、循环兜底。
- **集成测试**（`tests/test_integration.py`）：用 FastAPI `TestClient` 触发完整 `lifespan`
  （连 Postgres、建表、装配全部 graph），验证 `/health`、`/threads` 真能响应。
  Postgres 不可用时自动 `pytest.skip`（不阻塞其余单测）。
- **evals**（`scripts/evaluate.py`）：用"用例→跑→评分→报告"骨架演示自动评估；离线版零
  token，LangSmith 版是模板（需 `LANGSMITH_API_KEY`）。

## 6. Docker 化（一键全栈）

之前 `docker-compose.yml` 只有 Postgres。本砖补齐 `backend` + `frontend` 两个服务，
`docker compose up -d` 一条命令起全套：

```
postgres  (pgvector，记忆/知识库底库)
backend   (FastAPI /agui*，8000)
frontend  (Next.js + CopilotKit，3000)
```

关键衔接点（踩坑过的）：
- 前端容器内访问后端用**服务名** `http://backend:8000/agui`（通过 `AGENT_BACKEND_URL`
  环境变量传入，route.ts 已读该变量），不再是 `localhost`（`localhost` 在容器里指自己）。
- 后端容器内 `DATABASE_URL` 指向 `postgres:5432` 服务名，由 compose `environment` 覆盖
  `.env` 里的 `localhost` 写法。
- 两个 `Dockerfile` 都用"先拷依赖清单装包、再拷源码"的两段式，命中缓存层省构建时间。

## 7. 生产部署要点

- **SSE 反代**：AG-UI 走 SSE 长连接，Nginx 必须开 `proxy_buffering off; proxy_read_timeout 3600s;`
  否则流式被缓冲、前端卡住。
- **多 worker**：`uvicorn --workers N` 没问题，因为状态在 checkpointer（Postgres）里，不在
  进程内存；但若用内存级 `InMemorySaver` 就不能多进程。
- **重试 vs 兜底**：重试解决"瞬时"失败，兜底（④）解决"逻辑"死循环——两者都配才稳。

## 8. 逐文件导读（分级）

| 级别 | 文件 | 干什么 |
|---|---|---|
| ★★★ 必读 | `graphs/brick_07_engineering.py` | 工程化四件套的代码落点（retry/隔离/日志/兜底） |
| ★★ 建议 | `tests/test_integration.py` | FastAPI TestClient 集成测试写法 |
| ★★ 建议 | `docker-compose.yml` + 两个 `Dockerfile` | 一键全栈起 |
| ★ 了解 | `scripts/evaluate.py` | evals 骨架（离线 + LangSmith 模板） |
| ★ 了解 | `tests/test_brick_07_engineering.py` | 四件套对应的零 token 单测 |

## 9. 动手实验

1. **看重试**：把 `RetryPolicy(max_attempts=3)` 调成 1，跑 `pytest tests/test_brick_07_engineering.py::test_retry_eventually_succeeds` 看它从通过变失败（验证重试真的在兜底）。
2. **看隔离**：在 `test_tool_error_isolated` 里把 `handle_tool_errors=...` 注释掉重跑，体会"工具一崩整图炸" vs "错误变消息继续跑"。
3. **集成测试**：先 `docker compose up -d postgres`，再 `uv run pytest tests/test_integration.py -v` 看 lifespan 真连库。
4. **跑 eval**：`uv run python scripts/evaluate.py` 看离线评估打分。
5. **一键起**：`docker compose up -d`，浏览器开 `http://localhost:3000`，前端 chat 走 `supervisor_agent`（默认）。

## 10. 踩坑记录（本砖实测踩到的 7 个）

**① conditional_edges 的映射 key 必须匹配路由函数的返回值**。LangGraph 的 `tools_condition`
内部返回的是 `"__end__"` 这种内部字符串，不是字面 `"end"`。若映射写成 `{"tools":"tools","end":END}`，
路由返回 `"__end__"` 时直接 `KeyError: '__end__'`。修复：让 `_should_continue` 统一把
非 tools 分支归一成 `END` 常量，映射只用 `{"tools":"tools", END: END}`。

**② RetryPolicy 的导入位置**：`from langgraph.types import RetryPolicy`（不是 `langgraph.graph`）。
`retry_on` 传异常类型元组（如 `(ConnectionError, TimeoutError, RuntimeError)`），`max_attempts` 含首次。

**③ 工具错误隔离是 ToolNode 的能力**：`ToolNode(tools, handle_tool_errors="⚠️...{error}")` 会把工具抛的
异常包成一条 ToolMessage 返回，图继续跑。注意：工具**自己内部** `try/except` 吞掉异常就不会触发这层。

**④ `@tool` 必须带 docstring**：LangChain 的 `@tool` 装饰器强制要求函数有 docstring（或显式
description），否则构建时 `ValueError: Function must have a docstring`。测试里写的"坏工具"一开始漏了 docstring 直接报错。

**⑤ 集成测试需要 Postgres**：`TestClient(app)` 触发完整 `lifespan`（建连接池/建表），无库就起不来。
用 `pytest.skip` 兜底——Postgres 没跑时跳过而不是全红，本地无库也能跑其余单测。

**⑥ Docker 容器内 localhost 不互通**：前端容器里的 `localhost:8000` 指向自己，不是后端；必须换成
compose 服务名 `backend:8000`，经 `AGENT_BACKEND_URL` 注入。同理后端 `DATABASE_URL` 改 `postgres:5432`。

**⑦ 镜像构建用两段式**：`Dockerfile` 先 `COPY pyproject.toml` + 装包，再 `COPY` 源码，能让"只改代码"
的重建命中依赖缓存层。本砖 `docker compose build backend` 实测 2.3s（依赖层已缓存）。

## 11. 自查清单

- [ ] 说得出工程化四件套各解决什么（重试/隔离/日志/兜底）
- [ ] 为什么 conditional_edges 的 key 要用 `END` 常量而非字符串 `"end"`
- [ ] RetryPolicy 挂在哪里（add_node 的参数），retry_on 是什么
- [ ] 工具崩了为什么图不崩（ToolNode.handle_tool_errors）
- [ ] 集成测试为什么可能 skip（Postgres 依赖）
- [ ] Docker 里前端怎么找到后端（服务名 + AGENT_BACKEND_URL）
- [ ] evals 和单测的区别（评估"质量"而非"不崩"）

---

## 授课区（录课用）

**课时信息**：第 8 课 · 约 40 分钟 · 前置：砖 2（工具）、砖 3（checkpointer）、砖 5（多 Agent）

**课时大纲**：
1. (4min) 开场：功能跑通 ≠ 能上线——赛车与安全带的类比
2. (8min) 工程化四件套代码走读：RetryPolicy / ToolNode 隔离 / logging / 循环兜底
3. (7min) 测试金字塔：图单测（替身）→ 集成测试（TestClient）→ evals（scripts）
4. (8min) Docker 化：两个 Dockerfile + compose 一键起，容器内服务名衔接（踩坑⑥）
5. (6min) 生产部署要点：SSE 反代、多 worker 与 checkpointer、重试 vs 兜底
6. (5min) 实测：跑 pytest 全绿、跑 evaluate.py、docker compose up 起全栈
7. (2min) 收尾：八块砖串起来——从 echo 到生产级 Agent

**演示清单**（录课前跑通一遍）：
- [ ] `uv run pytest` 全绿（30 例，含砖 7 新增 6 例）
- [ ] `uv run python scripts/evaluate.py` 离线 2/2 通过
- [ ] 改 `max_attempts=1` 跑重试测试看它变红，再改回
- [ ] `docker compose up -d` 后浏览器开 localhost:3000 能聊天
- [ ] 展示 Dockerfile 两段式 + compose 服务名衔接

**录课提示**：踩坑①（conditional_edges 的 `__end__` 内部字符串）是最好教的"默认陷阱"——
先演示 `KeyError: '__end__'`，再改成 `END` 常量见证通过。下一块砖（砖 8 前端进阶 Generative UI）
会做天气卡片/图表的内联渲染，是体验提升而非工程底线。
"""

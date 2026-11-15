# Agent Bricks

像砌砖一样，从 0 到 1 学习 Agent 开发。**一块砖 = 一节课**，每块砖都可独立运行、可对照回看。

## 技术栈

Python + uv · LangGraph · FastAPI（AG-UI 协议）· PostgreSQL/pgvector · Next.js + CopilotKit

## 课程目录

| 课 | 砖 | 核心问题 | git 标签 | 讲义 |
|---|---|---|---|---|
| 1 | 砖 0：项目骨架 | 前后端链路打通（echo agent） | `brick-00` | [docs/brick-00-guide.md](docs/brick-00-guide.md) |
| 2 | 砖 1：最小 Agent | 接真实 LLM，State/节点/边 | `brick-01` | [docs/brick-01-guide.md](docs/brick-01-guide.md) |
| 3 | 砖 2：工具调用 | @tool + ReAct 循环 + 测试替身 | `brick-02` | [docs/brick-02-guide.md](docs/brick-02-guide.md) |
| 4 | 砖 3：记忆 | Postgres checkpointer + LangSmith + 会话管理 | `brick-03` | [docs/brick-03-guide.md](docs/brick-03-guide.md) |
| 5 | 砖 4：RAG | 文档管道 + pgvector 检索工具 + 拒答纪律 | `brick-04` | [docs/brick-04-guide.md](docs/brick-04-guide.md) |
| 6 | 砖 5：多 Agent 协作 | supervisor 调度 + 专家子图 + handoff 可视化 | `brick-05` | [docs/brick-05-guide.md](docs/brick-05-guide.md) |
| 7 | 砖 6：人机协同（HITL） | interrupt 暂停 + 前端审批卡 + 拒绝换方案 | `brick-06` | [docs/brick-06-guide.md](docs/brick-06-guide.md) |
| 8 | 砖 7：工程化 | 重试/错误隔离/日志/兜底 + 集成测试 + evals + Docker 一键起 | `brick-07` | [docs/brick-07-guide.md](docs/brick-07-guide.md) |
| 7 | 砖 6：人机协同 | interrupt + 审批 UI | 待砌 | 待写 |
| 8 | 砖 7：工程化 | 集成测试、evals、Docker 化 | 待砌 | 待写 |
| 9 | 砖 8：前端进阶 | Generative UI、状态同步 | 待砌 | 待写 |

每份讲义分两区：**自学区**（导读、实验、FAQ——正文，复习用）在前，**授课区**（课时大纲、演示清单——录课用）垫底。

## 三种使用方式

**跟课学习**：按课程目录顺序看讲义 → 每课结束 `git switch main` 跑最新代码

**跟录课重建**：checkout 到上一块砖的标签，跟着视频现场砌

```bash
git switch --detach brick-01   # 回到砖 1 状态，然后跟着第 3 课把它砌成砖 2
```

**自学对照**：任何一块砖的样子随时可看

```bash
git show brick-02:backend/app/graphs/brick_02_tools.py   # 看某砖时的某文件
git diff brick-01 brick-02                                # 两块砖之间的全部差异
```

## 快速开始

```bash
# 1. 数据库
docker compose up -d

# 2. 后端（先复制 backend/.env.example 为 backend/.env 并填入 LLM key）
#    砖 4 起需填 EMBEDDING_API_KEY（阿里百炼平台申请，文档上传/检索用；
#    只想跑砖 0~3 可不填）。可选：填 LANGSMITH_API_KEY（smith.langchain.com
#    免费注册），每轮对话的完整 trace 自动上报，调试 agent 行为先看 trace 再猜
cd backend && uv sync && uv run uvicorn app.main:app --port 8000

# 3. 前端
cd frontend && npm install && npm run dev

# 4. 打开 http://localhost:3000
```

## 演示工具（排障 & 录课）

```bash
cd backend
uv run python scripts/pretty_agui.py "现在几点？"                       # 彩色 AG-UI 事件流
uv run python scripts/pretty_agui.py "你好" --url http://localhost:8000/agui-chat  # 指定端点
uv run pytest                                                          # 跑测试
./scripts/restart-backend.sh                                           # 重启后端

# 砖 4：知识库排障
curl -X POST http://localhost:8000/documents -F "file=@backend/samples/course-notes.md"  # 上传示例文档（返回切块数）
docker exec agent-bricks-postgres psql -U agent -d agent_bricks -c "\dt+"  # 看表结构与注释
```

## 开发规范

见 [docs/bricks-roadmap.md](docs/bricks-roadmap.md)：每块砖收尾必做五步（验证 / 讲义 / 注释 / 提交 / 打标签），一砖一提交一标签。

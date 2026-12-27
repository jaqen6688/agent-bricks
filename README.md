# Agent Bricks

像砌砖一样，从 0 到 1 学习 Agent 开发。**一块砖 = 一节课**，每块砖都可独立运行、可对照回看。

[![License: GPL v3](https://img.shields.io/badge/License-GPL%20v3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

## 技术栈

Python + uv · LangGraph · FastAPI（AG-UI 协议）· PostgreSQL/pgvector · Next.js + CopilotKit

## 课程目录

| 课 | 砖 | 核心问题 | git 标签 | 讲义（自学） | 教案（讲师） |
|---|---|---|---|---|---|
| 1 | 砖 0：项目骨架 | 前后端链路打通（echo agent） | `brick-00` | [guide](docs/brick-00-guide.md) | [plan](docs/brick-00-teaching-plan.md) |
| 2 | 砖 1：最小 Agent | 接真实 LLM，State/节点/边 | `brick-01` | [guide](docs/brick-01-guide.md) | [plan](docs/brick-01-teaching-plan.md) |
| 3 | 砖 2：工具调用 | @tool + ReAct 循环 + 测试替身 | `brick-02` | [guide](docs/brick-02-guide.md) | [plan](docs/brick-02-teaching-plan.md) |
| 4 | 砖 3：记忆 | Postgres checkpointer + LangSmith + 会话管理 | `brick-03` | [guide](docs/brick-03-guide.md) | [plan](docs/brick-03-teaching-plan.md) |
| 5 | 砖 4：RAG | 文档管道 + pgvector 检索工具 + 拒答纪律 | `brick-04` | [guide](docs/brick-04-guide.md) | [plan](docs/brick-04-teaching-plan.md) |
| 6 | 砖 5：多 Agent 协作 | supervisor 调度 + 专家子图 + handoff 可视化 | `brick-05` | [guide](docs/brick-05-guide.md) | [plan](docs/brick-05-teaching-plan.md) |
| 7 | 砖 6：人机协同（HITL） | interrupt 暂停 + 前端审批卡 + 拒绝换方案 | `brick-06` | [guide](docs/brick-06-guide.md) | [plan](docs/brick-06-teaching-plan.md) |
| 8 | 砖 7：工程化 | 重试/错误隔离/日志/兜底 + 集成测试 + evals + Docker 一键起 | `brick-07` | [guide](docs/brick-07-guide.md) | [plan](docs/brick-07-teaching-plan.md) |
| 9 | 砖 8：前端进阶 | Generative UI（工具结果→天气卡片）+ 表单 context 双向同步 | `brick-08` | [guide](docs/brick-08-guide.md) | [plan](docs/brick-08-teaching-plan.md) |

每课两份文档，职责分离：**讲义**（`brick-XX-guide.md`）只服务自学——导读、实验、FAQ、踩坑、自查；
**教案**（`brick-XX-teaching-plan.md`）只服务讲师——逐段口播脚本、板书设计、演示脚本、卡点预案、录后回写。
自学者可忽略教案；讲师从教案直达，讲义保持纯净。

## 录课（双屏联动）

教案常驻 `main` 分支、**不进 git tag**（tag 是代码快照，塞文档会污染 `git show`/`git diff` 回看）。
用 `teach.sh` 一条命令联动双屏——右边代码切到对应课，左边教案切到对应课：

```bash
./scripts/teach.sh 5      # 右边代码 → brick-05 tag；左边教案 → 砖 5 教案
git switch main           # 回到 main（切到旧 tag 后 teach.sh 本身不在那个快照里，用 git 命令返回）
```

> `teach.sh` 也支持 `./scripts/teach.sh main`（仅在 main 分支下可用）；切到旧 tag 后脚本文件不在工作区，
> 直接用 `git switch main` 返回。工作区有未提交改动时脚本会拒绝切 tag，先 commit/stash。

左屏编辑器固定打开项目根的 `.teaching-current.md`（脚本每次覆盖成当前课的教案，已 gitignore，切 tag 不丢）。
要改教案正文（如录后回写），回 main 改 `docs/brick-NN-teaching-plan.md` 源文件，别改 `.teaching-current.md`。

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

## 前置要求

| 项 | 要求 | 说明 |
|---|---|---|
| Python | >= 3.12，装 [uv](https://docs.astral.sh/uv/) | 后端运行与测试 |
| Docker | Docker Engine + Compose | 启动 Postgres 16 + pgvector |
| Node.js | >= 20.9，npm | 前端（Next.js 16 + CopilotKit） |
| LLM API Key | 砖 1 起必需 | 任意 OpenAI 兼容接口，填 `backend/.env` 的 `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` 三项；按量计费，费用取决于所选模型与实际调用量 |
| Embedding API Key | 砖 4 起需要，可跳过 | 默认阿里百炼 DashScope 的 `text-embedding-v3`，用于知识库上传与检索；只跑砖 0~3 可不填 |
| LangSmith API Key | 可选 | `smith.langchain.com` 免费注册，填了自动上报 trace，调试 agent 行为更方便 |

> 不想产生任何 LLM 费用？砖 0 的 echo agent 不需要 API Key，测试套件用测试替身也不调真实 LLM（`cd backend && uv run pytest`）。

## 快速开始

```bash
# 1. 先建 .env（compose 的 backend 服务会读它，不建会报 env file not found）
cp backend/.env.example backend/.env
#    填入 LLM_API_KEY（砖 1 起必需）；砖 4 起另填 EMBEDDING_API_KEY（阿里百炼平台申请，
#    只想跑砖 0~3 可不填）；可选填 LANGSMITH_API_KEY（smith.langchain.com 免费注册，
#    每轮对话的完整 trace 自动上报，调试 agent 行为先看 trace 再猜）

# 2. 只起数据库（后端与前端接下来在本地跑，便于改代码热重载）
docker compose up -d postgres

# 3. 后端
cd backend && uv sync && uv run uvicorn app.main:app --port 8000

# 4. 前端（另开一个终端）
cd frontend && npm install && npm run dev

# 5. 打开 http://localhost:3000
```

> 想用 Docker 一键起全栈（postgres + backend + frontend）？在 `.env` 就绪后执行 `docker compose up -d` 即可，无需第 3、4 步。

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

## 文档索引

| 文档 | 用途 |
|---|---|
| [docs/bricks-roadmap.md](docs/bricks-roadmap.md) | 砖块路线规划 + 每砖收尾六步约定 |
| [docs/tech-stack.md](docs/tech-stack.md) | 技术选型、架构、依赖清单、环境变量 |
| [docs/brick-XX-guide.md](docs/brick-08-guide.md) | 每课讲义（自学：导读/实验/FAQ/踩坑/自查） |
| [docs/brick-XX-teaching-plan.md](docs/brick-08-teaching-plan.md) | 每课教案（讲师：逐段脚本/板书/演示/卡点） |
| [docs/understand-tool-guide.md](docs/understand-tool-guide.md) | 代码知识图谱工具的使用指南（录课/讲解辅助） |

## 开发规范

见 [docs/bricks-roadmap.md](docs/bricks-roadmap.md)：每块砖收尾必做六步（验证 / 讲义 / 教案 / 注释 / 提交 / 打标签），讲义与教案职责分离，一砖一提交一标签。

## 联系作者

欢迎扫码添加微信，交流 Agent 开发、砌砖进度，或反馈课程问题；更多文章见 [个人博客 jaqen.cc](https://jaqen.cc/)。

<img src="resources/wechat-qr.jpg" width="150" />

## License

[GPL v3](LICENSE) © Jaqen

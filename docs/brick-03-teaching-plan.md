# 砖 3 教案：记忆（持久化）

> 讲师专用教案（导演分镜），指导你照着把第 4 课讲下来。
> 自学版在 [brick-03-guide.md](brick-03-guide.md)。用词约定：全项目统一"砖/砌砖"。

---

## 1. 教案头

| 项 | 内容 |
|---|---|
| 课程序号 | 第 4 课（砖 3） |
| 主题 | 记忆持久化——重启不丢的对话，从玩具到应用的分水岭 |
| 时长 | 25 分钟（1 节，"重启不丢"是全课程最有产品感的瞬间） |
| 前置 | 砖 2 端到端正常；`docker compose up -d` 的 Postgres 已起 |
| 核心道具 | `core/db.py`、`main.py` 的 lifespan、前端会话面板、LangSmith 控制台（提前注册好 Key） |

**本节基调**：**图结构零改动**——开场就说清楚"换的是记忆存哪，不是改图"，破除"持久化=大改"的恐惧。

**教学目标**（录完课，学员应能）：

1. 画出"记忆两条线"：消息流 + 记忆流（graph↔checkpointer↔Postgres）。
2. 说出 thread_id 在哪生成、经过哪三方、后端在哪用它。
3. 解释 checkpointer（机制）与介质（内存/Postgres）是两回事，store 留给砖 4+。
4. 复述踩坑①②的原理（autocommit、消息 id 去重）。

---

## 2. 重难点地图

| 类型 | 内容 | 来源 |
|---|---|---|
| **教学重点** | 档案柜心智模型（thread_id/快照）；依赖注入"换轮胎不换发动机"；重启不丢高潮 | 讲义第 2、3 节 |
| **教学难点** | 机制 vs 介质分离；checkpoint 记在超级步开始（踩坑③） | 讲义三条关键认知 |
| **易错点** | ① 建索引 autocommit；② 消息 id 去重；③ `crypto.randomUUID` 预渲染崩溃；④ .env 两条路 LangSmith 开关失效 | 讲义踩坑①②③④⑥ |

**讲法策略**："重启后端→问名字→记得小王"是全场高潮，务必留足时间；LangSmith 演示前确认 Key 可用，录不到就播提前录好的备用屏。

---

## 3. 课前准备（讲师自查，录课前跑通）

- [ ] 砖 2 端到端正常；`docker compose up -d` 的 Postgres 已起
- [ ] LangSmith Key 已填、控制台能收到数据（否则备好提前录的备用屏）
- [ ] `docker exec ... psql -c "\dt"` 能看到四张 checkpoint 表
- [ ] 记忆恢复验收：重启后端→同 thread 问名字+算式→全记得（且没重新调计算器）
- [ ] `uv run pytest -v` → 9 passed
- [ ] psql 演示只 SELECT；终端字体 16+；`.env` 不入镜
- [ ] 白板就绪（档案柜模型 + 记忆两条线）

---

## 4. 教学流程（逐段脚本·核心）

> 5 要素：**口播** / **动作** / **提问** / **卡点** / **过渡**。

#### 4.1 制造痛点（0-2min）

- **口播**："砖 1 的记忆幻觉还记得吗？重启后端再问名字，它不记得。今天解决这个问题。先重现一次。"
- **动作**（终端）：重启后端 → 问"我叫什么"→ 砖 2 agent 不记得（InMemorySaver 铁证）。
- **提问**："为什么重启就不记得？"预期答：记忆存在内存里，进程一没就丢 →"对，换一种介质存就行，图不用动。"
- **卡点**：强调"图零改动"——"依赖注入让你只换轮胎不换发动机。"
- **过渡**："用什么心智模型理解这件事？档案柜。"

#### 4.2 档案柜心智模型（2-6min）★

- **口播**："checkpointer 是位存档员：thread_id=档案号，每个会话一个柜；每走一个超级步拍一张 State 快照；你带同一个号回来，它恢复快照，agent 就'想起'一切。"
- **动作**：白板画档案柜 + 记忆两条线（板书设计见第 5 节）。
- **提问**："机制与介质有什么区别？"预期答：机制=按 thread_id 存取快照（LangGraph 提供），介质=内存或 Postgres（你选）→"所以测试能用 InMemorySaver，重启实验验证介质。"
- **卡点**：thread_id 三方共享——"前端生成→AG-UI 请求体→后端 checkpointer，适配层自动塞进 config，graph 代码全程不用管。"
- **过渡**："看代码怎么把介质换成 Postgres。"

#### 4.3 现场砌持久化（6-13min）★

- **口播**："三处改动：`core/db.py` 连接池 → main.py lifespan → `/threads` 端点。注意 autocommit 坑，我现场踩给你看。"
- **动作**（编辑器为主）：
  1. `core/db.py`：连接池 `kwargs={"autocommit": True}`（**踩坑①现场踩**：不加报 `CREATE INDEX CONCURRENTLY cannot run inside a transaction block`）。
  2. main.py lifespan：启动时 setup 建表。
  3. `/threads` 端点：`checkpointer.alist()` 列会话。
- **提问**："为什么必须 autocommit？"预期答：建表语句里有并发建索引，Postgres 不允许跑在事务里。
- **卡点（踩坑②）**：测试替身复用同一 `AIMessage` 对象 → id 相同 → `add_messages` 按 id 去重，消息"消失"→ 修法 `model_copy(deep=True)` 且 `id=None`——"消息 id 是身份，不是装饰。"
- **过渡**："代码好了，看全场高潮。"

#### 4.4 高潮：重启不丢 + 会话隔离（13-17min）★★

- **口播**："重启后端→同一 thread 问名字→记得小王；新建会话→不记得；切回→又记得。"
- **动作**（浏览器）：
  1. `docker exec ... psql -c "\dt"` 展示四张 checkpoint 表——"记忆就在你眼前"。
  2. 重启后端→同 thread 问名字+算式→全记得（**且没重新调计算器**——快照连工具过程都恢复了）。
  3. 会话面板：新建→不认识；切回→认识（thread 隔离可视化）。
- **提问**："算式为什么没重新调计算器？"预期答：快照把工具过程也恢复了 →"这就是超级步快照的威力。"
- **卡点**：psql 演示只 SELECT，绝不在镜头里 UPDATE/DELETE。
- **过渡**："功能有了。生产上怎么排障？LangSmith。"

#### 4.5 LangSmith + 前端热身（17-24min）

- **口播**："聊一轮带工具的对话，打开 trace 逐段讲：prompt、工具、耗时、token。"
- **动作**：
  1. LangSmith 控制台：一次完整 ReAct 循环的调用树 + token 统计。
  2. 前端：会话面板怎么读 `/threads`、受控 threadId 怎么三处串联。
- **提问**："trace 里能看到什么？"预期答：prompt/工具调用/耗时/token。
- **卡点（踩坑⑥）**：`LANGSMITH_TRACING=true` 是摆设——`.env` 两条路：pydantic-settings 读进 Settings（路 1），LangSmith SDK 直接读 `os.environ`（路 2），`uv run` 不自动加载 `.env`。修法：`config.py` 顶部加 `load_dotenv()`。验证用 `os.environ.get('LANGSMITH_TRACING')`。
- **过渡**："作业 + 预告。"

#### 4.6 作业 + 预告（24-25min）

- **口播**："实验 1 记忆恢复必做，实验 4 找'差一条'。"
- **动作**：讲义实验 1-4（记忆恢复 / 看 Postgres / LangSmith trace / 消息数差一条）。
- **卡点（踩坑③，视进度）**：checkpoint 记在超级步开始，最后一轮回复在 pending_writes——"至少留一句'这是砖 3 最深的坑，讲义里有'。"另踩坑④ `crypto.randomUUID` 预渲染崩溃（useState("")+useEffect 生成）。
- **过渡**："下一课砖 4：让它读你的文档——RAG。"

---

## 5. 板书设计

```
档案柜模型：thread_id=档案号；每超级步拍 State 快照；带号回来恢复快照

记忆两条线：
  消息流：CopilotSidebar →Runtime→ /agui → memory_graph → DeepSeek
  记忆流：graph ↔ checkpointer ↔ Postgres  （thread_id 三方共享）

关键区分：机制（按 thread_id 存取快照，LangGraph 给） vs 介质（内存/Postgres，你选）
图结构零改动——依赖注入：只换轮胎不换发动机
```

---

## 6. 演示脚本（录课前跑通，按序执行）

| # | 命令 / 操作 | 预期输出 | 讲评要点 |
|---|---|---|---|
| 1 | 重启后端问"我叫什么" | 不记得 | 反面教材（砖 2 铁证） |
| 2 | `docker exec ... psql -c "\dt"` | 四张 checkpoint 表 | "记忆就在你眼前" |
| 3 | 重启后同 thread 问名字+算式 | 全记得、没重调计算器 | 全场高潮 |
| 4 | 会话面板新建/切回 | 不认识/认识 | thread 隔离可视化 |
| 5 | LangSmith trace | 调用树+token | prompt/工具/耗时/token |
| 6 | `uv run pytest -v` | 9 passed | 4 个新测试不碰网络/库 |

**排障清单**：① 建表报并发索引错 → autocommit；② LangSmith 无 trace → `load_dotenv()` + 用 SDK `Client().list_runs()` 验证；③ 容器看错 → `cd 项目根 && docker compose ps`。

---

## 7. 作业与预告

- **作业**：讲义实验 1-4（记忆恢复必做 / 看 Postgres / LangSmith / 差一条消息），自查清单全勾。
- **思考题**：能复述踩坑①②吗（autocommit、消息 id 去重）？
- **预告**：砖 4 RAG——"问蓝鲸计划是什么"，agent 去图书馆（pgvector）查文档，还能"知道自己不知道"。

---

## 8. 录后回写（录完如实填写）

- **实际耗时**：____ 分钟（计划 25）
- **最容易卡住的一点**：____（候选：autocommit / 消息 id 去重 / LangSmith 两条路 / 超级步快照）
- **演示翻车或临时发挥**：____（如 LangSmith 用备用屏、psql 现场）
- **下次改进**：____

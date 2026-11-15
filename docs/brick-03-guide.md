# 砖 3 导读暨讲义：记忆（持久化）

> 预计学习时间：2~3 小时。前提：砖 2 自查清单通过。
> 本砖是"从玩具到应用"的分水岭：重启不丢的对话，才配叫产品。

## 1. 这一砖解决了什么问题？

砖 1 的"记忆幻觉"实验你一定记得：告诉 agent"我叫小王"→ 重启后端 → 它就不认识了。根源在砖 0 就埋下了——`InMemorySaver` 把对话历史存在**进程内存**里，uvicorn 一重启全丢。

本砖把记忆搬进 Postgres：**对话按 thread_id 存档，重启、换设备、隔天回来都能续上**。顺手解决两件事：

- **可观测性**：接入 LangSmith，每轮对话的完整执行 trace 自动上报，从此调试"先看 trace 再猜"
- **前端热身**：会话面板（新建/切换/历史列表 + 消息数），为砖 6 的审批 UI 铺路

一句话总结本砖：**图结构零改动，只换了"记忆存放在哪"**——这是依赖注入的第一次实战。

## 2. 心智模型：档案柜

把 checkpointer 想象成一位**存档员**：

- **thread_id = 档案号**：每个会话一个独立档案柜，互不串门
- **每次图走完一个"超级步"（一个节点的执行），存档员拍一张 State 快照**放进档案柜
- 你带同一个档案号回来，存档员把快照恢复成 State——agent 就"想起"了一切

三条关键认知（本砖所有代码都在服务这三条）：

1. **记忆的"机制"和"介质"是两回事**：机制 = 按 thread_id 存取快照（LangGraph 提供）；介质 = 内存 or Postgres（你选的）。所以测试可以用 InMemorySaver 测机制，重启实验验证介质。
2. **thread_id 是三方共享的身份证**：前端生成 → AG-UI 请求体 → 后端 checkpointer。AG-UI 适配层自动把前端的 threadId 塞进 `config["configurable"]["thread_id"]`，**graph 代码全程不用管**。
3. **checkpoint 记录在超级步开始时**：最后一轮 AI 回复躺在 `pending_writes` 里，读快照计数要用 `graph.get_state()`（它会把 pending 写合并进来）——这个坑见"踩坑记录 ③"。

（进阶概念，本砖不实现：`InMemoryStore` 是跨 thread 的"长期记忆"——thread 管"这段对话"，store 管"这个用户的全部知识"，砖 4+ 接触。）

## 3. 逐文件分级导读

### ★ 必读（本砖新增的核心）

- `backend/app/core/db.py` —— Postgres 连接池 + `AsyncPostgresSaver`。重点看 `create_pool_and_checkpointer()`：为什么必须 `autocommit`、为什么要 `setup()` 建表；以及 `list_threads_summary()` 怎么用公开 API 扫描所有会话。
- `backend/app/main.py` —— 新增 `lifespan`（应用生命周期钩子）：启动时建池→建表→组装带记忆的 graph→注册端点，关闭时归还连接。`/threads` 两个端点就是"前端热身"的后端字段。
- `backend/app/graphs/brick_03_memory.py` —— 和砖 2 逐行 diff 着看，真正变化的只有两处：`build_graph(model, checkpointer=None)` 把存档器变成参数；文件末尾**不再有模块级 `graph = ...`**（原因见文件头注释）。
- `frontend/app/thread-panel.tsx` —— 会话面板：列表从 `/api/threads` 轮询、点击切换 = `setThreadId(新 id)`、新建 = `setThreadId(crypto.randomUUID())`。

### ★★ 建议读

- `backend/app/core/llm.py` —— 公共 LLM 工厂。"基础设施可复用、业务逻辑不复用"这条边界的正式落地：砖 1/2 各自复制 `init_chat_model` 是对的，砖 3 起公共能力进 `core/`。
- `frontend/app/providers.tsx` —— threadId 的真正持有者（useState），受控模式怎么串起整条链路。
- `frontend/app/chat.tsx` —— 只改了 2 行：`<CopilotSidebar threadId={...} />`，但为什么传在 sidebar 而不是 Provider？见踩坑记录 ⑤。

### ★ 扫一眼即可

- `frontend/app/api/threads/route.ts` —— 会话列表代理（和 copilotkit 路由同款套路：浏览器只认识同源 /api）。
- `frontend/app/api/copilotkit/[[...slug]]/route.ts` —— 注册表多了 `memory_agent`，`tools_agent` 挪到 `/agui-tools`。
- `backend/.env.example` —— LangSmith 三行：**零代码接入可观测性**。

### 分层图（消息 + 记忆两条线）

```
发送消息（和砖 2 相同）：
  CopilotSidebar ──→ Runtime(route.ts) ──→ FastAPI /agui ──→ memory_graph ──→ DeepSeek
     ↑ threadId 受控 prop      ↑ agents 注册表        ↑ checkpointer 读写 Postgres
                                     ↑
读取会话（砖 3 新增）：
  ThreadPanel ──→ /api/threads 代理 ──→ FastAPI GET /threads ──→ checkpointer.alist() ──→ Postgres
```


## 4. 动手实验

### 实验 1：记忆恢复（验收标准，必做）

1. 浏览器发消息："我叫小王，请记住我的名字"
2. 终端重启后端：`./scripts/restart-backend.sh`
3. 同一个会话里再问："我叫什么名字？" → 它应该记得
4. 对照组：点"新建会话"再问同样的问题 → 它不认识你（thread 隔离）
5. 点回原会话再问 → 又记得了

思考题：第 4 步和第 5 步之间后端**没有重启**，为什么一个记得一个不记得？（答：记忆跟着 thread_id 走，不跟着"这个浏览器"走。）

### 实验 2：亲眼看看 Postgres 里的记忆

```bash
docker exec -it agent-bricks-postgres psql -U agent -d agent_bricks \
  -c "SELECT thread_id, COUNT(*) AS 存档数 FROM checkpoints GROUP BY thread_id;"
```

再看看存的什么：`SELECT checkpoint FROM checkpoints LIMIT 1;`（看不懂是正常的——它是二进制序列化的 State 快照，能看懂才该担心）。

### 实验 3：LangSmith trace（需要免费注册）

1. 到 https://smith.langchain.com 注册，拿一个 API Key
2. 填进 `backend/.env` 的 `LANGSMITH_API_KEY=`，重启后端
3. 聊一轮带工具调用的对话（比如"现在几点？(3+5)*2 等于多少"）
4. 打开 LangSmith 控制台 → 本项目（LANGSMITH_PROJECT=agent-bricks）→ 点开这次 Run
5. 你会看到：每次 LLM 调用的完整 prompt、每次工具的入参出参、每步耗时和 token 数

从此的调试姿势：**先看 trace 再猜**——agent 行为不对时，第一反应是打开 trace 看"它到底收到了什么、做了什么"。

### 实验 4（进阶）：消息数为什么"差一条"

后端刚回答完立刻查 `/threads`，对比页面上显示的消息数和你在界面里数的消息条数——可能差 1。用踩坑记录 ③ 解释它。

## 5. FAQ

**Q：前端会话列表和侧栏里的历史消息对不上？**
会话列表读的是**后端 Postgres**（checkpointer 存档），侧栏消息读的是 **CopilotKit Runtime** 的线程存储。两者靠同一个 thread_id 关联，但存储独立——后端删库不影响侧栏显示，反之亦然。砖 3 不合并它们，理解"两套存储、一个身份证"即可。

**Q：为什么图文件里没有 `graph = build_graph(...)` 了？**
因为 AsyncPostgresSaver 需要 await（连库、建表），模块顶层没有运行中的事件循环。所以 graph 改在 `main.py` 的 lifespan 里组装——应用启动时才做异步初始化。这是从"脚本思维"到"服务思维"的转变。

**Q：换 LLM 厂商要改哪里？**
还是 `.env` 三行（砖 1 的约定没变），而且现在全项目只有 `core/llm.py` 一个地方读它。

**Q：测试为什么不起 Postgres？**
`build_graph(model, checkpointer=None)` 默认 InMemorySaver。测"记忆机制"（同 thread 累积、跨 thread 隔离）不需要真库；真库的可靠性由实验 1 的重启动作保证。测试金字塔：机制用替身测，介质用端到端验。

**Q：InMemoryStore（跨 thread 记忆）呢？**
Roadmap 标注为进阶项，本砖不实现——先吃透 thread（会话内记忆），store（跨会话记忆）砖 4+ 再碰。

## 6. 踩坑记录（本砖实际踩过的）

**① `CREATE INDEX CONCURRENTLY cannot run inside a transaction block`**
AsyncPostgresSaver.setup() 建表语句里有并发建索引，Postgres 不允许它跑在事务里。解法：连接池必须 `kwargs={"autocommit": True}`。官方文档的示例里有这个参数，自己从零写必踩。

**② 测试替身的消息"消失"了**
第一次写砖 3 测试时，两次 invoke 后快照只有 3 条消息（应为 4）。真凶：剧本替身复用同一个 `AIMessage` 对象 → 两次回复的 id 相同 → `add_messages` 按 id **去重/更新**，第二次回复被当成"更新第一条"。修法：替身每次返回 `model_copy(deep=True)` 且 `id=None`。教训：**消息 id 是身份，不是装饰**（砖 1 讲过 reducer，这里才真正体会到）。

**③ checkpoint 记录在超级步开始时**
`checkpointer.get_tuple()` 拿到的 channel_values 不含最后一轮回复（它还在 pending_writes 里）。要"合并后的最终状态"用 `graph.get_state()`。本砖 `/threads` 端点选择了容忍这个误差（教学代码从简），你要做产品就得用后者。

**④ `crypto.randomUUID is not a function`（预渲染崩溃）**
不能在 `useState(() => crypto.randomUUID())` 里生成 threadId——Next 16 预渲染阶段没有浏览器 API 且随机值破坏水合一致性。解法：useState("") + useEffect 里生成。连带发现 Providers 的 `Suspense fallback={children}` 在预渲染时会**不带 Provider 渲染 children**——所有读 context 的组件必须容忍"没有 Provider 的自己"。

**⑥ `LANGSMITH_TRACING=true` 是个摆设——`.env` 的"两条路"**
填了 Key、重启后端，LangSmith 控制台却一条 run 都没有。真凶：`.env` 里的变量有两条路——pydantic-settings 只把变量读进自己的 Settings 对象（路 1，`LLM_API_KEY` 走这条所以正常），而 LangSmith SDK 直接读进程环境变量 `os.environ`（路 2）；`uv run` 也不会自动加载 `.env`。路 2 无人铺路，开关自然失效。修法：`config.py` 顶部加一行 `load_dotenv()`（pydantic-settings 自带的传递依赖），把 `.env` 导入 `os.environ`。验证手段：`uv run python -c "import os; from app.core.config import get_settings; print(os.environ.get('LANGSMITH_TRACING'))"`。另一个教训：验证"云端有没有 trace"要用 langsmith SDK 的 `Client().list_runs()`，手写 REST 查询遇到 405 会被误读成"空列表"。

**⑤ docker 容器名的迷惑行为**
`docker ps` 里看到一个 `docker-db_postgres-1` 健康跑了 6 天，以为库在跑，实际那是**另一个项目**的内部容器（端口根本没映射到宿主机）。教训：compose 项目的容器要用 `cd 项目根 && docker compose ps` 看，别看全局 docker ps 猜。

## 7. 自查清单

- [ ] 能画出"记忆两条线"：消息流（前端→Runtime→/agui→graph）和记忆流（graph↔checkpointer↔Postgres）
- [ ] 能说出 thread_id 在哪生成、经过哪三方、后端在哪用它
- [ ] 能解释 checkpointer 和 store 的区别（哪个是本砖主角、哪个留给砖 4+）
- [ ] 实验 1~3 全部完成；实验 4 能说出原因
- [ ] `uv run pytest` 9 个用例全绿，能说出 4 个砖 3 测试各防什么
- [ ] 能复述踩坑记录 ①② 的原理（autocommit、消息 id 去重）
- [ ] （授课区维护）录完本课后，已按"实况"回写课时大纲与演示清单

---

## 授课区（录课用，自学者跳过）

### 课时信息

- 建议时长：**1 节 × 25 分钟**（本砖的"重启不丢"时刻是全课程最有产品感的瞬间）
- 前置要求：砖 2 端到端正常；`docker compose up -d` 的 Postgres 已起
- 核心道具：`core/db.py`、`main.py` 的 lifespan、前端会话面板；LangSmith 控制台（提前注册好 Key）
- 本节不需要改图结构——开场就说清楚"图零改动，换的是记忆存哪"，破除"持久化=大改"的恐惧

### 课时大纲

| 时间 | 内容 | 演示 |
|---|---|---|
| 0-2min | 回顾 + 制造痛点：重启后端再问名字 → 不记得（砖 1 记忆幻觉重现） | 终端 |
| 2-6min | 档案柜心智模型：checkpointer / thread_id / 快照 | 白板画图 |
| 6-13min | 现场砌：core/db.py（autocommit 坑现场踩）→ main.py lifespan → /threads | 编辑器为主 |
| 13-17min | 高潮：重启后端 → 问名字 → 记得小王；新建会话 → 不记得；切回 → 又记得 | 浏览器 |
| 17-21min | LangSmith：聊一轮带工具的对话，打开 trace 逐段讲（prompt/工具/耗时/token） | LangSmith 控制台 |
| 21-24min | 前端热身：会话面板怎么读 /threads、受控 threadId 怎么三处串联 | 编辑器 + 浏览器 |
| 24-25min | 作业（实验 2 看表 + 实验 4 找"差一条"）+ 预告砖 4（让它读你的文档） | 讲义 |

### 演示清单

1. 反面教材：重启后端问"我叫什么" → 砖 2 的 agent 不记得（InMemorySaver 铁证）
2. `docker exec ... psql -c "\dt"` → 四张 checkpoint 表（"记忆就在你眼前"）
3. 正面高潮：重启后同一 thread 问名字 + 算式 → 全记得（且没重新调计算器——快照连工具过程都恢复了）
4. 会话面板：新建 → 不认识；切回 → 认识（thread 隔离可视化）
5. LangSmith trace：一次完整 ReAct 循环的调用树 + token 统计
6. `uv run pytest -v` → 9 passed（强调 4 个新测试全不碰网络和数据库）

### 录课提示

- LangSmith 演示前确认 Key 已填且控制台能收到数据；录不到就播提前录好的备用屏
- "差一条消息"的踩坑 ③ 讲不讲视进度而定——至少留一句"这是砖 3 最深的坑，讲义里有"
- psql 演示只 SELECT，绝不在镜头里 UPDATE/DELETE 存档
- 强调本砖没改图结构："依赖注入让你只换轮胎不换发动机"，为砖 5 的子图复用埋伏笔

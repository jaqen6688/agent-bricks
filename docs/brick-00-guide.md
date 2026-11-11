# 砖 0 导读：项目骨架与全链路打通

> 预计学习时间：1~2 小时。目标不是看懂每一行，而是建立一张"消息流向"的心智地图，并亲手做 3 个小实验。

## 1. 这一砖解决了什么问题？

在写任何 Agent 逻辑之前，先让**前端 → 后端 → 图**这条路的每一站都通。以后每块砖只需要关心"图里写什么"，运输系统直接复用。

## 2. 心智地图：一条消息的旅程

你在聊天框输入"你好"，发生了什么：

```
① CopilotSidebar（聊天组件，chat.tsx）
      ↓ 用户点击发送
② /api/copilotkit（CopilotKit Runtime，route.ts）
      ↓ Runtime 是"快递中转站"：管理线程、注册 agent，把请求转发给它认识的 echo_agent
③ /agui（AG-UI 适配层，main.py 挂载）
      ↓ AG-UI 适配层把 HTTP 请求翻译成 LangGraph 的输入，并指定 thread_id
④ echo 节点（brick_00_echo.py）★ 你要学的地方
      ↓ 取出用户消息，加上 "[echo] " 前缀，作为 AI 回复追加进 State
⑤ 事件流原路返回
      适配层把图执行过程翻译成标准事件（RUN_STARTED → STEP → MESSAGES_SNAPSHOT → RUN_FINISHED），
      一路流式传回，前端逐字渲染。
```

**一句话总结**：CopilotKit 和 AG-UI 是快递公司，你只管往 `graphs/` 里写逻辑。

## 3. 逐文件导读

### ✅ 必须读懂（砖 1 之前）

| 文件 | 行数级 | 要看懂什么 |
|---|---|---|
| `backend/app/graphs/brick_00_echo.py` | ~50 | State / 节点 / 边 三件套；节点返回 dict 就是"对状态的增量更新" |
| `backend/app/main.py` | ~60 | FastAPI 创建 app、CORS 为什么需要、graph 怎么被挂到 /agui |
| `docker-compose.yml` | ~25 | 用了什么镜像、账号密码、端口 |

### ⚪ 懂概念即可

| 文件 | 要知道什么 |
|---|---|
| `backend/app/core/config.py` | 配置从 `.env` 读，代码里不出现密钥 |
| `backend/.env` | LLM key、数据库地址都在这里（砖 1 要填 key） |

### ⬛ 砖 0 阶段允许黑盒（知道角色就行，不用读懂）

| 文件 | 一句话角色 |
|---|---|
| `frontend/app/api/copilotkit/[[...slug]]/route.ts` | 中转站：把前端请求转给后端 /agui |
| `frontend/app/providers.tsx` | 全局注入聊天能力，指定默认 agent 是 echo_agent |
| `frontend/app/chat.tsx` | 开箱即用的聊天侧边栏组件 |
| `frontend/app/page.tsx` | 首页排版 |

> 黑盒不是永远不学。砖 6（审批 UI）、砖 8（generative UI）会回来打开 chat.tsx 和 route.ts。现在硬啃 Next.js 服务端渲染 + React Suspense + 协议细节，性价比很低。

## 4. 动手实验（做完才算砌完这块砖）

### 实验 1：改回显前缀（1 分钟）

把 `brick_00_echo.py` 里的 `f"[echo] {last}"` 改成 `f"🏠 {last}"`，保存后**不用重启**（uvicorn 没开 --reload 就要重启），在前端重新发消息。

**验证**：回复变成 🏠 开头。
**学到**：改节点函数 = 改 Agent 行为，这就是后面所有砖的工作方式。

### 实验 2：加一个"字数统计"节点（10 分钟）

让图变成：echo 之后追加一个节点，统计回复字数。

提示（照着 echo_node 的模式抄）：

```python
def count_node(state: MessagesState) -> dict:
    last = state["messages"][-1].content
    return {"messages": [AIMessage(content=f"（上条回复共 {len(last)} 个字符）")]}

# 组装处改成：
builder.add_node("count", count_node)
builder.add_edge(START, "echo")
builder.add_edge("echo", "count")   # 串起来：echo → count
builder.add_edge("count", END)
```

**验证**：前端一条消息收到两条回复。
**学到**：边决定执行顺序；多节点串联是所有复杂 Agent（含砖 5 多 agent）的基础。

### 实验 3：直接用 curl 和后端对话（5 分钟）

不经过前端，模拟一次 AG-UI 调用：

```bash
curl -s -N -X POST http://localhost:8000/agui \
  -H "Content-Type: application/json" \
  -d '{"thread_id":"t1","run_id":"r1","messages":[{"id":"m1","role":"user","content":"hello"}],"state":{},"tools":[],"context":[]}'
```

**观察**：返回的 `data: {...}` 事件流里找 `MESSAGES_SNAPSHOT`，能看到 echo 的回复。
**学到**：AG-UI 就是一种"每行一个 JSON 事件"的 HTTP 流式格式；前端做的事不过是消费这个流。以后调不通时，用 curl 隔离前端问题是最快的排障手段。

## 5. 常见问题（FAQ）

**Q：启动顺序？**
`docker compose up -d`（砖 0 其实还用不到数据库，但一起起省事）→ 后端 `cd backend && uv run uvicorn app.main:app --port 8000` → 前端 `cd frontend && npm run dev`。

**Q：前端报"Failed to fetch"之类错误？**
按链路排查：`curl http://localhost:8000/health` 通不通 → 后端日志有没有报错 → 前端终端有没有报错。80% 是后端没起或端口不对。

**Q：为什么砖 0 不接 LLM？**
先把"运输系统"和"Agent 逻辑"分离。运输层不通时，如果还混着 LLM 报错，小白会排查到崩溃。砖 1 在运输已验证的基础上接 LLM，一次只引入一个变量。

**Q：checkpointer 是什么？为什么现在就有？**
"存档器"。AG-UI 适配层靠它恢复会话状态，所以砖 0 就必须有（先用内存版）。砖 3 会换 Postgres 版，实现"重启服务对话不丢"。

## 6. 本砖踩坑记录

1. `add_langgraph_fastapi_endpoint` 要传 `LangGraphAgent` 对象，不能直接传编译后的 graph（网上示例很多是旧版）
2. AG-UI 适配层要求 graph 带 checkpointer，否则报 "No checkpointer set"
3. CopilotKit v2 在 Next.js 16 Cache Components 下预渲染会报 `Date.now()` 错误 → 用 Suspense 包住 Provider 和聊天组件
4. Docker Hub 限流（429）→ 换镜像源：`docker pull docker.m.daocloud.io/pgvector/pgvector:pg16` 再 retag

## 7. 自查清单

- [ ] 能口述"一条消息的旅程"的 5 步
- [ ] 能说出 State / 节点 / 边分别是什么
- [ ] 实验 1、2、3 全部完成
- [ ] 知道出现问题时先 curl `/health` 排查
- [ ] （授课区维护）录完本课后，已按"实况"回写课时大纲与演示清单

---

## 授课区（录课用，自学者跳过）

### 课时信息

- 建议时长：**2 节 × 20 分钟**（第 1 节：后端骨架与图；第 2 节：前端联通与协议）
- 前置要求：观众机器有 uv、Node 22+、Docker；本节**不需要** LLM key（echo 不调模型）
- 录制环境：`docker compose up -d` 预先起好；终端字体 16+；`.env` 不入镜

### 课时大纲

**第 1 节（20min）：后端骨架**
| 时间 | 内容 | 演示 |
|---|---|---|
| 0-2min | 上节回顾/课程介绍 | 展示 README 课程目录 |
| 2-5min | 目标：这节课结束时能"发消息看到回显" | 打开空白项目树 |
| 5-12min | 现场砌：pyproject → echo graph（State/节点/边三件套逐行讲） | 编辑器为主 |
| 12-16min | main.py：FastAPI 挂载 AG-UI 端点 | 讲分层图 |
| 16-20min | 跑起来：uvicorn + curl 事件流 | 终端 |

**第 2 节（20min）：前端联通**
| 时间 | 内容 | 演示 |
|---|---|---|
| 0-2min | 回顾上节事件流 | 终端 |
| 2-6min | AG-UI 协议心智模型（快递公司比喻） | 画图/白板 |
| 6-12min | 现场砌：route.ts → providers.tsx → CopilotSidebar | 编辑器为主（强调可黑盒） |
| 12-16min | 端到端演示：浏览器发消息看流式回显 | 浏览器 |
| 16-20min | 布置作业（3 个实验）+ 预告砖 1 | 讲义 |

### 演示清单

1. `curl -s http://localhost:8000/health` → `{"status":"ok"}`
2. echo 事件流（用砖 2 起的演示工具替代 curl 更直观）：`cd backend && uv run python scripts/pretty_agui.py "你好" --url http://localhost:8000/agui-echo` → 逐行事件滚动
3. 浏览器输入"你好" → 带前缀的流式回显
4. 现场改 echo 前缀为 `[brick0]` 保存 → 再发一条 → 前缀变化（热重载）

### 录课提示

- `.env` 始终不入镜；终端标题隐藏主机名
- 讲 echo graph 时放慢，这是全课程唯一逐行精读的地方
- 前端三个文件明确说"黑盒，砖 6/8 回来开"，别恋战

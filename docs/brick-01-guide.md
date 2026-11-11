# 砖 1 导读：最小 Agent（接真实 LLM）

> 预计学习时间：1~2 小时。前提：砖 0 的自查清单已全部通过。
> 本砖配置：DeepSeek `deepseek-flash`（OpenAI 兼容接口），换厂商只改 `.env` 三行。

## 1. 这一砖解决了什么问题？

砖 0 的 agent 是"哑巴"（回复写死在代码里）。本砖让 graph 拥有真实智能：**节点里调用 LLM**。同时理解 agent 的一个本质事实——

> **LLM 本身没有记忆。** 每次调用都是把"全部对话历史"重新喂给它。它显得"记得聊过什么"，是因为 State 里攒着历史。

## 2. 心智地图：和砖 0 只差一个节点

```
前端聊天框 → CopilotKit Runtime → /agui（AG-UI 适配层）
                                      ↓
                          ┌─── brick_01_minimal_agent.py ───┐
                          │  call_model 节点：               │
                          │  把全部 messages 交给 DeepSeek    │
                          │  ← AIMessage（流式，逐 token）    │
                          └─────────────────────────────────┘
                                      ↓
                          适配层把 on_chat_model_stream 翻译成
                          TEXT_MESSAGE_CONTENT 事件 → 前端打字机效果
```

对比砖 0：**图的结构一模一样**（单节点），变的只是节点函数的内容——`echo_node`（写死逻辑）→ `call_model`（调 LLM）。这就是砌砖的意义：框架不变，往节点里换"内容"。

## 3. 逐文件导读

### ✅ 必须读懂

| 文件 | 要看懂什么 |
|---|---|
| `backend/app/graphs/brick_01_minimal_agent.py` | ① `init_chat_model` 工厂：为什么换厂商只改 .env；② `llm.invoke(state["messages"])` 为什么传全部历史；③ 图结构与砖 0 完全相同 |
| `backend/scripts/brick_01_cli.py` | `stream_mode="messages"` 逐 token 流式——前端打字机效果的来源；`thread_id` 的作用 |

### ⚪ 懂概念即可

| 文件 | 要知道什么 |
|---|---|
| `backend/app/main.py` | 新增了 `/agui-echo` 端点：砖 0 的 echo 保留作对照，主端点 `/agui` 已换成 chat_agent |
| `frontend/app/api/copilotkit/[[...slug]]/route.ts` | agents 键名改为 `chat_agent`，与后端 `LangGraphAgent(name="chat_agent")` 对应 |

### ⬛ 允许黑盒

AG-UI 适配层怎么把 `on_chat_model_stream` 事件翻译成 `TEXT_MESSAGE_CONTENT`——知道有这层翻译即可，砖 2 看工具事件时会再碰到。

## 4. 动手实验

### 实验 1：给 Agent 设定人设（5 分钟）

更标准的做法是在节点里注入 SystemMessage。改造 `call_model`：

```python
from langchain_core.messages import SystemMessage

def call_model(state: MessagesState) -> dict:
    system = SystemMessage(content="你是一个说话简短的皮卡丘，每句话不超过20个字，句尾带'皮卡'。")
    reply = llm.invoke([system, *state["messages"]])
    return {"messages": [reply]}
```

**验证**：前端问任何问题，回复都是皮卡丘风格。
**学到**：SystemMessage 是控制 agent 行为的第一杠杆；`[system, *历史]` 展开列表是常见写法。

### 实验 2：观察"记忆幻觉"（5 分钟）

用终端 CLI 连续对话：

```bash
cd backend && uv run python scripts/brick_01_cli.py
```

第一句：`我叫小王`。第二句：`我叫什么？`
**现象**：它能答上"小王"。
**思考**：LLM 没有记忆，为什么答得上？（答案：同一个 thread 内历史会累积，所以它"记得"；重启 CLI 后再问就答不上了——验证一下！）

### 实验 3：数一数 AG-UI 事件（10 分钟）

```bash
curl -s -N -X POST http://localhost:8000/agui -H "Content-Type: application/json" \
  -d '{"thread_id":"t1","run_id":"r1","messages":[{"id":"m1","role":"user","content":"hi"}],"state":{},"tools":[],"context":[]}' \
  | grep -oE '"type":"[A-Z_]+"' | sort | uniq -c | sort -rn
```

**观察**（实测参考，数字每次都会变）：

```
  44 "type":"RAW"                ← LangChain 原始回调事件，适配层原样透传（调试用）
   5 "type":"TEXT_MESSAGE_CONTENT" ← 回复内容分片（每片几个字符，不是 1 token=1 条）
   2 "type":"STATE_SNAPSHOT"
   1 "type":"TEXT_MESSAGE_START/END"   ← 一条回复的起止标记
   1 "type":"STEP_STARTED/FINISHED"    ← 进入/离开 call_model 节点
   1 "type":"RUN_STARTED/FINISHED"     ← 整次运行的起止（FINISHED 里带 usage token 统计）
   1 "type":"MESSAGES_SNAPSHOT"
```

两个要点：
- **RAW 是"透视镜"**：想看 LangChain 内部发生了什么，看 RAW 里的 `"event":"on_chat_model_stream"` 等原始事件即可；前端不会消费它们
- **TEXT_MESSAGE_CONTENT 是分片不是单字**：DeepSeek 每次返回几个字符，适配层按到达批次合并，所以数量 ≈ 输出分片数，远小于 token 数

**学到**：流式 = 很多小事件；区分"协议标准事件"和"RAW 调试事件"；token 计费看 `RUN_FINISHED.usage`。

## 5. FAQ

**Q：`LLM_BASE_URL` 为什么不带 `/v1`？**
DeepSeek 两种写法都支持（`https://api.deepseek.com` 和 `https://api.deepseek.com/v1`）。langchain-openai 会自动拼 `/chat/completions`。

**Q：CLI 报 "Checkpointer requires ... thread_id"？**
带 checkpointer 的图必须传 `config={"configurable": {"thread_id": "..."}}`——本砖 CLI 里已修好并加了注释，这是个高频坑。

**Q：怎么确认用的确实是 deepseek-flash？**
看 AG-UI 事件流 `RUN_FINISHED` 的 `usage` 字段，或 curl DeepSeek 的 `/models` 接口列可用模型。

**Q：换厂商要动代码吗？**
不用。只改 `.env` 三行：`LLM_BASE_URL`、`LLM_MODEL`、`LLM_API_KEY`，重启后端即可。

## 6. 本砖踩坑记录

1. 带 checkpointer 的图单独调用（不经 AG-UI 适配层）时，必须手动传 `thread_id`，否则报 `Checkpointer requires ... thread_id`——AG-UI 路径下适配层会自动传，所以砖 0 没暴露这个问题
2. `.env` 的 `source` 加载在 zsh 里对含特殊字符的值不安全，验证配置时用 `grep` + `xargs` 更稳

## 7. 自查清单

- [ ] 能说出"LLM 没有记忆，记忆来自 State 里的历史"这句话的含义
- [ ] 能画出砖 1 的图结构（和砖 0 有什么异同）
- [ ] 实验 1、2、3 全部完成
- [ ] 能用 `stream_mode="messages"` 解释前端打字机效果的来源
- [ ] 知道 `/agui`（chat_agent）和 `/agui-echo`（echo_agent）现在分别是什么
- [ ] （授课区维护）录完本课后，已按"实况"回写课时大纲与演示清单

---

## 授课区（录课用，自学者跳过）

### 课时信息

- 建议时长：**1 节 × 25 分钟**
- 前置要求：砖 0 全链路已通；`.env` 已填 LLM key（录课前先测一次连通性）
- 核心道具：`backend/app/graphs/brick_01_minimal_agent.py`（本课只精读这一个文件）

### 课时大纲

| 时间 | 内容 | 演示 |
|---|---|---|
| 0-2min | 回顾：砖 0 的 echo agent 是"哑巴" | 复现一次 echo 回显 |
| 2-5min | 目标与本课唯一新增：节点里调 LLM | 对比两版 graph 代码 |
| 5-12min | 现场砌：init_chat_model + call_model（重点讲"LLM 没有记忆，历史就是记忆"） | 编辑器为主 |
| 12-16min | 换端点：/agui 换成 chat_agent（讲 agent 注册表三方同名） | 编辑器 |
| 16-20min | 端到端：浏览器提问 → 流式回答 | 浏览器 + pretty_agui |
| 20-23min | 实验 2"记忆幻觉"现场演示（我叫小王→我叫什么→重启→不记得） | 终端 CLI |
| 23-25min | 作业 + 预告砖 2（"下一课让它能动手"） | 讲义 |

### 演示清单

1. `uv run python scripts/pretty_agui.py "用一句话介绍你自己"` → TEXT_MESSAGE_CONTENT 逐片滚动（讲"分片≠token"）
2. 浏览器问"你好" → DeepSeek 真实回复流式输出
3. 记忆幻觉三连：`uv run python scripts/brick_01_cli.py` 里连问两轮 → 重启 → 再问不记得
4. `RUN_FINISHED` 里展示 usage 的 token 统计

### 录课提示

- 实验性的皮卡丘改动不要带进录制主线（它在 git 历史 d91619a，可作为"课堂彩蛋"现场 git show）
- 讲"换厂商只改 .env 三行"时点到为止，别展开各家 SDK 差异
- token 统计数字每节课都不同，口播只说数量级

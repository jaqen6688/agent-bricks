# 砖 1 教案：最小 Agent（接真实 LLM）

> 讲师专用教案（导演分镜），指导你照着把第 2 课讲下来。
> 自学版在 [brick-01-guide.md](brick-01-guide.md)。用词约定：全项目统一"砖/砌砖"。

---

## 1. 教案头

| 项 | 内容 |
|---|---|
| 课程序号 | 第 2 课（砖 1） |
| 主题 | 给 echo agent 接上真实 LLM——图结构不变，只换节点内容 |
| 时长 | 25 分钟（1 节） |
| 前置 | 砖 0 全链路已通；`.env` 已填 LLM key（录课前测一次连通性） |
| 核心道具 | `brick_01_minimal_agent.py`（本课只精读这一个文件） |

**教学目标**（录完课，学员应能）：

1. 说出砖 1 与砖 0 的图结构一模一样（单节点），变的只是节点函数内容（`echo_node`→`call_model`）。
2. 理解"LLM 没有记忆，记忆来自 State 里的历史"——这是全课最重要的一句话。
3. 用 `stream_mode="messages"` 解释前端打字机效果的来源（逐 token 流式）。
4. 知道 `/agui`（chat_agent）与 `/agui-echo`（echo_agent）现在分别是什么。

---

## 2. 重难点地图

| 类型 | 内容 | 来源 |
|---|---|---|
| **教学重点** | "LLM 无记忆，历史即记忆"；init_chat_model + call_model；agent 注册表三方同名 | 讲义第 2、3 节 |
| **教学难点** | 流式输出 `stream_mode="messages"` 与前端打字机的因果关系 | 讲义核心机制 |
| **易错点** | ① 带 checkpointer 的图单独调用忘传 `thread_id`；② `.env` 特殊字符 source 加载不安全 | 讲义踩坑 1/2 |

**讲法策略**：用"记忆幻觉三连"（我叫小王→我叫什么→重启→不记得）做现场实验，把抽象的"LLM 无记忆"变成看得见的翻车——这是本课最有冲击力的一幕。

---

## 3. 课前准备（讲师自查，录课前跑通）

- [ ] 砖 0 自查清单已全通过、`/agui-echo` 仍正常
- [ ] `.env` 已填 LLM key，`uv run python scripts/pretty_agui.py "用一句话介绍你自己"` 有真实回复
- [ ] 记忆幻觉 CLI 三连可用：`uv run python scripts/brick_01_cli.py`
- [ ] `RUN_FINISHED` 事件里能看到 usage token 统计
- [ ] 终端字体 16+；`.env` 不入镜
- [ ] 白板就绪（对比两版 graph 的图结构）

---

## 4. 教学流程（逐段脚本·核心）

> 5 要素：**口播** / **动作** / **提问** / **卡点** / **过渡**。

#### 4.1 回顾 + 目标（0-5min）

- **口播**："上一课的 echo agent 是个哑巴——你问什么它加个前缀复读。这节课给它接个真正的大脑：LLM。我先说清楚：图结构一点不改，还是单节点。"
- **动作**：复现一次 echo 回显 → 对比打开 `brick_00_echo.py` 与 `brick_01_minimal_agent.py` 两版 graph 代码。
- **提问**："两版图结构一样吗？"预期答：一样，单节点 →"对，变的只是节点函数里干什么。"
- **卡点**：学员可能期待"接 LLM 要大改"——点破"这就是砌砖：框架不变，往节点里换内容"。
- **过渡**："看节点里怎么调 LLM。"

#### 4.2 现场砌 call_model（5-12min）★

- **口播**："核心就一个 `init_chat_model` 工厂 + 一个 `call_model` 节点。重点讲一句话：LLM 没有记忆，历史就是记忆。"
- **动作**（编辑器为主）：
  1. `init_chat_model`：工厂模式，换厂商只改 `.env` 三行（DeepSeek deepseek-flash，OpenAI 兼容接口）。
  2. `call_model` 节点：`llm.invoke(state["messages"])`——**把全部历史喂进去**。
  3. 流式：`stream_mode="messages"` 逐 token 输出。
- **提问**：
  - "LLM 为什么显得'记得'前面聊过什么？"预期答：因为把全部历史重新喂给它了，不是它有记忆。
  - "前端打字机效果哪来的？"预期答：`stream_mode="messages"` 逐 token → 适配层翻译成 TEXT_MESSAGE_CONTENT。
- **卡点（踩坑 1）**：带 checkpointer 的图单独调用（不经 AG-UI）报 `Checkpointer requires ... thread_id`——"AG-UI 路径下适配层自动传，所以砖 0 没暴露；CLI 直接调就要手动给 config。"
- **过渡**："节点写好了，换端点让它生效。"

#### 4.3 换端点 + 三方同名（12-16min）

- **口播**："把 `/agui` 从 echo 换成 chat_agent。注意 agent 名字三处要一样——main.py、route.ts、前端 agentId。"
- **动作**（编辑器）：main.py 注册 chat_agent → 对照 route.ts 与 providers.tsx 的 agentId。
- **提问**："agent 名字三处不一样会怎样？"预期答：请求路由不到 / 对不上。
- **卡点**：学员可能问"换厂商要不要改代码"——FAQ 已答，点到为止："只改 `.env` 三行，各家 SDK 差异今天不展开。"
- **过渡**："端到端看真实回复。"

#### 4.4 端到端演示 + token 统计（16-20min）

- **口播**："浏览器问'你好'，看 DeepSeek 真实回复一个字一个字蹦出来。"
- **动作**：
  1. `pretty_agui.py "用一句话介绍你自己"` → TEXT_MESSAGE_CONTENT 逐片滚动（讲"分片≠token，按到达批次合并"）。
  2. 浏览器问"你好" → 流式回复。
  3. 指 `RUN_FINISHED` 里的 usage token 统计。
- **提问**："这些一片片的内容是 token 吗？"预期答：不是，是流式分片——"token 统计在 FINISHED 里，数字每节课不同，只说数量级。"
- **卡点**：token 数字波动别纠结，口播只说数量级。
- **过渡**："最后做一个实验，把'LLM 无记忆'演给你看。"

#### 4.5 记忆幻觉三连 + 作业（20-25min）

- **口播**："我叫小王……我叫什么？重启后端……我叫什么？看它翻车。"
- **动作**（终端 CLI）：`brick_01_cli.py` 连问两轮 → 重启 → 再问"我叫什么"→ 不记得。
- **提问**："为什么不记得了？"预期答：State 里的历史丢了（内存态，重启即失）→"砖 3 会彻底解决，这就是记忆 persisted 的动机。"
- **卡点**："实验性的皮卡丘改动不要带进录制主线"——讲义提到它在 git 历史 `d91619a`，可作"课堂彩蛋"现场 `git show`，但别混进主线。
- **过渡**："作业 3 个实验。下一课让它能动手——工具调用。"

---

## 5. 板书设计

```
砖 0 vs 砖 1：图结构一模一样（单节点 START→node→END）
  echo_node（写死逻辑："[echo] "+消息）  →  call_model（调 LLM：llm.invoke(messages)）

一句话：LLM 没有记忆，历史就是记忆。
  State 里攒着 messages → 每次全量喂给 LLM → 显得"记得"

流式：stream_mode="messages" → 逐 token → TEXT_MESSAGE_CONTENT → 前端打字机
```

---

## 6. 演示脚本（录课前跑通，按序执行）

| # | 命令 / 操作 | 预期输出 | 讲评要点 |
|---|---|---|---|
| 1 | `uv run python scripts/pretty_agui.py "用一句话介绍你自己"` | TEXT_MESSAGE_CONTENT 逐片滚动 | 分片≠token |
| 2 | 浏览器问"你好" | DeepSeek 真实流式回复 | 接上 LLM 的证据 |
| 3 | `brick_01_cli.py` 记忆三连 | 重启后不记得"小王" | 全课最有冲击力的一幕 |
| 4 | 看 `RUN_FINISHED` | usage token 统计 | 只说数量级 |

**排障清单**：① CLI 报 thread_id 错 → 手动传 config；② `.env` 特殊字符值 → 用 `grep`+`xargs` 验证别用 `source`；③ 无真实回复 → 先测 LLM key 连通。

---

## 7. 作业与预告

- **作业**：讲义 3 个实验（设定人设 / 观察记忆幻觉 / 数 AG-UI 事件），自查清单全勾。
- **思考题**：能不能不看讲义画出砖 1 的图结构，并说出它和砖 0 的异同？
- **预告**：砖 2 工具调用——"LLM 只会说话，怎么让它知道现在几点？"引入 ReAct 循环与每砖必带测试。

---

## 8. 录后回写（录完如实填写）

- **实际耗时**：____ 分钟（计划 25）
- **最容易卡住的一点**：____（候选：LLM 无记忆概念 / thread_id 报错 / 三方同名）
- **演示翻车或临时发挥**：____（如皮卡丘彩蛋、token 数字漂移）
- **下次改进**：____

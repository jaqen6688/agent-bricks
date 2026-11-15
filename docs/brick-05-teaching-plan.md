# 砖 5 教案：多 Agent 协作（supervisor）

> 讲师专用教案（导演分镜），指导你照着把第 6 课讲下来。
> 自学版在 [brick-05-guide.md](brick-05-guide.md)。用词约定：全项目统一"砖/砌砖"。

---

## 1. 教案头

| 项 | 内容 |
|---|---|
| 课程序号 | 第 6 课（砖 5） |
| 主题 | supervisor 多 Agent 协作——一个调度员指挥多个专家 |
| 时长 | 35 分钟（1 节） |
| 前置 | 砖 2（ReAct 循环）、砖 4（rag_search 工具） |
| 核心道具 | supervisor 图 + 三个专家子图、HandoffBadge、LangSmith 分段 trace |

**教学目标**（录完课，学员应能）：

1. 说清 supervisor 模式解决什么问题、代价是什么；理解"handoff=调度权交接"。
2. 说出子图作为节点时父图 checkpointer 怎么覆盖、Command 路由与消息合并机制。
3. 解释防死循环为什么不能只靠提示词（handoff_count + 强制收尾）。
4. 说出 HandoffBadge 的两个事件源、决策 JSON 为什么 `emit-messages: False` 且不进 State。

---

## 2. 重难点地图

| 类型 | 内容 | 来源 |
|---|---|---|
| **教学重点** | 分诊台心智模型；子图作为节点 / Command 路由 / 消息合并；提示词管概率代码管确定性 | 讲义第 2、4 节 |
| **教学难点** | 防死循环三件套；决策 JSON 泄漏进对话流（踩坑①） | 讲义踩坑①③ |
| **易错点** | ① 决策 JSON 泄漏（`emit-messages: False`）；② DeepSeek 思考模型 reasoning_content 回传（切 deepseek-chat）；③ 防死循环缺失；④ 链式命令 | 讲义踩坑①-④ |

**讲法策略**：决策随机性是本砖最好教的点——同一条混合问题**多跑几次**，展示 handoff 序列的浮动，自然引出"提示词管概率、代码管确定性"。

---

## 3. 课前准备（讲师自查，录课前跑通）

- [ ] 砖 4 完成、`rag_search` 工具可用
- [ ] 发"你好"→ 一次 handoff，badge 显示"问答专家"
- [ ] 上传 course-notes.md → 混合问题 → rag→tools 两次 handoff
- [ ] badge 显示"上次调度：调度员 → 工具专家 · 理由…"
- [ ] LangSmith 三个专家 trace 分段可见
- [ ] `\dt` 无新表（多 Agent 不新增存储）
- [ ] 白板就绪（分诊台图结构 + handoff 事件链）

---

## 4. 教学流程（逐段脚本·核心）

> 5 要素：**口播** / **动作** / **提问** / **卡点** / **过渡**。

#### 4.1 开场 + 分诊台模型（0-4min）★

- **口播**："砖 4 的 agent 挂满工具——聊天、计算、检索全塞它一个。真实场景会撑爆。想象医院分诊台：supervisor 不看病，只决定挂哪个科；专家是诊室，内部自己折腾；患者从头到尾只面对分诊台。"
- **动作**：白板画分诊台 + 图结构（板书设计见第 5 节）。
- **提问**："handoff 是什么？"预期答：调度权的交接 →"去程（用户→专家）和回程（专家→supervisor）各算一次经过调度台。"
- **卡点**：无。
- **过渡**："看三个关键机制怎么实现。"

#### 4.2 图结构走读（4-10min）

- **口播**："三个官方 API：子图作为节点、Command 路由、消息合并。"
- **动作**（编辑器为主）：
  1. **子图作为节点**：编译好的 graph 直接 `add_node`——对父图是黑盒，内部循环再复杂也算一个 super-step。
  2. **Command 路由**：`Command(goto="expert_x", update={...})` 动态决定下一条边。
  3. **消息合并**：父子共用 MessagesState，子图的 AI/Tool 消息经 add_messages 合并回父图——前端能看到每个专家的完整工具过程。
- **提问**："子图作为节点时，父图的 checkpointer 怎么覆盖它？"预期答：编译子图不传 checkpointer，父图统一管。
- **卡点**：无。
- **过渡**："supervisor 怎么决策？这里有随机性。"

#### 4.3 supervisor 决策实现（10-16min）★

- **口播**："supervisor 输出一个 JSON 决定转给谁。JSON 解析要容错，而且**这个决策不能让用户看见**。"
- **动作**（编辑器）：
  1. JSON 解析容错（LLM 输出可能带 ```json 包裹）。
  2. `emit-messages: False` + 决策 JSON 不进 State（**踩坑①**：AG-UI 适配层转发所有 LLM 流式输出，不关掉决策 JSON 会以 assistant 消息泄漏进前端）。
- **提问**："为什么决策 JSON 要 emit-messages: False + 不进 State？"预期答：否则它以 assistant 消息形态出现在对话流里，用户看到内部决策。
- **卡点（踩坑②）**：DeepSeek 思考模型附 `reasoning_content`（非标字段）需多轮原样回传，ChatOpenAI 回传时丢掉→第二次 ReAct 调用 400（"reasoning_content must be passed back"）→"本项目切 deepseek-chat（非思考）解决。"
- **过渡**："LLM 决策会抽风，怎么办？"

#### 4.4 防死循环三件套（16-22min）★★

- **口播**："这是本砖最重要的工程纪律：提示词管概率，代码管确定性。实测 deepseek-chat 曾连续 4 次把任务转给同一个专家。提示词写'别重复转交'只能降低概率——真正兜底的是代码。"
- **动作**（编辑器）：`handoff_count`（State 字段）+ `Command(update)` 维护 + 超限（5 次）强制转 chat 专家收尾，不再问 LLM。
- **提问**："防死循环为什么不能只靠提示词？"预期答：LLM 决策有随机性，提示词只是概率约束；代码计数才是确定性保障。
- **卡点（踩坑③）**：三件套缺一不可。强调"任何 LLM 决定都要配一个代码兜底"——砖 6 审批、砖 7 evals 会反复用到。
- **过渡**："决策发生时，前端怎么显示调度过程？"

#### 4.5 前端 HandoffBadge + 实测（22-32min）

- **口播**："两个事件源：STEP_STARTED（节点开始时自动发）显示当前活跃节点；CustomEvent('handoff') 带调度理由。"
- **动作**：
  1. 白板画事件链（板书设计见第 5 节）。
  2. 实测：发"你好"→ 一次 handoff；混合问题 → rag→tools 两次 handoff；badge 显示理由。
  3. **同一条混合问题多跑几次** → 展示 handoff 序列浮动（本砖最好教的点）。
  4. LangSmith 三个专家 trace 分段可见；`\dt` 无新表。
- **提问**："HandoffBadge 的两个事件源分别是什么？"预期答：STEP_STARTED + CustomEvent('handoff')。
- **卡点（踩坑④）**：链式命令 ruff 失败 → restart 跳过 → curl 打旧进程 → "修复无效"误判——"拆开跑或每步验证"。
- **过渡**："作业 + 预告。"

#### 4.6 踩坑复盘 + 作业（32-35min）

- **口播**："复盘三个坑：决策泄漏、reasoning_content、防死循环。"
- **动作**：讲义实验 1-5（纯闲聊 / 混合问题 / LangSmith / 触发防死循环进阶 / 节点名过滤进阶）。
- **卡点**：无。
- **过渡**："下一课砖 6：让 agent 在关键操作前停下来等人批准——人机协同。"

---

## 5. 板书设计

```
START → supervisor ──Command(goto=?)──→ expert_chat / expert_tools / expert_rag
            ↑                              每个专家处理完 add_edge 回 supervisor
            └────────── 继续转交 / Command(goto=END)

三个机制：子图作为节点(黑盒) + Command 路由(LLM 决定) + 消息合并(add_messages)

工程纪律：提示词管概率，代码管确定性
  handoff_count(State) + Command(update) + 超限5次强制收尾

HandoffBadge 事件链：
  dispatch_custom_event → on_custom_event → useAgent → badge（带理由）
  + STEP_STARTED 显示当前活跃节点
```

---

## 6. 演示脚本（录课前跑通，按序执行）

| # | 命令 / 操作 | 预期输出 | 讲评要点 |
|---|---|---|---|
| 1 | 发"你好" | 一次 handoff，badge "问答专家" | 单次调度 |
| 2 | 上传 course-notes.md + 混合问题 | rag→tools 两次 handoff | 多专家接力 |
| 3 | 同一混合问题多跑几次 | handoff 序列浮动 | 引出"概率 vs 确定性" |
| 4 | badge 理由 | "调度员 → 工具专家 · 理由…" | CustomEvent 带理由 |
| 5 | LangSmith | 三个专家 trace 分段 | 可观测性 |
| 6 | `\dt` | 无新表 | 多 Agent 不新增存储 |

**排障清单**：① 决策 JSON 泄漏进对话 → `emit-messages: False`；② 第二次 ReAct 400 → 切 deepseek-chat 或原样回传 reasoning_content；③ "改了没生效" → 拆开链式命令。

---

## 7. 作业与预告

- **作业**：讲义实验 1-5，自查清单全勾。
- **思考题**：防死循环为什么不能只靠提示词？supervisor 的决策消息为什么要 `emit-messages: False` + 不进 State？
- **预告**：砖 6 人机协同——在 tools 循环里插入 interrupt 审批点，关键操作前暂停等人批准。

---

## 8. 录后回写（录完如实填写）

- **实际耗时**：____ 分钟（计划 35）
- **最容易卡住的一点**：____（候选：Command 路由 / 决策泄漏 / 防死循环 / reasoning_content）
- **演示翻车或临时发挥**：____（如 handoff 随机性现场、链式命令踩坑）
- **下次改进**：____

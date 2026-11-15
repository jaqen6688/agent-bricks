"""砖 5：多 Agent 协作（supervisor）—— 一个调度员指挥多个专家。

> 自学区在前（自学者按顺序读），授课区垫底（录课用，自学可跳过）。

## 1. 一句话导读

砖 4 的 agent 一个身上挂全部工具（时间/计算器/天气/检索）：提示词要兼顾所有
职责，工具越多 LLM 选择错误率越高。砖 5 拆成**一个 supervisor + 三个专家子图**
（chat/tools/rag）——调度员不干活只路由，专家各管一摊、各挂各的工具。

## 2. 心智模型：前台接线员 vs 专家诊室

supervisor 是医院分诊台：不看病，只决定"挂哪个科、是否看完"。
专家是诊室：内部自己折腾（ReAct 循环），看完回到分诊台汇报。
患者（用户消息）从头到尾只面对分诊台，专家之间不直接对话。

**handoff = 调度权的交接**。每一轮 handoff 都是一次 supervisor 决策：
去程（用户 → 专家）和回程（专家 → supervisor）各算一次"经过调度台"。

## 3. 图结构（一张图看懂）

```
START → supervisor ──Command(goto=?)──→ expert_chat（单节点子图）
            ↑                              expert_tools（agent+tools 循环）
            └────────────────────────────── expert_rag（agent+rag_search 循环）
            每个专家处理完 add_edge 回到 supervisor
supervisor 再决策 → 继续转交 / Command(goto=END)
```

三个关键机制（LangGraph 官方 API）：
- **子图作为节点**：编译好的 graph 直接 add_node——对父图它是黑盒，
  内部循环再复杂也只算一个 super-step
- **Command 路由**：节点返回 `Command(goto="expert_x", update={...})`
  动态决定下一条边，替代静态 conditional_edges（路由逻辑在 LLM 手里）
- **消息合并**：父子图共用 MessagesState，子图内部的 AI/Tool 消息经
  add_messages reducer 合并回父图——前端能看到每个专家的完整工具过程

## 4. 本砖最重要的工程纪律：提示词管概率，代码管确定性

LLM 决策有随机性：实测 deepseek-chat 曾连续 4 次把任务转给同一个专家。
提示词约束（"绝对不要重复转交同一专家"）只能**降低概率**；
`handoff_count` 计数（State 字段 + `Command(update=...)` 维护）+ 超限强制
转 chat 专家收尾，才是**确定性兜底**。

分诊台上限：5 次专家调度。超限后 supervisor 不再询问 LLM，直接让
chat 专家基于历史做总结——用户永远能得到最终答复，不会无限等待。

这对组合是多 Agent 系统的通用纪律：**任何"LLM 决定"都要配一个
"代码兜底"**。砖 6 的 interrupt 审批、砖 7 的 evals 都会反复用到。

## 5. handoff 可视化：事件如何流到前端

```
supervisor 决策 → dispatch_custom_event("handoff", {from,to,reason})
                    ↓ LangGraph on_custom_event
AG-UI 适配层原样转发（name + value 原封不动）
                    ↓ SSE
前端 useAgent({agentId}) → agent.subscribe({ onCustomEvent, onStepStartedEvent })
                    ↓
HandoffBadge："当前处理中：检索专家 / 上次调度：调度员 → 工具专家 · 理由…"
```

两个事件源配合使用：
- STEP_STARTED：LangGraph 节点开始时自动发（适配层转发），显示"当前活跃节点"
- CustomEvent("handoff")：我们自己发，带调度理由（更有人味）

 State 里另一条纪律：**supervisor 的决策 JSON 不进 State**（临时构造），
 否则会以 assistant 消息形态出现在对话流里；且 LLM 调用要加
 `metadata={"emit-messages": False}`——适配层会转发所有 LLM 流式输出，
 不关掉的话决策 JSON 会泄漏进前端（实测踩过，见踩坑 ②）。

## 6. 逐文件导读（分级）

| 级别 | 文件 | 干什么 |
|---|---|---|
| ★★★ 必读 | `graphs/brick_05_supervisor.py` | supervisor 决策 + Command 路由 + 三个专家子图工厂 + 防死循环 |
| ★★ 建议 | `frontend/app/handoff-badge.tsx` | agent.subscribe 消费 STEP/Custom 事件 |
| ★★ 建议 | `frontend/app/api/copilotkit/[[...slug]]/route.ts` | agent 注册表（三方同名约束的恢复） |
| ★ 了解 | `core/llm.py` | DeepSeek 特例路由（ChatDeepSeek，见踩坑 ③） |

## 7. 动手实验

1. **纯闲聊**：发"你好"——应只看到一次 handoff（→ expert_chat → FINISH），
   tools/rag 专家全程未参与。
2. **混合问题**（roadmap 验收）：上传 `backend/samples/course-notes.md` 后问
   "课件里说课程代号是什么？另外帮我算一下 99 乘以 4 等于多少"——应看到
   rag → tools 两次 handoff，最终答案带来源。
3. **观察 LangSmith**：supervisor 的每轮决策、每个专家的内部循环各自成段
   trace——对比砖 4 的单 agent trace，感受"分诊台视角"。
4. **触发防死循环**（进阶）：把 supervisor 提示词改成永远输出
   `{"next": "expert_tools", ...}`，观察 count 到 5 后强制转 chat 收尾。
5. **节点名过滤**（进阶）：把 supervisor 的 `emit-messages: False` 去掉，
   看决策 JSON 泄漏进前端的样子——理解适配层的转发机制。

## 8. 踩坑记录（本砖实测踩到的 4 个）

**① supervisor 的决策 JSON 会泄漏进对话流**。AG-UI 适配层转发**所有** LLM
流式输出——supervisor 调 LLM 也在内，决策 JSON 以 assistant 消息形态出现在
前端。修法：决策调用加 `config={"metadata": {"emit-messages": False}}`
（适配层认的开关，`emit-tool-calls` 同理）。

**② DeepSeek 思考模型必须用 ChatDeepSeek，不能用 ChatOpenAI**。DeepSeek
思考模式在回复里附 `reasoning_content`（非标字段），且要求多轮对话把历史
消息的 reasoning_content **原样回传**；ChatOpenAI 只认 OpenAI 官方字段，
回传时丢掉它，专家 ReAct 循环的第二次调用直接 400
（"reasoning_content must be passed back"）。langchain-deepseek 1.1.1
保存了该字段但同样不回传——思考模型 + 多 Agent 频繁回传历史的组合，
当前生态支持不完整。本项目切 `deepseek-chat`（非思考）解决。

**③ 防死循环是 supervisor 的标配，不是可选项**。LLM 决策随机性实测会
连续 4 次转交同一专家。State 计数（handoff_count）+ Command(update) +
超限强制收尾，三件套缺一不可（代码见 supervisor 节点前半段）。

**④ "改了没生效"二次踩**：`ruff check && pytest && restart && curl` 链里
ruff 失败 → restart 静默跳过 → curl 打的是旧进程 → 得出"修复无效"的
错误结论。砖 4 踩坑 ⑤ 的直接重演：链式命令要么每步真验证，要么拆开跑。

## 9. FAQ

**Q：supervisor 模式 vs swarm/handoff 模式（专家之间直接交接）？**
supervisor：所有决策集中在一个节点，可控可观测，专家无状态耦合——教学
和绝大多数业务首选。swarm：专家自己决定下一个专家（Command(goto=...) 从
专家节点发出），灵活但路由逻辑分散，调试时 trace 是网状。LangGraph 官方
文档把两者并列为多 Agent 模式；本项目选 supervisor，swarm 见讲义延伸阅读。

**Q：子图怎么共享 checkpointer？**
只给父图传 checkpointer——子图作为节点时，父图的 checkpointer 自动覆盖
整棵树（子图有自己的 checkpoint_ns 命名空间隔离）。反过来给子图单独配
checkpointer 反而会破坏父图状态管理。

**Q：专家为什么要"守职责边界"（提示词里"只负责本部分，其余请转交"）？**
实测：rag 专家如果顺手把算术也做了，supervisor 会提前 FINISH——混合问题
只走一次 handoff。专家守边界 → supervisor 有机会做第二次路由 → 职责
拆分才有意义。这本质是把"模块单一职责"搬进 prompt 工程。

**Q：handoff_count 为什么用 NotRequired[int]？**
invoke 的输入只有 messages（首帧没有计数）；NotRequired 让首帧合法，
supervisor 里 `state.get("handoff_count", 0)` 兜默认值。

## 10. 自查清单

- [ ] 说得出 supervisor 模式解决什么问题、代价是什么
- [ ] 子图作为节点时，父图的 checkpointer 怎么覆盖它？
- [ ] Command(goto=..., update=...) 的 update 写进哪个 State？子图看得见吗？
- [ ] 防死循环为什么不能只靠提示词？
- [ ] supervisor 的决策消息为什么要 emit-messages: False + 不进 State？
- [ ] 前端 HandoffBadge 的两个事件源分别是什么？

---

## 授课区（录课用）

**课时信息**：第 6 课 · 约 35 分钟 · 前置：砖 2（ReAct 循环）、砖 4（rag_search 工具）

**课时大纲**：
1. (4min) 开场：单 agent 挂满工具的问题；医院分诊台心智模型
2. (6min) 图结构走读：子图作为节点、Command 路由、消息合并
3. (6min) supervisor 决策实现：JSON 解析容错 + emit-messages 开关
4. (6min) 防死循环三件套：计数 State + Command update + 强制收尾
5. (5min) 前端：HandoffBadge 事件订阅链路（dispatch → 适配层 → useAgent）
6. (5min) 实测：混合问题两次 handoff；LangSmith 分段 trace
7. (3min) 踩坑复盘：reasoning_content 回传 / 决策泄漏 / 链式命令

**演示清单**（录课前跑通一遍）：
- [ ] 发"你好" → 一次 handoff，badge 显示"问答专家"
- [ ] 上传 course-notes.md → 混合问题 → rag→tools 两次 handoff
- [ ] badge 显示"上次调度：调度员 → 工具专家 · 理由…"
- [ ] LangSmith：三个专家 trace 分段可见
- [ ] `\dt` 无新表（多 Agent 不新增存储，State 全在 checkpoints 里）

**录课提示**：决策随机性是本砖最好教的点——同一条混合问题多跑几次，
展示 handoff 序列的浮动，自然引出"提示词管概率、代码管确定性"。
下一块砖（人机协同）会在 tools 循环里插入 interrupt 审批点。
"""

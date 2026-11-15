# 砖 6 教案：人机协同（HITL）

> 讲师专用教案（导演分镜），指导你照着把第 7 课讲下来。
> 自学版在 [brick-06-guide.md](brick-06-guide.md)。用词约定：全项目统一"砖/砌砖"。

---

## 1. 教案头

| 项 | 内容 |
|---|---|
| 课程序号 | 第 7 课（砖 6） |
| 主题 | 人机协同（HITL）——关键操作前暂停等人批准 |
| 时长 | 35 分钟（1 节） |
| 前置 | 砖 3（checkpointer）、砖 2（工具/ReAct） |
| 核心道具 | `hitl_agent` 图（agent/tools/human_approval 三节点）、ApprovalCard、LangSmith 中断点 |

**教学目标**（录完课，学员应能）：

1. 说出 interrupt / resume 各做什么、为什么必须配 checkpointer。
2. 解释中断节点里 interrupt 之前的代码必须确定性（重放机制）。
3. 说出前端怎么拿到中断（`onRunFinishedEvent` 的 `outcome==="interrupt"`）、ResumeEntry 三字段。
4. 说出 LangGraphAgent 哪两个 flag 决定前端能否收到结构化中断。

---

## 2. 重难点地图

| 类型 | 内容 | 来源 |
|---|---|---|
| **教学重点** | 手术签字心智模型；interrupt/resume/checkpointer 三机制；批准/拒绝两条路径 | 讲义第 2、3 节 |
| **教学难点** | 中断重放机制（interrupt 前代码必须无副作用）；后端→前端事件链 | 讲义第 4 节 |
| **易错点** | ① ResumeEntry 字段名（interruptId/status/payload）；② LangGraphAgent 两个 flag；③ interrupt 重放副作用；④ 模型"理解"HITL 却不调工具 | 讲义踩坑①②③⑥ |

**讲法策略**：踩坑②（LangGraphAgent 默认不发结构化中断）是最好教的"默认陷阱"——**先演示默认配置下前端收不到卡片**，再开 flag 见证卡片出现。这是本砖最有教学价值的一幕。

---

## 3. 课前准备（讲师自查，录课前跑通）

- [ ] 砖 3 checkpointer 可用、砖 2 工具循环正常
- [ ] `providers.tsx` 改 `agentId="hitl_agent"`，发"把演示数据删掉"→ 前端弹橙色审批卡
- [ ] 点批准 → "已删除数据：演示数据"出现
- [ ] 再发一次点拒绝 → agent 改口未删除
- [ ] LangSmith：run 在 human_approval 节点显示中断+恢复
- [ ] 白板就绪（三节点图 + 中断事件链）

---

## 4. 教学流程（逐段脚本·核心）

> 5 要素：**口播** / **动作** / **提问** / **卡点** / **过渡**。

#### 4.1 开场 + 签字模型（0-4min）★

- **口播**："Agent 能不能自己删库？不能。想象手术前家属签字：agent 像住院医，能开检查写方案；但动刀（删数据）前必须把同意书递给家属签字。签了才动刀，拒签改保守方案。这就是 interrupt / resume。"
- **动作**：白板画三节点图（板书设计见第 5 节）。
- **提问**："签字动作进病历正文吗？"预期答：不进，但决定后续走向 →"对应 interrupt 的 payload 不进对话正文。"
- **卡点**：无。
- **过渡**："看三个节点和路由。"

#### 4.2 图结构走读（4-10min）

- **口播**："agent 决定调哪个工具；普通工具（calculator）直接执行；高危工具（delete_data）转 human_approval 暂停等人。"
- **动作**（编辑器为主）：三节点 + 路由分支（板书设计见第 5 节）。
- **提问**："批准和拒绝各走哪条路？"预期答：批准→执行 delete_data→回 agent；拒绝→注入'被拒'ToolMessage→回 agent（让它换方案）。
- **卡点（踩坑⑥）**：模型会"理解"HITL 却只在文字里说"需要审批"而不调工具 → 图走不到 human_approval。修法：`AGENT_PROMPT` 写死"凡删除请求【必须调用 delete_data 工具】，图会暂停等人审批，不要自己在文字里说需要审批"。
- **过渡**："看 interrupt 怎么暂停和恢复。"

#### 4.3 interrupt 机制（10-17min）★

- **口播**："三个官方 API：interrupt(payload) 暂停整张图、Command(resume=value) 恢复、checkpointer 是硬前提。"
- **动作**（编辑器）：
  1. `interrupt(payload)`：payload（结构化 dict）推给前端。
  2. `Command(resume=value)`：图从中断点恢复，interrupt 返回值就是 value。
  3. checkpointer：中断点必须落库才能恢复——**无记忆的图调 interrupt 直接报错**（踩坑④）。
- **提问**："为什么必须配 checkpointer？"预期答：中断点要落库，resume 时得恢复现场。
- **卡点（踩坑③）**：interrupt 重放——resume 时节点从头再跑一遍。本砖 human_approval 在 interrupt 前**只做"读 state"**，纯确定性零副作用。强调"如果那段代码有副作用（又调 LLM、写库），每次恢复都重复执行"。
- **过渡**："后端停下了，前端怎么知道并弹卡？"

#### 4.4 后端→前端事件链（17-23min）★★

- **口播**："这里有个默认陷阱。先看默认配置下前端收不收得到卡片。"
- **动作**：
  1. **先演示默认**：`LangGraphAgent` 默认 `enable_legacy_on_interrupt_event=True` + `emit_interrupt_outcome=False` → 前端 `onRunFinishedEvent` 拿不到 `interrupts` → **无卡片**。
  2. **开 flag**：改成 `enable_legacy_on_interrupt_event=False` + `emit_interrupt_outcome=True` → INTERRUPT 卡片出现（踩坑②）。
  3. 白板画完整事件链（板书设计见第 5 节）。
- **提问**："哪两个 flag 决定前端能否收到结构化中断？"预期答：那两个（见上）。"为什么默认是反的？"→ ag-ui-langgraph 的"兼容老客户端"默认，新项目应关掉。
- **卡点**：`RUN_FINISHED` 事件携带 `outcome={type:"interrupt", interrupts:[{id,message,...}]}`——不是单独的中断事件，在 FINISHED 里。
- **过渡**："前端拿到中断了，怎么渲染和回传？"

#### 4.5 前端 ApprovalCard + 实测（23-33min）

- **口播**："ApprovalCard 订阅中断→渲染卡片→点击后 resume 回传。"
- **动作**（编辑器 + 浏览器）：
  1. `onRunFinishedEvent` 拿 interrupts → 渲染卡片（message + 批准/拒绝 + 备注框）。
  2. 点击 → `agent.runAgent({ resume: [...] })` → 后端转成 `Command(resume=payload)`。
  3. **踩坑①**：ResumeEntry 字段是 `{ interruptId, status: "resolved"|"cancelled", payload }`，**不是** `{ id, value, approved }`。
  4. 实测：发"删数据"→ 弹橙色卡 → 批准→"已删除"；再发→拒绝→改口未删除。
  5. LangSmith 看中断点。
- **提问**："拒绝路径后端走哪？"预期答：`cancelled` → ag-ui-langgraph 发 sentinel 字典 → `decision.get("approved")` 为 None → 走拒绝分支。
- **卡点（踩坑⑤）**：测试 interrupt——同步 invoke 抛 `GraphInterrupt` 用 try/except 接，再 `Command(resume=...)` 恢复；异步 ainvoke 不抛、返回中断点状态。
- **过渡**："作业 + 预告。"

#### 4.6 进阶 + 作业（33-35min）

- **口播**："进阶玩法：用 with_structured_output 生成审批工单——但别放在中断点（重放会重复调 LLM），讲义第 9 节有。"
- **动作**：讲义实验 1-4（触发审批 / 批准 / 拒绝 / 观察 LangSmith）。
- **卡点**：无。
- **过渡**："下一课砖 7：工程化——从能跑到能上线。"

---

## 5. 板书设计

```
手术签字：agent=住院医，删数据=动刀，人类签字=interrupt/resume（签字不进病历正文）

图结构：
START → agent ─无tool_call→ END
          ├普通工具→tools→回agent
          └高危工具(delete_data)→human_approval(interrupt暂停)
                                    ├批准→执行→回agent
                                    └拒绝→注入"被拒"ToolMessage→回agent

中断事件链：
interrupt(payload) → RUN_FINISHED{outcome:{type:"interrupt",interrupts:[...]}}
  → 前端 onRunFinishedEvent → ApprovalCard → runAgent({resume:[{interruptId,status,payload}]})
  → 后端 Command(resume=payload)

三个硬纪律：checkpointer 硬前提 / interrupt 前无副作用 / 两个 flag 开对
```

---

## 6. 演示脚本（录课前跑通，按序执行）

| # | 命令 / 操作 | 预期输出 | 讲评要点 |
|---|---|---|---|
| 1 | 默认 flag + 发"删数据" | 前端**无**审批卡 | 默认陷阱，制造悬念 |
| 2 | 开两个 flag + 再发 | 橙色审批卡出现 | 见证 flag 的作用 |
| 3 | 点批准 | "已删除数据：演示数据" | 批准路径 |
| 4 | 再发 + 点拒绝 | agent 改口未删除 | 拒绝路径 + sentinel |
| 5 | LangSmith | human_approval 节点中断+恢复 | 可观测性 |

**排障清单**：① 前端无卡片 → 检查两个 flag；② TS 类型报错 → ResumeEntry 用 interruptId/status/payload；③ 图走不到 human_approval → 提示词写死"必须调 delete_data 工具"；④ interrupt 报错 → 确认 checkpointer。

---

## 7. 作业与预告

- **作业**：讲义实验 1-4，自查清单全勾。
- **思考题**：interrupt 前代码为什么必须确定性？ResumeEntry 三字段分别是什么？
- **预告**：砖 7 工程化——重试/错误隔离/日志/兜底 + 测试金字塔 + Docker 一键起，从"能跑"到"能上线"。

---

## 8. 录后回写（录完如实填写）

- **实际耗时**：____ 分钟（计划 35）
- **最容易卡住的一点**：____（候选：两个 flag / ResumeEntry 字段 / 重放副作用 / 模型不调工具）
- **演示翻车或临时发挥**：____（如默认无卡片的悬念演示）
- **下次改进**：____

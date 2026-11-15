"""砖 6：人机协同（Human-in-the-Loop，HITL）—— 关键操作前暂停等人批准。

> 自学区在前（自学者按顺序读），授课区垫底（录课用，自学可跳过）。

## 1. 一句话导读

砖 5 的 supervisor 把"谁来做"接管了，但所有执行都是 agent 自主的——没有"人"。
真实业务里删库、发邮件、转账这类高危动作必须有人类拍板。砖 6 给这类动作加一道
"人工闸门"：agent 一旦要动高危工具，图就**暂停**，把待执行的操作推到前端等人点
"批准/拒绝"，人拍板后才继续或换方案。

## 2. 心智模型：手术前的"家属签字"

agent 像住院医，能开检查、写方案；但动刀（删数据）前必须把手术同意书递给家属
（人类）签字。签了才动刀，拒签就改用保守方案。签字动作本身不进病历正文，
但决定了后续走向——这就是 interrupt / resume。

## 3. 图结构（一张图看懂）

```
START → agent（决定调哪个工具）
          ├─ 无 tool_call            → END
          ├─ 普通工具（calculator） → tools 节点执行 → 回到 agent
          └─ 高危工具（delete_data）→ human_approval（interrupt 暂停等人）
                                            ├─ 批准 → 执行 delete_data → 回到 agent
                                            └─ 拒绝 → 注入"被拒"ToolMessage → 回到 agent
```

三个关键机制（LangGraph 官方 HITL 写法）：
- **interrupt(payload)**：在节点里调用会**暂停整张图**，payload（结构化 dict）推给前端
- **Command(resume=value)**：前端用户操作后传回，图从中断点恢复，interrupt 的返回值就是 value
- **checkpointer 是硬前提**：中断点必须落库才能恢复（延续砖 3 的记忆机制），无记忆的图调 interrupt 直接报错

## 4. 本砖最重要的工程纪律：中断节点里 interrupt 之前的代码必须确定性

resume 时图会**从中断节点重新开始执行**（interrupt 之前的代码再跑一遍）。如果那段
代码有副作用（比如又调一次 LLM、写一次库），每次恢复都会重复执行——隐蔽且难查。
砖 6 的 human_approval 节点在 interrupt 之前**只做"读 state"**（取出高危工具调用），
纯确定性、零副作用，安全。这也是为什么本砖没在中断点用 with_structured_output
（进阶玩法见第 9 节）。

## 5. 事件如何流到前端（全链路）

```
agent 调 delete_data
  → route 路由到 human_approval 节点
  → interrupt(payload) 暂停
  → ag-ui-langgraph 把 LangGraph Interrupt 转成标准 AG-UI 中断：
       RUN_FINISHED 事件携带 outcome={type:"interrupt", interrupts:[{id, message, ...}]}
       （关键配置：LangGraphAgent 必须 enable_legacy_on_interrupt_event=False +
        emit_interrupt_outcome=True，否则前端收不到结构化中断，见踩坑②）
  → 前端 ApprovalCard 通过 agent.subscribe({ onRunFinishedEvent }) 拿到 interrupts
  → 渲染审批卡（message + 批准/拒绝按钮 + 备注框）
  → 点击后 agent.runAgent({ resume: [{ interruptId, status, payload }] })
  → 后端 ag-ui-langgraph 把 resume 转成 Command(resume=payload)
  → human_approval 节点拿到 decision 继续执行（批准）或换方案（拒绝）
```

## 6. 逐文件导读（分级）

| 级别 | 文件 | 干什么 |
|---|---|---|
| ★★★ 必读 | `graphs/brick_06_human_in_the_loop.py` | interrupt 节点 + 审批分支 + 拒绝换方案 + 结构化 payload |
| ★★ 建议 | `frontend/app/approval-card.tsx` | 消费中断事件 + 渲染审批卡 + resume 回传 |
| ★★ 建议 | `app/main.py` 的 hitl_agent 配置段 | LangGraphAgent 两个中断相关 flag 的含义 |
| ★ 了解 | `frontend/app/api/copilotkit/[[...slug]]/route.ts` | 三方同名约束新增 hitl_agent 键 |

## 7. 动手实验

1. **触发审批**：把 `frontend/app/providers.tsx` 的 `agentId` 改成 `"hitl_agent"`，
   重启前端，发"把演示数据删掉" → 后端在 human_approval 暂停 → 前端弹出橙色审批卡。
2. **批准**：点"批准执行" → 卡片消失，对话流出现"已删除数据：演示数据"且 agent 给出后续回复。
   （真实验收可看后端日志或 `tests` 里 `_deleted_log` 断言——批准才真正执行）
3. **拒绝**：再发一次删除请求，点"拒绝" → agent 收到"被拒"信号，改口"已取消删除，改向你说明…"，
   且演示数据**没有**被删。
4. **观察 LangSmith**：砖 6 的 run 会显示一个中断点（graph 在 human_approval 节点暂停，
   恢复后从断点继续）——这是 checkpointer 落库的痕迹。

## 8. 踩坑记录（本砖实测踩到的 6 个）

**① ResumeEntry 的字段名不是直觉那套**。AG-UI 协议里恢复一个中断的格式是
`{ interruptId, status: "resolved" | "cancelled", payload }`——**不是** `{ id, value,
approved }`。前端写错直接导致 TS 类型报错（`ResumeEntry` 缺 `interruptId`/`status`）。
`status="resolved"` 时 `payload` 作为 interrupt 返回值；`status="cancelled"` 时
ag-ui-langgraph 改发 sentinel 字典（后端 `decision.get("approved")` 为 None → 走拒绝分支）。

**② LangGraphAgent 默认不向前端发结构化中断**。默认 `enable_legacy_on_interrupt_event=True`
（发 legacy 的 on_interrupt CustomEvent）+ `emit_interrupt_outcome=False`（RUN_FINISHED
不带 outcome）。前端 `onRunFinishedEvent` 拿不到 `interrupts`。必须显式设
`enable_legacy_on_interrupt_event=False` + `emit_interrupt_outcome=True`（见 main.py
hitl_agent 段注释）。这是 ag-ui-langgraph 的"兼容老客户端"默认，新项目应关掉。

**③ interrupt 重放会重跑中断节点**。resume 时 human_approval 从头再跑一遍，所以
interrupt 之前的代码必须无副作用。本砖在 interrupt 前只"读 state"，安全。

**④ checkpointer 是 interrupt 的硬前提**。无记忆的图（或没传 checkpointer）调
interrupt 会直接报错——中断点必须落库。本砖 `build_graph` 强制 `checkpointer or
InMemorySaver()`，测试也用 InMemorySaver 验证中断可恢复。

**⑤ 测试 interrupt 的标准范式**：同步 `graph.invoke` 跑到中断会抛 `GraphInterrupt`，
用 `try/except` 接住；然后 `graph.invoke(Command(resume={...}), config)` 恢复。异步
`ainvoke` 则不抛、返回到中断点的状态。本砖测试 `test_*.py` 用的就是这套。

**⑥ 模型会"理解"HITL 却不直接调工具**。实测 deepseek-chat 收到"删除"请求时，
有时只回文字"需要你审批"而不调用 delete_data 工具——导致图没走到 human_approval。
修复是把 `AGENT_PROMPT` 写死"凡是删除请求【必须调用 delete_data 工具】，图会暂停等人
审批，不要自己在文字里说需要审批"。提示词要替模型把"该调工具"这一步钉死。

## 9. 进阶：with_structured_output 生成审批表单数据

规划提到"结构化输出用于生成审批表单数据"。本砖的审批 payload 已经是结构化 dict
（action/args/risk/message），前端直接渲染成表单字段即可。若想让 agent **自动把用户
意图整理成更友好的工单**，可在调用高危工具前用 `model.with_structured_output(Schema)`
生成摘要——但**别放在 interrupt 中断点之前**（重放会重复调 LLM）。独立示例：

```python
from pydantic import BaseModel, Field

class DeleteOrder(BaseModel):
    target: str = Field(description="要删除的数据标识")
    risk: str = Field(description="风险等级 high/medium/low")
    human_summary: str = Field(description="给审批人看的一句话说明")

# 在 agent 节点里（非中断点）先结构化意图，再把结果作为 delete_data 的 args
order = model.with_structured_output(DeleteOrder).invoke("删掉演示数据")
# order.target / order.human_summary 即审批卡展示内容
```

要点：**结构化输出放在图的正常节点里（不紧邻 interrupt），避免重放副作用**。

## 10. 自查清单

- [ ] 说得出 interrupt / resume 各自做什么、为什么必须配 checkpointer
- [ ] 为什么中断节点里 interrupt 之前的代码必须确定性（重放机制）
- [ ] 前端怎么拿到中断：onRunFinishedEvent 的 outcome==="interrupt" 取 interrupts
- [ ] resume 回传的 ResumeEntry 三个字段分别是什么
- [ ] LangGraphAgent 哪两个 flag 决定前端能否收到结构化中断
- [ ] 拒绝路径：前端发 cancelled → 后端走哪个分支（sentinel 字典 → decision.get 为 None）

---

## 授课区（录课用）

**课时信息**：第 7 课 · 约 35 分钟 · 前置：砖 3（checkpointer）、砖 2（工具/ReAct）

**课时大纲**：
1. (4min) 开场：为什么 agent 不能自己删库——手术签字心智模型
2. (6min) 图结构走读：agent / tools / human_approval 三节点与路由
3. (7min) interrupt 机制：暂停、payload、resume、checkpointer 硬前提
4. (6min) 后端→前端事件链：ag-ui-langgraph 的标准 interrupt 配置（踩坑②）
5. (6min) 前端 ApprovalCard：订阅中断、渲染卡片、resume 回传（踩坑①字段）
6. (4min) 实测：批准→执行 / 拒绝→换方案；LangSmith 看中断点
7. (2min) 进阶：with_structured_output 生成审批工单（不在中断点）

**演示清单**（录课前跑通一遍）：
- [ ] providers.tsx 改 agentId="hitl_agent"，发"把演示数据删掉"
- [ ] 前端弹出橙色审批卡（message 含操作/目标/原因）
- [ ] 点批准 → "已删除数据：演示数据"出现
- [ ] 再发一次，点拒绝 → agent 改口未删除
- [ ] LangSmith：run 在 human_approval 节点显示中断+恢复

**录课提示**：踩坑②（LangGraphAgent 默认不发结构化中断）是最好教的"默认陷阱"——
先演示默认配置下前端收不到卡片，再开 flag 见证卡片出现。下一块砖（砖 7 工程化）
会补集成测试、evals、Docker 化与部署。
"""

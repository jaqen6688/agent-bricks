"use client";

/* 【砖 6 新增】人工审批卡：HITL（人机协同）的前端落点。
 *
 * 后端链路：supervisor/agent 决定调用高危工具 → human_approval 节点 interrupt(payload) 暂停
 *   → ag-ui-langgraph 把 LangGraph 的 Interrupt 转成 AG-UI Interrupt 事件（带 id + message）
 *   → CopilotKit runtime 收到后把这次 run 标记为"中断"（RUN_FINISHED，outcome=interrupt）
 *
 * 本组件（基于 @ag-ui/client 的 agent 实例）：
 *   1. agent.subscribe({ onRunFinishedEvent }) 监听——当 outcome==="interrupt" 时，
 *      从 params.interrupts 拿到所有未解决的审批请求（含 id 和 message）
 *   2. 渲染卡片：展示后端给的"人类可读操作说明"，提供批准/拒绝按钮 + 备注框
 *   3. 点击后 agent.runAgent({ resume: [{ id, value: {approved, comment} }] }) ——
 *      前端把人的决定发回；ag-ui-langgraph 转成 LangGraph 的 Command(resume=value)，
 *      图从中断点恢复，human_approval 节点拿到 decision 继续执行或换方案
 *
 * 注意：本组件只订阅 hitl_agent（三方同名约束：route.ts 键名 = 后端 LangGraphAgent name
 * = 这里）。要体验砖 6，把 providers.tsx 的 agentId 改成 "hitl_agent" 即可。
 */

import { useEffect, useState } from "react";

import { useAgent } from "@copilotkit/react-core/v2";

// AG-UI 的 Interrupt 类型（@ag-ui/client 重导出了 @ag-ui/core 的类型）
type Interrupt = {
  id: string;
  message?: string;
  reason?: string;
  metadata?: { langgraph?: { raw?: unknown } };
};

const AGENT_ID = "hitl_agent";

export function ApprovalCard() {
  const { agent } = useAgent({ agentId: AGENT_ID });
  // 当前待审批的中断列表（一张卡对应一个仍未解决的中断）
  const [interrupts, setInterrupts] = useState<Interrupt[]>([]);
  const [comment, setComment] = useState("");

  useEffect(() => {
    if (!agent) return;
    const { unsubscribe } = agent.subscribe({
      // run 结束时：如果是被 interrupt 暂停的，把中断列表交给前端；否则清空
      onRunFinishedEvent: (params: unknown) => {
        const p = params as { outcome?: string; interrupts?: Interrupt[] };
        if (p.outcome === "interrupt" && p.interrupts) {
          setInterrupts(p.interrupts);
        } else {
          setInterrupts([]);
        }
      },
    });
    return unsubscribe;
  }, [agent]);

  if (!interrupts.length) return null;

  // 把人的决定发回后端（批准/拒绝都对每个待审批中断回同一个决定）
  async function respond(approved: boolean) {
    if (!agent) return;
    // AG-UI 的 ResumeEntry 结构：interruptId + status(resolved/cancelled) + payload
    //   - status="resolved"：ag-ui-langgraph 把 payload 作为 interrupt() 的返回值
    //     → 后端 human_approval 节点拿到 {approved, comment}
    //   - status="cancelled"：ag-ui-langgraph 发回 sentinel 字典
    //     → 后端 decision.get("approved") 为 None，走拒绝分支
    const payload = { approved, comment };
    const status: "resolved" | "cancelled" = approved ? "resolved" : "cancelled";
    const resume = interrupts.map((it) => ({
      interruptId: it.id,
      status,
      payload,
    }));
    setInterrupts([]); // 先清空，避免重复点击
    setComment("");
    // runAgent 带上 resume：ag-ui-langgraph 会转成 Command(resume=...) 恢复图
    await agent.runAgent({ resume });
  }

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: 8,
        padding: 12,
        margin: "0 8px 8px",
        borderRadius: 8,
        background: "rgba(234,88,12,0.08)",
        border: "1px solid rgba(234,88,12,0.35)",
      }}
    >
      {interrupts.map((it) => (
        <div
          key={it.id}
          style={{ display: "flex", flexDirection: "column", gap: 6 }}
        >
          <div style={{ fontWeight: 700, color: "#c2410c" }}>⚠️ 需要你确认</div>
          {/* message 里含换行，用 pre-wrap 保留排版 */}
          <pre
            style={{
              margin: 0,
              whiteSpace: "pre-wrap",
              fontFamily: "inherit",
              fontSize: 13,
              color: "#7c2d12",
            }}
          >
            {it.message ?? it.reason ?? "（无操作说明）"}
          </pre>
        </div>
      ))}

      <input
        value={comment}
        onChange={(e) => setComment(e.target.value)}
        placeholder="备注（可选，会传给 agent）"
        style={{
          padding: "6px 8px",
          borderRadius: 6,
          border: "1px solid rgba(234,88,12,0.3)",
          fontSize: 13,
        }}
      />
      <div style={{ display: "flex", gap: 8 }}>
        <button
          onClick={() => respond(true)}
          style={{
            flex: 1,
            padding: "8px 0",
            borderRadius: 6,
            border: "none",
            background: "#16a34a",
            color: "white",
            fontWeight: 600,
            cursor: "pointer",
          }}
        >
          批准执行
        </button>
        <button
          onClick={() => respond(false)}
          style={{
            flex: 1,
            padding: "8px 0",
            borderRadius: 6,
            border: "none",
            background: "#dc2626",
            color: "white",
            fontWeight: 600,
            cursor: "pointer",
          }}
        >
          拒绝
        </button>
      </div>
    </div>
  );
}

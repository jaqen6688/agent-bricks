"use client";

/* 【砖 5 新增】handoff 指示条：显示"当前在哪个 agent 手里"。
 *
 * 数据源：AG-UI 事件流。后端 supervisor 图每次调度决策会发：
 *   1. STEP_STARTED 事件（LangGraph 节点开始，name=节点名）
 *      —— AG-UI 适配层自动转发，前端由此知道当前活跃节点
 *   2. CustomEvent(name="handoff", value={from,to,reason})
 *      —— 后端 dispatch_custom_event 手动发出，带调度理由
 *
 * 消费方式：useAgent() 拿到 AG-UI agent 实例 → agent.subscribe({...})
 * 订阅事件回调（@ag-ui/client 的标准订阅接口）。
 * 完整的 generative UI 定制（把事件渲染进消息气泡）留给砖 8。
 */
import { useEffect, useState } from "react";

import { useAgent } from "@copilotkit/react-core/v2";

// 节点名 → 展示名（中文名对学员友好；没登记的节点显示原名）
const NODE_LABELS: Record<string, string> = {
  supervisor: "调度员",
  expert_chat: "问答专家",
  expert_tools: "工具专家",
  expert_rag: "检索专家",
};

// 后端 agentId（三方同名约束的第三处：route.ts 键名 = 后端 LangGraphAgent name = 这里）
const AGENT_ID = "supervisor_agent";

export function HandoffBadge() {
  const { agent } = useAgent({ agentId: AGENT_ID });
  const [currentNode, setCurrentNode] = useState<string | null>(null);
  const [lastHandoff, setLastHandoff] = useState<string | null>(null);

  useEffect(() => {
    if (!agent) return;
    const { unsubscribe } = agent.subscribe({
      // 节点开始：显示当前专家（只在我们的节点名上触发）
      onStepStartedEvent: ({ event }) => {
        const name = event.stepName ?? "";
        if (name === "supervisor" || name.startsWith("expert_")) setCurrentNode(name);
      },
      // 整轮结束：清空"当前专家"
      onRunFinishedEvent: () => setCurrentNode(null),
      onRunErrorEvent: () => setCurrentNode(null),
      // 调度事件：显示 handoff 轨迹（value 是后端 {from,to,reason} 对象）
      onCustomEvent: ({ event }) => {
        if (event.name === "handoff") {
          const v = event.value as { from?: string; to?: string; reason?: string };
          const label = (n?: string) => NODE_LABELS[n ?? ""] ?? n ?? "?";
          setLastHandoff(`${label(v.from)} → ${label(v.to)} · ${v.reason ?? ""}`);
        }
      },
    });
    return unsubscribe;
  }, [agent]);

  const current = currentNode ? (NODE_LABELS[currentNode] ?? currentNode) : null;
  if (!current && !lastHandoff) return null;

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: 4,
        padding: "8px 12px",
        margin: "0 8px 8px",
        borderRadius: 8,
        background: "rgba(59,130,246,0.08)",
        border: "1px solid rgba(59,130,246,0.25)",
        fontSize: 13,
      }}
    >
      {current && (
        <div style={{ fontWeight: 600, color: "#1d4ed8" }}>
          当前处理中：{current}
        </div>
      )}
      {lastHandoff && (
        <div style={{ color: "#64748b" }}>上次调度：{lastHandoff}</div>
      )}
    </div>
  );
}

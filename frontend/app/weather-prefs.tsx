"use client";

/* 【砖 8 新增】共享 state：前端表单作为 agent 的输入源（双向同步的另一半）。
 *
 * 砖 8 打通两个方向，weather-card.tsx 负责"后端 → 前端"（工具结果→卡片），
 * 本组件负责"前端 → 后端"（表单参数→agent 上下文）：
 *
 *   1. useAgentContext({description, value})：把表单值注册成 AG-UI context。
 *      ag-ui-langgraph 适配层接收后写入 state["ag-ui"]["context"]，
 *      砖 8 的 agent 节点读出来注入提示词，让用户选的城市/单位成为工具参数。
 *      ✅ 这就是"前端表单作为 agent 输入源"。
 *
 *   2. agent.subscribe({onStateSnapshotEvent})：订阅图回写的 weather_prefs，
 *      在页面上显示"agent 当前看到的偏好"。
 *      ✅ 这就是 STATE_SNAPSHOT 事件驱动的"后端 → 前端"状态同步（和卡片不同，
 *         这里同步的是普通 state 字段而非工具结果）。
 *
 * 注意：v2 已移除 useCoAgent，共享 state 的标准做法就是 useAgentContext（写）+ 订阅
 * onStateSnapshotEvent（读），两者配合实现双向。
 */
import { useEffect, useState } from "react";

import { useAgent, useAgentContext } from "@copilotkit/react-core/v2";

const AGENT_ID = "genui_agent";

export function WeatherPrefs() {
  const [city, setCity] = useState("北京");
  const [unit, setUnit] = useState("C");

  // 把表单值作为 context 注册给 agent。value 传对象即可，CopilotKit 会 JSON.stringify；
  // description="weather_prefs" 是约定好的键，后端 _parse_prefs 按它来解析。
  useAgentContext({
    description: "weather_prefs",
    value: { city, unit },
  });

  // 读回显：订阅 STATE_SNAPSHOT，拿 agent 回写的 weather_prefs
  const { agent } = useAgent({ agentId: AGENT_ID });
  const [seen, setSeen] = useState<{ city: string; unit: string } | null>(null);
  useEffect(() => {
    if (!agent) return;
    const { unsubscribe } = agent.subscribe({
      onStateSnapshotEvent: ({ event }) => {
        const snapshot = event.snapshot as { weather_prefs?: { city: string; unit: string } };
        if (snapshot?.weather_prefs?.city) setSeen(snapshot.weather_prefs);
      },
    });
    return unsubscribe;
  }, [agent]);

  return (
    <div className="mx-2 mb-2 rounded-lg border border-emerald-200 bg-emerald-50/60 p-3 text-sm">
      <div className="mb-2 font-semibold text-emerald-800">🌤️ 天气偏好（砖 8 共享 state）</div>
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-1 text-emerald-700">
          城市
          <input
            value={city}
            onChange={(e) => setCity(e.target.value)}
            placeholder="输入城市"
            className="w-24 rounded border border-emerald-300 px-2 py-1 text-sm"
          />
        </label>
        <label className="flex items-center gap-1 text-emerald-700">
          单位
          <select
            value={unit}
            onChange={(e) => setUnit(e.target.value)}
            className="rounded border border-emerald-300 px-2 py-1 text-sm"
          >
            <option value="C">摄氏度 °C</option>
            <option value="F">华氏度 °F</option>
          </select>
        </label>
      </div>
      <div className="mt-2 text-xs text-emerald-600">
        {seen
          ? `✓ agent 已感知偏好：${seen.city} · °${seen.unit}（改表单后再问天气，它会用新值）`
          : "在上方改城市/单位，然后问天气——表单值会作为 context 传给 agent"}
      </div>
    </div>
  );
}

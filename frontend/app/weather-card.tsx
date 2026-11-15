"use client";

/* 【砖 8 新增】Generative UI 的核心：把工具的"结构化结果"渲染成 React 组件。
 *
 * 前面几砖，工具结果（TOOL_CALL_RESULT）在聊天里只是灰色文字（"北京晴 20°C"）。
 * 砖 8 让后端 get_weather 返回一段 JSON 字符串，这里注册一个"同名渲染器"：
 * CopilotKit 看到工具调用名匹配，就把这段 UI 交给聊天区内联渲染——Agent 不只回文字，
 * 还能"生成界面"。这就是 CopilotKit 说的 Generative UI / tool-based UI。
 *
 * 数据通路（复习，见 brick_08_generative_ui.py 文件头）：
 *   后端 get_weather 返回 JSON 字符串 → AG-UI TOOL_CALL_RESULT 事件 → CopilotKit
 *   → 本组件的 render({status, parameters, result}) → JSON.parse(result) → 卡片
 *
 * 三方同名约束：这里的 name="get_weather" 必须和后端 @tool 的函数名一致，
 * agentId="genui_agent" 必须和后端 LangGraphAgent name / route.ts 键名一致。
 */
import { useRenderTool } from "@copilotkit/react-core/v2";
import { z } from "zod";

// 工具参数的 zod schema：定义 render 回调里 parameters 的类型形状。
// 与后端 get_weather(city, unit) 的签名对应。
const weatherParams = z.object({
  city: z.string(),
  unit: z.string().optional(),
});

// 后端工具返回的 JSON 结构（result 字符串 parse 后的形状）。
type WeatherResult = {
  city: string;
  temperature: number;
  unit: string;
  condition: string;
  icon: string;
  humidity: number;
  wind: string;
  tip: string;
};

const AGENT_ID = "genui_agent";

export function WeatherCard() {
  // 注册 get_weather 的渲染器：这是"工具名 → 组件"的映射，无可见 UI（纯注册 hook）
  useRenderTool(
    {
      name: "get_weather",
      parameters: weatherParams,
      agentId: AGENT_ID,
      render: ({ status, parameters, result }) => {
        // 工具生命周期三态：inProgress（参数还在生成）/ executing（执行中）/ complete（有结果）
        if (status !== "complete") {
          return (
            <div className="my-2 rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-sm text-sky-700">
              ⏳ 正在查询 {parameters.city || "…"} 的天气…
            </div>
          );
        }

        // result 是字符串，parse 成结构化对象再渲染——这就是"生成界面"的数据源
        let data: WeatherResult;
        try {
          data = JSON.parse(result) as WeatherResult;
        } catch {
          return (
            <div className="my-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600">
              天气数据解析失败
            </div>
          );
        }

        return (
          <div className="my-2 max-w-sm overflow-hidden rounded-xl border border-sky-200 bg-gradient-to-br from-sky-50 to-white shadow-sm">
            {/* 卡片头：城市 + 大字温度 + 天气图标 */}
            <div className="flex items-center justify-between px-4 pt-3">
              <div>
                <div className="text-sm font-medium text-sky-700">{data.city}</div>
                <div className="text-3xl font-bold text-slate-800">
                  {data.temperature}°{data.unit}
                </div>
              </div>
              <div className="text-4xl" aria-hidden>
                {data.icon}
              </div>
            </div>
            {/* 卡片体：天气状况 + 湿度 + 风力 */}
            <div className="grid grid-cols-3 gap-2 px-4 py-3 text-center text-xs">
              <div>
                <div className="text-slate-400">天气</div>
                <div className="font-medium text-slate-700">{data.condition}</div>
              </div>
              <div>
                <div className="text-slate-400">湿度</div>
                <div className="font-medium text-slate-700">{data.humidity}%</div>
              </div>
              <div>
                <div className="text-slate-400">风力</div>
                <div className="font-medium text-slate-700">{data.wind}</div>
              </div>
            </div>
            {/* 卡片脚：温馨提示 */}
            <div className="border-t border-sky-100 bg-sky-50/60 px-4 py-2 text-xs text-sky-700">
              💡 {data.tip}
            </div>
          </div>
        );
      },
    },
    [],
  );

  return null; // 纯注册 hook，组件本身不渲染任何东西
}

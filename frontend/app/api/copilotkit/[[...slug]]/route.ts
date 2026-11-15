/* 【砖 3 更新】CopilotKit Runtime 路由（Next.js 服务端）
 *
 * 角色：前端和后端之间的"中转站"。
 *   聊天组件(CopilotSidebar) → 本路由(/api/copilotkit) → 后端 AG-UI 端点(/agui)
 *
 * 为什么不直连后端？CopilotRuntime 提供线程管理、agent 注册表等能力，
 * 前端组件只认识 Runtime，不直接认识我们的 FastAPI。
 *
 * 平时不需要动这个文件。唯一要记住的：agents 里的键名必须和后端
 * LangGraphAgent(name=...) 一致（三方同名约束，providers.tsx 的 agentId 是第三处）。
 */
import { HttpAgent } from "@ag-ui/client";
import { CopilotRuntime, createCopilotRuntimeHandler } from "@copilotkit/runtime/v2";

// 后端 FastAPI 的 AG-UI 端点（agent-bricks backend）
const agentUrl = process.env.AGENT_BACKEND_URL || "http://localhost:8000/agui";

const runtime = new CopilotRuntime({
  agents: {
    // agent 注册表：键名与后端 LangGraphAgent(name=...) 保持一致（三方同名约束）
    // 所有历史 agent 都保留在这里，改 providers.tsx 的 agentId 即可切换对比
    supervisor_agent: new HttpAgent({ url: agentUrl }), // 砖 5：多 Agent 调度（主端点 /agui）
    rag_agent: new HttpAgent({ url: `${agentUrl}-rag` }), // 砖 4：记忆 + 检索（/agui-rag）
    hitl_agent: new HttpAgent({ url: `${agentUrl}-hitl` }), // 砖 6：人机协同，高危操作前审批（/agui-hitl）
    genui_agent: new HttpAgent({ url: `${agentUrl}-genui` }), // 砖 8：Generative UI，结构化天气结果→卡片（/agui-genui）
    tools_agent: new HttpAgent({ url: `${agentUrl}-tools` }), // 砖 2：工具调用（/agui-tools）
    chat_agent: new HttpAgent({ url: `${agentUrl}-chat` }), // 砖 1：最小 agent
    echo_agent: new HttpAgent({ url: `${agentUrl}-echo` }), // 砖 0：echo
  },
  // 单机学习环境：开放 threads 访问（多用户部署时应改用 identifyUser 按用户隔离）
  threads: { access: "open" },
});

const handler = createCopilotRuntimeHandler({
  runtime,
  basePath: "/api/copilotkit",
});

export const GET = handler;
export const POST = handler;
export const PATCH = handler;
export const DELETE = handler;

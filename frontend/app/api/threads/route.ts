/* 【砖 3 新增】会话列表代理：前端 → /api/threads → 后端 GET /threads
 *
 * 角色和 /api/copilotkit 一样是"中转站"：前端代码永远只认识同源的 /api 路径，
 * 真正的后端地址（AGENT_BACKEND_URL）只在服务端读取，浏览器看不到。
 * 后端 /threads 读的是 Postgres checkpointer 里的会话存档（重启不丢）。
 */
export async function GET() {
  const backend = process.env.AGENT_BACKEND_URL || "http://localhost:8000";
  try {
    const res = await fetch(`${backend}/threads`);
    if (!res.ok) {
      return Response.json({ threads: [], error: `后端返回 ${res.status}` }, { status: 200 });
    }
    return Response.json(await res.json());
  } catch {
    // 后端没起：返回空列表而不是报错，让页面能正常渲染（会话面板显示"还没有历史会话"）
    return Response.json({ threads: [], error: "后端不可达" }, { status: 200 });
  }
}

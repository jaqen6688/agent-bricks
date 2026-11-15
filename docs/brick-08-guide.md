# 砖 8：前端进阶——Generative UI（Agent 生成界面）

> 自学区在前（自学者按顺序读），授课区垫底在文末（录课用，自学可跳过）。
> 用词约定：全项目统一"砖/砌砖"。老砖只能看、不复用——本砖是独立副本改造。

---

## 自学区

### 1. 这块砖解决什么问题

前面七块砖，Agent 的所有输出都是**文字**（顶多带个工具调用的灰色文字）。但真正好用的
AI 产品，Agent 会"生成界面"：问天气弹出一张天气卡片，问数据画出一张图表，而不是甩你
一段 JSON 或文字。这块砖就干这件事——让 Agent 的输出从"文本"升级成"React 组件"。

同时补上另一半：**双向同步**。前几砖是"人打字 → agent 回话"的单向流；砖 8 让页面上的
表单（城市、温度单位）直接成为 agent 的输入源，agent 又能把"我看到的偏好"回写回页面。
前端和 agent 共享一份状态，这才是 CoAgent（协作式 Agent）的完整形态。

### 2. 心智地图：两条数据通道

砖 8 的本质是打通两条之前没走过的路，一张图看懂：

```
【通道 A：后端 → 前端，生成界面】
  agent 调 get_weather（返回结构化 JSON 字符串）
    → AG-UI 的 TOOL_CALL_RESULT 事件
    → 前端 useRenderTool("get_weather") 注册的渲染器
    → JSON.parse → 天气卡片组件（内联在聊天气泡里）

【通道 B：前端 → 后端 → 前端，双向同步】
  表单 城市=上海/单位=F
    → useAgentContext({description:"weather_prefs", value:{...}})
    → AG-UI RunAgentInput.context
    → ag-ui-langgraph 适配层写入 state["ag-ui"]["context"]
    → agent 节点读出来注入提示词（agent"感知"到表单值）
    → agent 回写 state["weather_prefs"]
    → AG-UI STATE_SNAPSHOT 事件
    → 前端 onStateSnapshotEvent 订阅 → 页面显示"agent 已感知偏好"
```

一句话记忆：**结构化工具结果 → 卡片（A）；表单 context → agent → state 回显（B）**。

### 3. 关键概念（零基础也能懂）

- **Generative UI**：Agent 不直接画界面，而是调用一个"前端认识的工具"，前端按工具名把结果
  渲染成组件。工具是"协议"，组件是"表现"——后端不碰 React，前后端通过工具名解耦。
- **`useRenderTool`**：CopilotKit v2 的 hook，注册"工具名 → 渲染函数"的映射。渲染函数收到
  `status`（inProgress/executing/complete）、`parameters`（工具参数）、`result`（工具结果字符串）。
- **`useAgentContext`**：v2 的 hook，把一段数据登记成 AG-UI context，随每次请求发给后端。
  注意它是**全局**的（无 agentId 参数），当前页面所有 agent 请求都会带上——本项目主力
  supervisor 的图没有 `ag-ui` 键，这段 context 会被适配层过滤掉，所以无副作用（见踩坑⑤）。
- **`STATE_SNAPSHOT`**：AG-UI 的状态事件。图的自定义 state 字段（这里是 `weather_prefs`）
  会自动出现在快照里发给前端，前端订阅 `onStateSnapshotEvent` 即可读。
- **v2 没有 `useCoAgent`**：v1 时代的 `useCoAgent` 在 v2 已废弃。共享 state 的标准做法就是
  `useAgentContext`（写）+ `onStateSnapshotEvent`（读）组合。

### 4. 消息流向（全链路复习）

```
前端 WeatherPrefs 表单（改城市/单位）
  → useAgentContext 写入 context
  → CopilotSidebar（agentId=genui_agent）发消息
  → /api/copilotkit（route.ts：genui_agent → HttpAgent(/agui-genui)）
  → AG-UI SSE → FastAPI main.py /agui-genui
  → ag-ui-langgraph 把 context 写进 state["ag-ui"]["context"]
  → brick_08 图 agent 节点：_parse_prefs 读偏好 → 注入提示词 → LLM 决定调 get_weather
  → ToolNode 执行 get_weather（返回结构化 JSON）
  → TOOL_CALL_RESULT + STATE_SNAPSHOT 事件原路返回
  → 前端 weather-card.tsx 渲染卡片 / weather-prefs.tsx 显示"agent 已感知"
```

### 5. 逐文件分级导读

| 级别 | 文件 | 作用 |
|---|---|---|
| ★★★ 必读 | `backend/app/graphs/brick_08_generative_ui.py` | 后端核心：结构化工具 + 自定义 State（`ag-ui` 键）+ context 解析 + state 回写 |
| ★★★ 必读 | `frontend/app/weather-card.tsx` | 前端核心 A：`useRenderTool` 把工具结果渲染成天气卡片 |
| ★★★ 必读 | `frontend/app/weather-prefs.tsx` | 前端核心 B：表单 → `useAgentContext`，订阅 `STATE_SNAPSHOT` 回显 |
| ★★ 建议 | `backend/app/main.py` | 新增 `/agui-genui` 端点注册（第 8 块对照砖） |
| ★★ 建议 | `frontend/app/api/copilotkit/[[...slug]]/route.ts` | agents 注册表新增 `genui_agent`（三方同名约束） |
| ★ 了解 | `frontend/app/page.tsx` | 挂载 WeatherPrefs + WeatherCard |
| ★ 了解 | `backend/tests/test_brick_08_generative_ui.py` | 零 token 测试：结构化结果/context 解析/state 回显/ReAct 循环 |

### 6. 动手实验

1. **体验生成界面**：把 `frontend/app/providers.tsx` 的 `agentId` 从 `supervisor_agent` 改成
   `genui_agent`，重启前端，在天气偏好表单填"上海"、选"华氏度"，然后问"今天天气怎么样"。
   应看到聊天区内联渲染出一张天气卡片（大字温度、图标、湿度、风力、提示）。
2. **验证双向同步**：改完表单后，卡片上方会显示"agent 已感知偏好：上海 · °F"——这来自
   `STATE_SNAPSHOT`，证明表单值真的进了 agent 的 state。
3. **感受解耦**：在 weather-card.tsx 里把卡片配色从 sky 改成 emerald，刷新——后端代码一行没动，
   卡片样式就变了。这就是"工具做协议、前端做表现"的好处。
4. **跑测试**：`cd backend && uv run pytest tests/test_brick_08_generative_ui.py -v`，
   看 5 个零 token 用例如何覆盖两条数据通道。
5. **看事件流**：用排障脚本打 `/agui-genui`，在事件流里找 `TOOL_CALL_RESULT`（结构化 JSON）
   和 `STATE_SNAPSHOT`（weather_prefs 回显），对照讲义第 2 节的心智地图。

### 7. FAQ

**Q：为什么工具结果要 JSON.stringify 成字符串，而不是直接返回对象？**
A：AG-UI 协议的 `TOOL_CALL_RESULT` 事件只承载字符串。所以后端把结构化数据 JSON 序列化后
放进 result，前端 `useRenderTool` 的 `render` 拿到字符串再 `JSON.parse` 还原。这是当前协议
的约定，不是我们故意绕弯。

**Q：`useRenderTool` 为什么要有 zod 的 `parameters`？**
A：它有两个作用——给渲染函数的 `parameters` 提供类型（inProgress 阶段参数还在流式生成，是
Partial），以及让 CopilotKit 理解工具的参数结构。zod 是 `@copilotkit/react-core` 的 peer
依赖（项目已装 4.6.7），用 `z.object({...})` 定义即可。

**Q：表单 context 会不会污染主力 supervisor agent？**
A：不会。`useAgentContext` 是全局的，所有 agent 请求都会带这段 context，但 supervisor 的图
state 没有声明 `ag-ui` 键，ag-ui-langgraph 按 input schema 过滤时会把这段 context 丢掉
（`DEFAULT_SCHEMA_KEYS` 只有 `tools`）。只有砖 8 的图声明了 `ag-ui` 键，才收得到。

**Q：既然 v2 没有 useCoAgent，共享 state 到底靠什么？**
A：写靠 `useAgentContext`（随请求发 context），读靠 `agent.subscribe({onStateSnapshotEvent})`
（收图的 state 快照）。两者配合 = v1 useCoAgent 的双向同步能力。

**Q：为什么默认 agentId 还是 supervisor，不直接切到 genui？**
A：保持砖 5 主力端点不变是所有对照砖的约定（砖 6/7 同理）。要体验砖 8 手动切 agentId 即可。

### 8. 踩坑记录（本砖实测踩到的 6 个）

**① context 条目是 Pydantic `Context` 对象，不是 dict（本砖第一个 RUN_ERROR）**
端到端实测报 `RUN_ERROR: 'Context' object has no attribute 'get'`。原因：ag-ui-langgraph 适配层
把前端 context 转成 `ag_ui.Context`（Pydantic model），要用属性访问 `.description`/`.value`；
但直接 `graph.invoke()` 测试时传的是 dict（键访问）。修复：`_parse_prefs` 两种都兼容——
`getattr(item, "description", None) or (item.get(...) if isinstance(item, dict) else None)`。
测试也补了 `Ctx` 类模拟属性访问，防回归。

**② `ag-ui` 键必须在 state schema 里声明，且只能用 functional TypedDict 语法**
`ag-ui` 带连字符，class 语法的 `TypedDict` 写不了（标识符不合法）。用 functional 语法：
```python
GenUiState = TypedDict("GenUiState", {
    "messages": Annotated[list[AnyMessage], add_messages],
    "ag-ui": NotRequired[dict],
    "weather_prefs": NotRequired[dict],
})
```
更关键的是**必须声明这个键**：ag-ui-langgraph 按图的 input schema 过滤输入
（`utils.py` 的 `filter_object_by_schema_keys`，DEFAULT_SCHEMA_KEYS 只有 `tools`），不声明
`ag-ui`，适配层写好的 context 在进入图之前就被过滤掉了，agent 永远读不到表单值。

**③ 工具结果里要有前端渲染需要的全部字段**
天气卡片显示温度/图标/湿度/风力，所以 `get_weather` 的 JSON 必须包含这些字段——后端返回什么，
前端就能渲染什么。设计工具返回结构时，先想清楚前端卡片要什么数据（数据驱动 UI）。

**④ v2 的 `useRenderTool` 从 `@copilotkit/react-core/v2` 导入，不是主入口**
主入口的 `useRenderToolCall` 已 deprecated。v2 版本签名是
`useRenderTool({name, parameters, render, agentId}, deps)`，`render` 三态按 `status` 分支。
`agentId` 一定要指定，否则渲染器可能挂到别的 agent 上。

**⑤ `useAgentContext` 无 agentId 参数，是全局 context**
它登记后当前页面所有 agent 请求都会带。本项目靠"其他图没声明 ag-ui 键"来隔离（见 FAQ）。
若做多 agent 且都想读 context，需要在后端各图里分别声明并处理 `ag-ui` 键。

**⑥ 页面运行时报 `useCopilotKit must be used within CopilotKitProvider`（写完前端才发现）**
tsc/SSR 全过，但浏览器实际加载抛运行错误，栈指向 `weather-card.tsx` 的 `useRenderTool`。
排查：`useRenderTool` 内部第 4389 行调用 `useCopilotKit()`，它在 `CopilotKitContext` 为 null
时抛错。但 Provider（`providers.tsx`）和 hook 都从 `@copilotkit/react-core/v2` 导入，
全项目只有一份 context，不是版本冲突；`useAgent`（approval-card/weather-prefs）同样用 v2
却不报错。唯一结构差异浮出水面：**WeatherCard 是页面里唯一没包 `<Suspense>` 的 v2 hook
组件**。根因：Provider 用 `<Suspense fallback={children}>`，Next 16 预渲染阶段 Provider 挂起时，
fallback 是裸 children，会被提前渲染——此时 `CopilotKitContext` 还没建立，无自己 Suspense
边界的 hook 组件就在 Provider 之外执行了。修复：给 WeatherCard 包一层 `<Suspense fallback={null}>`
（同其他组件），把它延后到客户端、Provider 就绪后再渲染。**教训：CopilotKit v2 的所有 hook
组件，无论有无可见 UI，都必须落在自己的 Suspense 边界里。**

### 9. 自查清单

- [ ] 说得出砖 8 打通的两条数据通道（结构化结果→卡片；表单 context→agent→state 回显）
- [ ] 为什么工具结果要 JSON 字符串（协议只承载字符串）
- [ ] `useRenderTool` 的三态渲染怎么写，为什么要 zod `parameters`
- [ ] `ag-ui` 键为什么必须用 functional TypedDict 声明（连字符 + 输入过滤）
- [ ] context 条目为什么要用 `getattr` + `isinstance(dict)` 兼容（Pydantic 对象 vs dict）
- [ ] v2 没有 useCoAgent，双向同步靠哪两个 API
- [ ] 为什么默认 agentId 仍是 supervisor，怎么体验砖 8
- [ ] **录后回写**：录课后按实况补一句"最容易卡住的一点"和演示时的真实耗时

---

## 授课区（录课用，自学可跳过）

**课时信息**：第 9 课 · 约 35 分钟 · 前置：砖 2（工具调用）、砖 5（agentId/route.ts 三方同名）、砖 7（工程化）

**课时大纲**：
1. (4min) 开场：从"Agent 回文字"到"Agent 生成界面"，看一眼最终天气卡片效果
2. (7min) 心智地图：两条数据通道（结构化结果→卡片 / 表单 context→state 回显），画在白板上
3. (8min) 后端走读：brick_08 的结构化工具 + GenUiState 的 `ag-ui` 键 + `_parse_prefs`
4. (8min) 前端走读：weather-card 的 `useRenderTool` 三态渲染 + weather-prefs 的 `useAgentContext`/订阅
5. (4min) 接线：main.py `/agui-genui` + route.ts `genui_agent` + page.tsx 挂载 + 切 agentId
6. (3min) 演示：改表单 → 问天气 → 卡片 + "agent 已感知"回显
7. (1min) 收尾：八块砖串讲——从 echo 到 Generative UI 的完整演进

**演示清单**（录课前跑通一遍）：
- [ ] `cd backend && uv run pytest` 全绿（35 例）
- [ ] `cd frontend && npx tsc --noEmit` 无报错
- [ ] 后端重启后 `curl /health` = 200、`POST /agui-genui` = 200
- [ ] 端到端验收脚本：`uv run python /tmp/accept_b8.py`（context→卡片数据→state 回显全通过）
- [ ] 前端切 `genui_agent`，改表单问天气，卡片和回显都出现

**录课提示**：
- 踩坑①（Context 对象不是 dict）是最好的"真实调试"素材——先跑出 `RUN_ERROR: 'Context' object
  has no attribute 'get'`，再演示 `getattr` 兼容修复，让学员看到"协议层对象 vs 测试 dict"的差异。
- 踩坑②（`ag-ui` 键 + functional TypedDict）要强调"不是语法问题，是输入过滤会丢数据"——
  这是前后端契约，不是 Python 语法细节。
- 演示时先不改 agentId，直接问天气看默认 supervisor（只回文字、无卡片），再切 genui_agent
  重问，对比效果，让学员理解"Generative UI 是 agent 级能力"。
- 录完按实况填写自查清单最后一项"录后回写"。

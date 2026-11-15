# 砖 8 教案：前端进阶——Generative UI（Agent 生成界面）

> 这是**讲师专用教案**（导演分镜），指导你照着把第 9 课讲下来。
> 自学者的内容在 [brick-08-guide.md](brick-08-guide.md)（本文件不重复知识讲解，只讲"怎么教"）。
> 用词约定：全项目统一"砖/砌砖"。

---

## 1. 教案头

| 项 | 内容 |
|---|---|
| 课程序号 | 第 9 课（砖 8） |
| 主题 | Generative UI：工具结果内联渲染 + 表单 context 双向同步 |
| 时长 | 约 35 分钟（7 段，见第 4 节） |
| 前置 | 砖 2（工具调用/ReAct）、砖 5（agentId 与 route.ts 三方同名）、砖 7（工程化基础） |
| 核心道具 | `brick_08_generative_ui.py`、`weather-card.tsx`、`weather-prefs.tsx` |

**教学目标**（录完课，学员应能）：

1. 说清 Generative UI 的本质——Agent 不画界面，而是调一个"前端认识的工具"，前端按工具名渲染组件。
2. 画出并复述两条数据通道：结构化结果 → 卡片（A）、表单 context → agent → state 回显（B）。
3. 解释为什么 `ag-ui` 键必须用 functional TypedDict 声明（连字符 + 输入过滤两件事）。
4. 知道 v2 没有 `useCoAgent`，双向同步靠 `useAgentContext`（写）+ `onStateSnapshotEvent`（读）。

---

## 2. 重难点地图

| 类型 | 内容 | 来源 |
|---|---|---|
| **教学重点** | 两条数据通道（心智地图）；`useRenderTool` 三态渲染；前后端靠"工具名"解耦 | 讲义第 2、3 节 |
| **教学难点** | `ag-ui` 键为何必须声明（输入过滤机制）；context 条目是 Pydantic 对象不是 dict | 讲义踩坑①② |
| **易错点** | ① 把 context 当 dict 用 `.get()` → `RUN_ERROR`；② 无可见 UI 的 hook 组件漏包 `<Suspense>` → 运行时 context 错误；③ 把 useCoAgent 当成 v2 还存在的 API | 讲义踩坑①⑥ + 概念第 5 条 |

**讲法策略**：难点①②都不要"直接讲结论"，用第 6 节的"先演示报错、再修复"来讲，让学员看到真实调试过程——这是本课最有教学价值的素材。

---

## 3. 课前准备（讲师自查，录课前跑通）

- [ ] `cd backend && uv run pytest` 全绿（35 例），`ruff check app/ tests/` 通过
- [ ] `cd frontend && npx tsc --noEmit` 无报错
- [ ] 后端已重启，`curl localhost:8000/health` = 200、`POST /agui-genui` = 200
- [ ] 端到端验收脚本跑通：`uv run python /tmp/accept_b8.py`（context→卡片数据→state 回显全通过）
- [ ] 浏览器开好两个标签：一个前端页面（agentId 仍是 `supervisor_agent`），一个讲义心智地图（第 2 节），方便切换对照
- [ ] 白板/画图工具就绪（第 4.2 段要现场画两条通道图）
- [ ] `.env` 不入镜；终端字体 16+

---

## 4. 教学流程（逐段脚本·核心）

> 每段 5 要素：**口播**（说什么）/ **动作**（屏幕上做什么、白板画什么）/ **提问**（问学员什么、预期答案）/ **卡点**（学员可能困惑在哪、怎么破）/ **过渡**（怎么接下一段）。
> 时间紧可压缩第 4.3/4.4 段的代码走读，但**第 4.2 段心智地图不能省**——它是整课的理解支柱。

### 4.1 开场：从"回文字"到"生成界面"（4min）

- **口播**："前八块砖，Agent 的输出都是文字。但真正好用的 AI 产品——问天气弹出一张卡片、问数据画出一张图——Agent 是能生成界面的。今天这块砖就干这件事。先看一眼最终效果。"
- **动作**：浏览器切到前端页，把 `agentId` 现场切成 `genui_agent`（或切到预置好的标签页），填表单"上海/华氏度"，问"今天天气怎么样"，让天气卡片出现——**先给视觉冲击，不讲原理**。
- **提问**："注意看，刚才返回的不是一段文字，而是一张卡片。猜猜这张卡片是后端生成的还是前端生成的？"预期答案：前端。顺势点出"后端只给数据，前端按工具名画界面"。
- **卡点**：学员可能以为"LLM 直接吐出了 React 组件"——立刻澄清："LLM 只会输出结构化数据，组件是前端提前写好的，工具名是两者的接头暗号。"
- **过渡**："那这条从工具到卡片的路，具体怎么走？我们把它画出来。"

### 4.2 心智地图：两条数据通道（7min）★ 不可省

- **口播**："砖 8 本质上只打通了两条以前没走过的路。跟着我画。"
- **动作**：白板画两条横向箭头通道（照着讲义第 2 节画，板书设计见第 5 节）：
  - 先画通道 A：左写"agent 调 get_weather"，箭头标 `TOOL_CALL_RESULT`，右写"前端 useRenderTool → 天气卡片"。
  - 再画通道 B：左写"表单 城市=上海/单位=F"，箭头标 `RunAgentInput.context`，中间写 `state["ag-ui"]["context"]`，右写"STATE_SNAPSHOT → 页面回显"。
- **提问（边画边问）**：
  - "通道 A 里，如果工具返回的是纯文字，前端能画出卡片吗？"预期答：不能，得是结构化数据 → 点出"数据驱动 UI"。
  - "通道 B 为什么要绕一圈 state 再回显？"预期答：让学员说出"表单值真的进了 agent"，形成闭环验证。
- **卡点**：学员最容易把 context 和 state 搞混——用一句话点破："**表单是输入（context），快照是输出（state）**，方向相反。"在白板上把两个箭头方向标粗。
- **过渡**："图有了，我们钻进代码，看看后端那条通道 A 是怎么实现的。"

### 4.3 后端走读：结构化工具 + 自定义 State（8min）

- **口播**："打开 `brick_08_generative_ui.py`，只看三处：工具、State、解析函数。"
- **动作**（编辑器为主，逐处停）：
  1. `get_weather`：指给学员看返回的 JSON 里温度/图标/湿度/风力字段——"前端卡片要什么，工具就返回什么"。
  2. `GenUiState` 的 functional TypedDict 定义：停在 `"ag-ui": NotRequired[dict]` 一行。
  3. `_parse_prefs`：停在 `getattr(...) or (item.get(...) if isinstance(item, dict) else None)` 一行。
- **提问**：
  - "为什么 `ag-ui` 这个键不写成 class 语法？"预期答：带连字符不是合法标识符 → 补一句"但这只是语法层，更关键的坑在下面"。
  - "如果我不声明 `ag-ui` 这个键，会怎样？"预期答：让学员猜 → 揭晓"适配层按 input schema 过滤，context 进不了图，agent 永远读不到表单值"。
- **卡点（本段高潮·真实调试素材）**：把讲义踩坑①搬出来——"我第一版写的是 `item.get('description')`，端到端一跑就报 `RUN_ERROR: 'Context' object has no attribute 'get'`。为什么？"演示：适配层传进来的是 `ag_ui.Context`（Pydantic 对象，属性访问），而单测里传的是 dict（键访问）。**先跑出报错、再演示 `getattr` + `isinstance` 双兼容修复**。强调："这是纯单测发现不了、必须打真实端点才暴露的坑。"
- **过渡**："后端准备好了，前端怎么把工具结果变成卡片？看 `weather-card.tsx`。"

### 4.4 前端走读：useRenderTool 三态 + context 双向（8min）

- **口播**："前端两个文件，一个管渲染（通道 A），一个管同步（通道 B）。"
- **动作**（编辑器为主）：
  1. `weather-card.tsx`：`useRenderTool({name:'get_weather', parameters, render})`，重点讲 `render` 按 `status` 三态分支（inProgress/executing/complete），complete 时 `JSON.parse(result)` 拿到结构化数据渲染卡片。
  2. `weather-prefs.tsx`：`useAgentContext({description:'weather_prefs', value})` 写 context；`agent.subscribe({onStateSnapshotEvent})` 读回显。
- **提问**：
  - "`parameters` 用 zod 定义是干嘛的？"预期答：给渲染函数提供参数类型（inProgress 时参数是 Partial）+ 让 CopilotKit 理解工具参数结构。
  - "代码里 import 用的是 `useRenderTool` 还是 `useRenderToolCall`？"预期答：v2 的 `useRenderTool`（主入口那个已废弃）——强调版本差异。
- **卡点（本段第二个真实调试素材）**：把讲义踩坑⑥搬出来——"写完前端我跑 tsc 全过、SSR 也过，但浏览器一加载就报 `useCopilotKit must be used within CopilotKitProvider`。栈指向 `weather-card.tsx` 的 `useRenderTool`。"带学员排查：Provider 和 hook 都是 v2、只有一份 context、`useAgent` 却正常 → 唯一差异是 WeatherCard 是全页唯一没包 `<Suspense>` 的 hook 组件 → Provider 挂起时裸 children 被提前渲染，context 还没建立。**演示：包一层 `<Suspense fallback={null}>` 后错误消失。**给出教训："v2 所有 hook 组件，无论有无可见 UI，都必须落在自己的 Suspense 边界里。"
- **过渡**："两段核心代码讲完了，剩下就是把它们接线——注册端点、挂载组件、切 agentId。"

### 4.5 接线：端点 + 注册 + 挂载（4min）

- **口播**："三处小改动，把前后端接起来。"
- **动作**（快速切换，不必逐行细讲）：
  1. `main.py`：`/agui-genui` 端点 + `LangGraphAgent(name="genui_agent", ...)`。
  2. `route.ts`：`genui_agent: new HttpAgent({url: agentUrl + '-genui'})`。
  3. `page.tsx`：挂载 `<WeatherPrefs />` 与 `<WeatherCard />`。
- **提问**："agent 名字在三个地方出现——main.py、route.ts、前端 agentId，为什么要一模一样？"预期答：三方同名约束（复习砖 5），名字对不上请求就路由不到。
- **卡点**：学员可能问"为什么不默认就用 genui_agent"——回答："保持砖 5 主力端点 supervisor 不变是所有对照砖的约定，体验砖 8 手动切即可。"
- **过渡**："接线完成，真机演示一遍。"

### 4.6 演示：改表单 → 问天气 → 卡片 + 回显（3min）

- **口播**："看两个细节：卡片用了表单值，回显证明值进了 agent。"
- **动作**（录课前务必跑通，见第 6 节）：
  1. **先不改 agentId** 问天气 → 默认 supervisor 只回文字、无卡片（对比用）。
  2. 切 `genui_agent`，改表单"上海/华氏度"，问天气 → 卡片出现，温度是华氏。
  3. 指卡片上方"agent 已感知偏好：上海 · °F"——"这行来自 STATE_SNAPSHOT，是通道 B 闭环的证据"。
- **提问**："如果我把单位从华氏改回摄氏再问，卡片温度会变吗？"预期答：会——现场改一次验证双向同步真的生效。
- **卡点**：若卡片不出现，按第 6 节演示脚本的排障清单逐项排查（agentId 是否切对、后端是否重启、context 是否被过滤）。
- **过渡**："这就是砖 8 的全部。最后把九块砖串一遍。"

### 4.7 收尾：九块砖串讲（1min）

- **口播**："从砖 0 的 echo，到砖 1 接 LLM、砖 2 会调用工具、砖 3 有记忆、砖 4 会检索、砖 5 多 Agent 协作、砖 6 会暂停审批、砖 7 能上线、砖 8 能生成界面——Agent 开发的 nine blocks，到今天就齐了。"
- **动作**：切到 README 课程目录，让学员看到完整的 9 行表格。
- **提问**：不留问，改布置作业（第 7 节）。
- **卡点**：无。
- **过渡**："课后作业在讲义动手实验第 3、5 题——改卡片配色、看事件流。下节课见。"

---

## 5. 板书设计

整节课白板上保留这两张图，讲完可直接拍下来当复习资料：

```
【通道 A：后端 → 前端，生成界面】
agent 调 get_weather ──TOOL_CALL_RESULT(结构化JSON)──> useRenderTool("get_weather")
                                                          → JSON.parse → 天气卡片

【通道 B：前端 → 后端 → 前端，双向同步】
表单(城市/单位) ──context──> state["ag-ui"]["context"] ──> agent 注入提示词
              <──STATE_SNAPSHOT(weather_prefs)── 回显"agent 已感知" <──
   （把 context 箭头和 snapshot 箭头方向标粗，强调"输入 vs 输出"相反）
```

补充便签（讲课时贴在图旁）：
- "工具做协议，前端做表现"——解耦的口诀
- "v2 无 useCoAgent，写 context / 读 snapshot"
- "ag-ui 键：连字符要 functional TypedDict；不声明会被过滤"

---

## 6. 演示脚本（录课前跑通，按序执行）

| # | 命令 / 操作 | 预期输出 | 讲评要点 |
|---|---|---|---|
| 1 | `cd backend && uv run pytest -q` | 35 passed | 零 token 测试覆盖两条通道，先建立"代码是好的"信任 |
| 2 | `cd frontend && npx tsc --noEmit` | 无输出 | API 用法（zod/useRenderTool）类型正确 |
| 3 | `curl localhost:8000/health` + `POST /agui-genui`（空 body） | 均 200 | 端点已注册、服务已重启 |
| 4 | `uv run python /tmp/accept_b8.py` | 事件流含 TOOL_CALL_RESULT（上海/F）+ STATE_SNAPSHOT（weather_prefs 回显） | 不带 UI 验证数据通路，作为"保底演示"——万一浏览器出问题，用这个证明后端是对的 |
| 5 | 浏览器：默认 supervisor 问天气 | 只回文字、无卡片 | 对比组，证明 Generative UI 是 agent 级能力 |
| 6 | 浏览器：切 genui_agent + 改表单问天气 | 卡片出现 + "agent 已感知"回显 | 主演示，对应 4.6 段 |

**排障清单**（演示卡壳时按顺序查）：
1. agentId 是否真的切成了 `genui_agent`（改完要重启前端）？
2. 后端是否在改代码后重启过（Turbopack/uvicorn 热重载不一定覆盖所有改动）？
3. 表单 context 的 `description` 是否拼成 `weather_prefs`（拼错则 `_parse_prefs` 返回空 dict）？
4. 浏览器 console 是否报 `useCopilotKit must be used within CopilotKitProvider`（漏包 Suspense，见踩坑⑥）？

---

## 7. 作业与预告

- **作业**（讲义动手实验）：第 3 题——把卡片配色 sky 改 emerald，体会"后端不动、前端表现变"；第 5 题——用排障脚本打 `/agui-genui`，在事件流里找出 TOOL_CALL_RESULT 与 STATE_SNAPSHOT。
- **思考题**：`useAgentContext` 是全局的，如果页面里有多个 agent 都想读 context，后端要怎么隔离？（答案提示：各图分别声明并处理 `ag-ui` 键，见讲义 FAQ）
- **预告**：九块砖到本砖全部齐活。后续可做的方向：长期记忆（InMemoryStore）、多租户鉴权、多模态——路线图见 `docs/bricks-roadmap.md`。

---

## 8. 录后回写（录完如实填写）

- **实际耗时**：____ 分钟（计划 35；若超时，超在哪一段？）
- **最容易卡住的一点**：____（候选：ag-ui 键的输入过滤 / Context 对象不是 dict / Suspense 漏包的运行时错误）
- **演示翻车或临时发挥**：____（如浏览器缓存、热重载没生效、学员现场提问打乱节奏）
- **下次改进**：____（如"第 4.3 段报错演示预留 2 分钟缓冲"）

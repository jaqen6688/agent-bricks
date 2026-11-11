# 砖 2 导读：工具调用（ReAct 循环）

> 预计学习时间：2~3 小时。前提：砖 1 自查清单通过。
> 本砖开始引入**每砖必带测试**（不花 token 的测试替身）。

## 1. 这一砖解决了什么问题？

LLM 只能生成文字，但真实任务需要"动手"：查时间、算数、查库、调 API。本砖让 agent 获得第一种"手"——**工具**，并掌握 LangGraph 的第一个**循环结构**（ReAct）。

## 2. 心智地图：从"直线"到"循环"

```
              ┌────────────────────────────────────┐
              │                                    │
用户消息 → 【agent 节点】──要调工具？──→ 【tools 节点】
             LLM 思考        │           真正执行工具
                │            │                │
                └──不需要────┼──────→ END      │ 结果（ToolMessage）
                             │                │ 喂回
                             └────←───────────┘
```

两个最容易误解的点（务必想通再往下）：

1. **LLM 不执行工具**。它只是"举手说我想调 xxx 工具，参数是 {...}"（回复里的 `tool_calls` 字段）。真正执行代码的是 `ToolNode`。
2. **工具结果是喂回给 LLM 的**，不是直接给用户。执行完回到 agent 节点，LLM 看着工具结果继续思考——可能再调一次工具，也可能给出最终回答。

## 3. 逐文件导读

### ✅ 必须读懂

| 文件 | 要看懂什么 |
|---|---|
| `backend/app/graphs/brick_02_tools.py` | ① `@tool` 三要素：函数名、docstring（LLM 的说明书！）、类型注解；② `bind_tools` 只是"发说明书"；③ `tools_condition` 分岔口 + `tools --> agent` 回边 = 循环；④ 计算器为什么不能用 `eval()` |
| `backend/tests/test_brick_02_tools.py` | ① 测试替身思想：`ScriptedChatModel` 按剧本返回，测试不花 token；② 两条路径的断言：调工具的循环 / 不调工具直通 END |
| `backend/tests/conftest.py` | 为什么测试文件能 `import app` |

### ⚪ 懂概念即可

| 文件 | 要知道什么 |
|---|---|
| `backend/app/main.py` | 现在挂了 3 个 agent：`/agui`（砖 2 主力）、`/agui-chat`、`/agui-echo` |
| `frontend/app/api/copilotkit/[[...slug]]/route.ts` | agents 注册表里 3 个 agent 并存，改 `providers.tsx` 的 agentId 可切换对比 |

### ⬛ 允许黑盒

`ToolNode` 内部实现（它怎么并行执行多个工具、怎么处理工具报错）——知道它是"标准积木"即可。

## 4. 动手实验

### 实验 1：加一个你自己的工具（10 分钟）

加一个 `word_count` 工具，统计一段文字的字符数：

```python
@tool
def word_count(text: str) -> str:
    """统计一段文字的字符数。当用户询问某段文字有多少字时调用本工具。"""
    return f"该文本共 {len(text)} 个字符"
```

记得加进 `TOOLS` 列表，然后问 agent："帮我数数'今天天气真好'有几个字"。

**学到**：给 agent 加能力 = 加一个带好 docstring 的函数。体会 docstring 写得差时 LLM 会不会乱调（改坏它试试！）

### 实验 2：观察"LLM 举手"长什么样（5 分钟）

```bash
curl -s -N -X POST http://localhost:8000/agui -H "Content-Type: application/json" \
  -d '{"thread_id":"t1","run_id":"r1","messages":[{"id":"m1","role":"user","content":"现在几点？"}],"state":{},"tools":[],"context":[]}' \
  | grep -E "TOOL_CALL" | head -5
```

找到 `TOOL_CALL_START` 事件里的 `"name":"get_current_time"`——那就是"LLM 举手"。注意 `TOOL_CALL_ARGS` 里参数是一个字符一个字符流出来的。

### 实验 3：对比三个 agent（10 分钟）

同一个问题分别问三个 agent，体会能力差异：

```bash
# 砖 2（有工具）：能给出准确时间
curl -s -N -X POST http://localhost:8000/agui -H "Content-Type: application/json" -d '{"thread_id":"t","run_id":"r","messages":[{"id":"m","role":"user","content":"现在几点？"}],"state":{},"tools":[],"context":[]}' | grep -c TOOL_CALL
# 砖 1（没工具）：它会猜一个时间或说不知道（观察它怎么办）
curl -s -N -X POST http://localhost:8000/agui-chat -H "Content-Type: application/json" -d '{"thread_id":"t","run_id":"r","messages":[{"id":"m","role":"user","content":"现在几点？"}],"state":{},"tools":[],"context":[]}' | grep -oE '"delta":"[^"]*"' | tail -5
```

**学到**：工具决定 agent 的能力边界；没有工具的 LLM 只能"编"或"承认不知道"。

### 实验 4：改测试剧本（10 分钟）

在 `test_react_loop_calls_tool_then_answers` 里把剧本改成连续调两次工具（第一次查时间、第二次算数），运行 `uv run pytest`。

**学到**：测试替身让你能精确编排"LLM 会怎么表现"，这是砖 5 多 agent 测试的基础。

## 5. FAQ

**Q：LLM 调用了不存在的工具/参数错了怎么办？**
`ToolNode` 会捕获错误并返回错误信息给 LLM，它通常会在下一轮修正。这就是循环结构的容错能力。

**Q：为什么计算器不能用 `eval()`？**
LLM 传来的字符串本质是"不可信输入"。`eval("__import__('os').system(...)")` 会真的执行系统命令。测试文件里 `test_calculator_rejects_injection` 就是防这个的。

**Q：docstring 应该写多细？**
写"什么时候该用我 + 什么时候不该用"。对比本砖三个工具的 docstring——都包含明确的触发条件和禁令（如"禁止心算"），这直接影响调用准确率。

**Q：agent 一轮最多会调几个工具？**
可以并行多个（一次 `tool_calls` 列表里有多个）。本砖的提问同时触发时间+计算器时，你会看到两组 TOOL_CALL 事件。

## 6. 本砖踩坑记录

1. `tools_condition` 默认把"要调工具"路由到名为 **`tools`** 的节点——节点名别乱起，否则报"没有到 END 的边"
2. 测试替身不需要继承 `BaseChatModel`：我们的图只调 `model.bind_tools(TOOLS).invoke(...)`，鸭子类型即可，越简单越好
3. 工具抛异常会导致整个图挂掉吗？不会——`ToolNode` 把异常转成错误信息喂回 LLM；但自己写的节点里记得自己兜底（参考 calculator 的 try/except）

## 7. 自查清单

- [ ] 能画出 ReAct 循环图，并说出两条关键边的作用（分岔口 + 回边）
- [ ] 能解释"LLM 不执行工具，ToolNode 才执行"
- [ ] 实验 1~4 全部完成
- [ ] `uv run pytest` 5 个用例全绿，且明白每个用例在防什么
- [ ] 能说出 `TOOL_CALL_START / ARGS / END / RESULT` 四种事件分别对应什么
- [ ] （授课区维护）录完本课后，已按"实况"回写课时大纲与演示清单

---

## 授课区（录课用，自学者跳过）

### 课时信息

- 建议时长：**1 节 × 30 分钟**（本砖是前半课程的高潮，工具卡片渲染视觉效果好）
- 前置要求：砖 1 端到端正常；pytest 可用
- 核心道具：`brick_02_tools.py` + `test_brick_02_tools.py`

### 课时大纲

| 时间 | 内容 | 演示 |
|---|---|---|
| 0-2min | 回顾 + 悬念："LLM 只会说话，怎么让它知道现在几点？" | 现场问砖 1 agent"现在几点"看它编答案 |
| 2-6min | ReAct 心智模型：画循环图（agent↔tools） | 白板/画图 |
| 6-14min | 现场砌：三个 @tool（docstring = 说明书）→ bind_tools → ToolNode/tools_condition | 编辑器为主 |
| 14-18min | 测试替身：ScriptedChatModel 为什么不花 token | 跑 pytest 5 绿 |
| 18-24min | 端到端高潮：问"现在几点？(3+5)*2 等于多少" | 浏览器看工具卡片 + pretty_agui 看 TOOL_CALL 事件 |
| 24-28min | 拆解事件流：LLM 举手 → 参数流式 → 结果喂回 → 循环终止 | pretty_agui |
| 28-30min | 作业（写自己的工具）+ 预告砖 3（记忆） | 讲义 |

### 演示清单

1. 反面教材：`uv run python scripts/pretty_agui.py "现在几点？" --url http://localhost:8000/agui-chat` → 砖 1 agent 瞎猜时间
2. 正面演示：同一问题打到 `/agui` → TOOL_CALL_START/ARGS/END 逐行滚动（黄色高亮）
3. 计算器参数逐字流式（`"3"` `"+"` `"5"` 一片片出）——讲"工具参数也是流"
4. 浏览器里工具调用过程卡片渲染
5. `uv run pytest -v` → 5 passed in 0.2s（强调零 token）
6. 注入演示：让 LLM 传 `__import__...` 给计算器 → 测试已证明被拒

### 录课提示

- 工具卡片渲染效果随 CopilotKit 版本变化，录制前先跑一遍确认样式
- ast 安全求值别逐行讲（超出主线），一句话带过"防止代码注入，测试里有用例"指给学生
- 事件流演示时提前调大终端字号，黄色 TOOL_CALL 行是全场焦点

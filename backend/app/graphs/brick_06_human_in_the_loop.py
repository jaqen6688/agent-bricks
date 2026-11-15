"""砖 6：人机协同（Human-in-the-Loop，HITL）—— 关键操作前暂停等人批准。

复制自砖 2/5 的能力件（老砖只能看不能复用），本砖的新增：
  1. 一个"高危工具" delete_data：删除数据这种不可逆操作，绝不能让
     agent 自作主张直接执行
  2. interrupt 审批节点：agent 一旦决定调用高危工具，图先暂停（interrupt），
     把待执行的操作结构化地推给前端，等人点"批准/拒绝"
  3. 拒绝兜底：人拒绝后把"被拒"信号作为 ToolMessage 喂回 agent，
     让它换一个不危险的方案（而不是卡死）

砖 5 的问题：supervisor 接管了"谁来做"的调度，但所有执行都是 agent 自主的——
没有"人"的环节。真实业务里，删库、发邮件、转账这类高危动作必须有人类拍板。
这就是 HITL：把控制权在关键时刻交还给人类。

核心机制（LangGraph interrupt / resume，官方 HITL 标准写法）：
  - 节点里调 interrupt(payload) 会**暂停整张图的执行**，并把 payload 交给前端
  - 前端用户操作后，通过 Command(resume=value) 恢复——value 就是 interrupt 的返回值
  - 没有 checkpointer 就无法中断/恢复（中断点必须落库），所以本砖强依赖砖 3 的记忆机制
  - resume 重放：恢复时图从中断节点**重新执行**（interrupt 之前的代码会再跑一遍），
    所以中断节点里 interrupt 之前的代码必须是确定性的、不要有副作用（比如别在
    interrupt 前再调一次 LLM）——本砖的 human_approval 节点在 interrupt 前只做"读 state"，
    确定性无副作用，安全。

图结构（单 agent + 一条敏感分支）：
  START → agent（决定调哪个工具）
            ├─ 无 tool_call            → END
            ├─ 普通工具（calculator） → tools 节点执行 → 回到 agent
            └─ 高危工具（delete_data）→ human_approval（interrupt 暂停等人）
                                            ├─ 批准 → 执行 delete_data → 回到 agent
                                            └─ 拒绝 → 注入"被拒"ToolMessage → 回到 agent
  agent 收到工具结果后总结回复（和砖 2 的 ReAct 循环一致）。

关于规划的"with_structured_output 生成审批表单数据"：
  interrupt 的 payload 本就是结构化 dict（action/args/risk），前端直接渲染成表单字段，
  比纯文本更适合做审批卡。with_structured_output 适合"agent 自动把用户意图整理成结构化
  工单"的场景——本砖用确定性的 payload 已经足够，进阶玩法见讲义末尾的代码示例。
"""

import ast
import operator

from langchain_core.messages import SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import interrupt

# ---- 工具（复制自砖 2，老砖只能看不能复用，这里各留一份独立的副本） ----

_ALLOWED_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
}


def _safe_eval(node) -> float:
    """递归求值：只允许数字和四则运算（和砖 2 相同，杜绝任意代码执行）。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_OPERATORS:
        return _ALLOWED_OPERATORS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_OPERATORS:
        return _ALLOWED_OPERATORS[type(node.op)](_safe_eval(node.operand))
    raise ValueError(f"不支持的表达式元素：{type(node).__name__}")


@tool
def calculator(expression: str) -> str:
    """计算一个算术表达式的值，支持 + - * / ** % 和括号。所有数学计算必须调用本工具。示例输入：'(3+5)*2'"""
    try:
        result = _safe_eval(ast.parse(expression, mode="eval").body)
        return f"{expression} = {result:g}"
    except (ValueError, ZeroDivisionError, SyntaxError) as e:
        return f"计算失败：{e}"


# 高危操作演示：用模块级列表记录"已删除"项，便于测试断言"批准才真正执行"
_deleted_log: list[str] = []


@tool
def delete_data(target: str, reason: str = "") -> str:
    """【高危】删除指定名称的数据记录。target=要删除的数据标识，reason=删除原因。
    执行前必须经过人工审批——agent 不能直接调用它，必须由 human_approval 节点在
    人批准后才能执行。本砖是教学演示，并不真实移除数据库记录，只记一条日志。"""
    _deleted_log.append(target)
    return f"已删除数据：{target}（原因：{reason or '未填写'}）[演示，未真实删除]"


# 工具清单与路由表
SENSITIVE_TOOLS = {"delete_data"}  # 高危工具集合：决定走人工审批分支
TOOLS = [calculator, delete_data]
TOOL_BY_NAME = {t.name: t for t in TOOLS}

AGENT_PROMPT = (
    "你是一个带工具的助手。规则：\n"
    "1. 计算问题必须调用 calculator。\n"
    "2. 凡是用户要求删除/移除/清除数据，你【必须调用 delete_data 工具】来发起删除——"
    "   这是正常流程：调用后图会自动暂停等人审批，不要自己在文字里说'需要你批准'或"
    "   '我先提交请求'，也不要擅自决定不删；如实把要删除的目标(target)和原因(reason)写进参数。\n"
    "3. 如果用户只是询问、闲聊，直接回答，不要调用任何工具。\n"
    "4. 如果用户拒绝了某个操作，改用安全的替代方案（例如只说明有哪些数据、不真正删除）。"
)


def _build_graph_nodes_and_edges(builder, model):
    """把 agent / tools / human_approval 三节点和边组装进 builder。

    抽成函数只为了避免 lambda 闭包踩坑（砖 5 已踩过：模块级 model 会被最后一次
    build_graph 覆盖）。这里 model 是参数，闭包安全。
    """

    def agent(state: MessagesState):
        """决策节点：调 LLM 决定下一步调哪个工具（或什么都不调）。"""
        response = model.bind_tools(TOOLS).invoke(
            [SystemMessage(content=AGENT_PROMPT)] + list(state["messages"])
        )
        return {"messages": [response]}

    def human_approval(state: MessagesState):
        """人工审批节点：图在这里暂停等人拍板（HITL 的核心）。

        中断前只做确定性操作（读 state），没有副作用——符合 interrupt 重放安全原则。
        interrupt(payload) 会暂停整张图，payload 原样推给前端；
        resume 时本节点重跑，跑到 interrupt 这一行拿到前端返回的值（decision）。
        """
        last = state["messages"][-1]
        # 取出那个高危工具的调用（按路由约定，敏感调用已单独走到这里）
        call = next(tc for tc in last.tool_calls if tc["name"] in SENSITIVE_TOOLS)
        args = call.get("args", {})

        # 结构化审批数据：前端据此渲染"审批卡"（action / target / risk / 人类可读摘要）
        payload = {
            "action": call["name"],
            "args": args,
            "risk": "high",
            "message": (
                f"⚠️ 高危操作确认\n"
                f"操作：{call['name']}\n"
                f"目标：{args.get('target', '（未指定）')}\n"
                f"原因：{args.get('reason', '（未填写）')}\n"
                f"该操作不可逆，是否继续执行？"
            ),
        }

        # 暂停！decision 是前端传回的 {"approved": bool, "comment": str}
        decision = interrupt(payload)

        if decision.get("approved"):
            # 人批准 → 真正执行高危工具（只在人工确认后才执行，杜绝 agent 自作主张）
            result = TOOL_BY_NAME[call["name"]].invoke(call)
            return {
                "messages": [ToolMessage(content=str(result), tool_call_id=call["id"])]
            }
        else:
            # 人拒绝 → 把"被拒"作为工具结果喂回 agent，让它换方案
            return {
                "messages": [
                    ToolMessage(
                        content=f"用户拒绝了 {call['name']} 操作（备注：{decision.get('comment', '')}）。"
                        f"请勿再次尝试该高危操作，改用安全方案或在回复中说明无法执行。",
                        tool_call_id=call["id"],
                    )
                ]
            }

    def route(state: MessagesState) -> str:
        """条件边：根据 agent 上次输出的 tool_calls 决定下一步去哪。"""
        last = state["messages"][-1]
        if not getattr(last, "tool_calls", None):
            return END  # 没调工具 → 直接结束
        if any(tc["name"] in SENSITIVE_TOOLS for tc in last.tool_calls):
            return "human_approval"  # 有高危调用 → 暂停等人
        return "tools"  # 普通工具 → 正常执行

    builder.add_node("agent", agent)
    builder.add_node("tools", ToolNode([calculator]))  # 普通工具走标准 ToolNode
    builder.add_node("human_approval", human_approval)  # 高危工具走人工审批
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", route)
    builder.add_edge("tools", "agent")
    builder.add_edge("human_approval", "agent")


def build_graph(model, checkpointer=None) -> object:
    """组装 HITL 图。

    参数：
      model        —— LLM 实例（测试传剧本替身）
      checkpointer —— 记忆存档器（None → InMemorySaver）
                      **HITL 必须依赖 checkpointer**：interrupt 的断点要落库才能恢复，
                      没记忆的图调 interrupt 会直接报错。

    暴露测试钩子：build_graph 返回的 compiled graph 上，`_deleted_log` 模块变量
    记录已删除项——测试可断言"批准才真正执行"。
    """
    builder = StateGraph(MessagesState)
    _build_graph_nodes_and_edges(builder, model)
    return builder.compile(checkpointer=checkpointer or InMemorySaver())


def get_deleted_log() -> list[str]:
    """测试用：返回本进程内"已删除"的数据标识列表。"""
    return _deleted_log

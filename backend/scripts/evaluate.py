"""砖 7：evals（评估）示例。

什么是 eval？一句话：用一组"期望输入 → 期望输出"的用例，自动给 Agent 打分，
而不是靠人肉看每次对话。生产中它就是回归测试——改了 prompt/工具，跑一遍 eval
看分数有没有掉。

本脚本给两条路径：
1. run_offline_eval()：零 token。用替身模型跑预置用例，按"最终回复是否含关键子串"
   这个最小指标打分，演示 eval 的完整骨架（用例 → 跑 → 评分 → 报告）。
2. run_langsmith_eval()：接 LangSmith 的真实评估模板（拉线上 trace、用评测函数
   打分），需要 LANGSMITH_API_KEY，本地无 key 时打印提示后跳过。教学展示用。
"""

import sys
from pathlib import Path

# 让脚本能独立运行（直接 `python scripts/evaluate.py`）——把 backend/ 加入模块搜索路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from langchain_core.messages import AIMessage, HumanMessage

from app.graphs.brick_07_engineering import build_graph

# ---- 离线用例：query + 期望在最终回复里出现的子串（最小"正确性"指标）----
EVAL_CASES = [
    {"query": "12*12 等于多少", "expect": "144"},
    {"query": "北京天气如何", "expect": "晴"},
]


class ScriptedModel:
    """替身：按用例顺序返回"含期望子串"的回复（不花 token，只为跑通 eval 框架）。"""

    def __init__(self):
        self.idx = 0

    def bind_tools(self, tools, **kwargs):
        return self

    def invoke(self, messages, **kwargs):
        case = EVAL_CASES[self.idx % len(EVAL_CASES)]
        self.idx += 1
        return AIMessage(content=f"{case['expect']}（这是模拟回复）")


def run_offline_eval() -> bool:
    graph = build_graph(ScriptedModel())
    passed = 0
    print(f"=== 离线 eval（{len(EVAL_CASES)} 用例）===")
    for i, case in enumerate(EVAL_CASES):
        state = graph.invoke({"messages": [HumanMessage(content=case["query"])]})
        reply = state["messages"][-1].content
        ok = case["expect"] in reply
        passed += ok
        print(f"[{'PASS' if ok else 'FAIL'}] 用例{i+1}: {case['query']!r} -> 期望含 {case['expect']!r}")
    print(f"得分：{passed}/{len(EVAL_CASES)}")
    return passed == len(EVAL_CASES)


def run_langsmith_eval() -> None:
    """LangSmith 评估模板（教学展示，需 LANGSMITH_API_KEY）。

    用 importlib.util.find_spec 检测 SDK 是否安装，避免未安装时硬 import 报错。
    """
    import importlib.util

    if importlib.util.find_spec("langsmith") is None:
        print("未安装 langsmith SDK，跳过；生产可 `uv add langsmith` 后运行。")
        return

    # —— 以下为生产可用模板，配好 LANGSMITH_API_KEY 后取消注释即可 ——
    # from langsmith import Client
    # from langsmith.evaluation import evaluate
    #
    # def correctness(run, example):
    #     # 真实场景里用 LLM-as-judge 或规则判断最终回答是否正确
    #     return {"key": "correctness", "score": 1.0 if "晴" in str(run.outputs) else 0.0}
    #
    # evaluate(Client(), "agent-bricks", evaluators=[correctness])
    print("LangSmith eval 模板就绪（需 LANGSMITH_API_KEY）；配置后取消注释 evaluate 调用即可。")


if __name__ == "__main__":
    ok = run_offline_eval()
    run_langsmith_eval()
    raise SystemExit(0 if ok else 1)

#!/usr/bin/env bash
# teach.sh — 录课联动小工具（双屏：左教案、右代码）
#
#   ./scripts/teach.sh NN     切到第 NN 课（0-8）：右边代码 → brick-NN tag，左边教案 → 第 NN 课
#   ./scripts/teach.sh main   回到 main 分支（代码与教案恢复最新）
#
# 设计要点：
# - 教案常驻 main 分支的 docs/brick-NN-teaching-plan.md，**不进 tag**。tag 是代码历史快照，
#   塞进文档会污染 git show / git diff 的回看能力，所以让文档与 tag 解耦。
# - 脚本从 main 读出对应教案，写到项目根的 .teaching-current.md（已 gitignore，不受 tag 切换
#   影响）。左屏编辑器固定打开这**一个**文件即可，每次运行脚本它会被替换成当前课的教案。
# - 右边 codebuddy 切到 brick-NN tag，看到的就是那一课的代码快照。
# - 想改教案正文（如录后回写），请改 main 上的 docs/brick-NN-teaching-plan.md 源文件，
#   不要改 .teaching-current.md（会被下次运行覆盖）。

set -euo pipefail

ROOT="$(git rev-parse --show-toplevel)"
CURRENT="$ROOT/.teaching-current.md"

usage() {
  echo "用法："
  echo "  ./scripts/teach.sh NN     切到第 NN 课（0-8）：右边代码→brick-NN，左边教案→第 NN 课"
  echo "  ./scripts/teach.sh main   回到 main 分支"
}

arg="${1:-}"
[[ -n "$arg" ]] || { usage; exit 1; }

# 回主分支
if [[ "$arg" == "main" ]]; then
  if ! git -C "$ROOT" diff --quiet || ! git -C "$ROOT" diff --cached --quiet; then
    echo "⚠️  工作区有未提交改动，请先 commit 或 stash 再切换："
    git -C "$ROOT" status --short
    exit 1
  fi
  git -C "$ROOT" switch main
  echo "✅ 已回到 main 分支（代码与教案均为最新）"
  exit 0
fi

# 校验课号 0-8
[[ "$arg" =~ ^[0-8]$ ]] || { echo "❌ 课号须为 0-8 的整数，或 main"; usage; exit 1; }

nn=$(printf "%02d" "$arg")
tag="brick-$nn"
plan="docs/brick-$nn-teaching-plan.md"

git -C "$ROOT" rev-parse -q --verify "refs/tags/$tag" >/dev/null || { echo "❌ 找不到 tag：$tag"; exit 1; }
git -C "$ROOT" cat-file -e "main:$plan" 2>/dev/null || { echo "❌ main 上找不到教案：$plan"; exit 1; }

# 1) 左边教案：从 main 读，写到固定文件（不受 tag 切换影响）
git -C "$ROOT" show "main:$plan" > "$CURRENT"
echo "✅ 左边教案 → ${CURRENT}（左屏编辑器固定打开此文件）"

# 2) 右边代码：切到对应 tag（有未提交改动则拒绝，避免误丢）
if ! git -C "$ROOT" diff --quiet || ! git -C "$ROOT" diff --cached --quiet; then
  echo "⚠️  工作区有未提交改动，无法安全切到 ${tag}。请先 commit 或 stash。"
  git -C "$ROOT" status --short
  echo "（左边教案已更新，但右边代码未切换）"
  exit 1
fi

git -C "$ROOT" switch --detach "$tag"
echo "✅ 右边代码 → $tag"
echo "—— 现在：左边看 .teaching-current.md，右边看 $tag 的代码 ——"

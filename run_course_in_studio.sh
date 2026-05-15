#!/usr/bin/env bash
#
# 作用：
#   在项目根目录提供课程级 LangGraph Studio 启动入口，
#   读取课程 ID 与课次编号后向本地 LangGraph Agent Server 提交 system_a run。
#
# 调用场景：
#   该脚本保留为历史入口；当前仓库已改用 Phoenix 自动埋点，
#   这里只保留帮助信息与停用提示，避免继续走旧的 LangSmith Studio 提交流程。

set -euo pipefail

SCRIPT_DIR="$(
  cd "$(dirname "${BASH_SOURCE[0]}")" && pwd
)"
PROJECT_ROOT="$SCRIPT_DIR"
COURSE_ID="${1:-}"
LESSON_ID="${2:-}"
SERVER_URL="http://127.0.0.1:2024"
STUDIO_URL="https://smith.langchain.com/studio/?baseUrl=${SERVER_URL}"
PHOENIX_URL="http://127.0.0.1:6006"

# 作用：
#   校验关键外部命令是否存在，避免运行到一半才发现本地环境缺失。
require_command() {
  local cmd="$1"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "缺少依赖命令: $cmd" >&2
    exit 1
  fi
}

# 作用：
#   交互式读取必填参数；如果调用者已通过位置参数传入，则直接复用。
prompt_required_value() {
  local prompt_text="$1"
  local current_value="$2"
  local input_value=""

  if [[ -n "$current_value" ]]; then
    printf '%s' "$current_value"
    return 0
  fi

  while [[ -z "$input_value" ]]; do
    read -r -p "$prompt_text" input_value
  done

  printf '%s' "$input_value"
}

# 作用：
#   输出脚本帮助信息，说明两步式 Studio 调试流程和默认 server 地址。
usage() {
  cat <<EOF
用法:
  ./run_course_in_studio.sh [course_id] [lesson_id]

说明:
  1. 该 LangSmith Studio 课程提交入口已停用。
  2. 当前推荐方式是启动本地 Phoenix 后，直接运行：
     ./run_course_in_tmux.sh <course_id> <lesson_id>
  3. Phoenix UI：
     ${PHOENIX_URL}
  4. 历史上这里会把课程输入提交到：
     ${SERVER_URL}
     并在 ${STUDIO_URL} 观察运行，但现在默认不再推荐。

示例:
  ./run_course_in_studio.sh
  ./run_course_in_studio.sh 71998 1
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

if [[ "$#" -gt 2 ]]; then
  echo "参数过多。" >&2
  usage
  exit 1
fi

echo "该 LangSmith Studio 入口已停用，请改用 Phoenix: ${PHOENIX_URL}" >&2
exit 1

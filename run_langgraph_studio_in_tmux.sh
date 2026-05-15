#!/usr/bin/env bash
#
# 作用：
#   在项目根目录提供 LangGraph Studio 本地调试入口，
#   使用专用 tmux 会话启动 `langgraph dev` 本地 Agent Server。
#
# 调用场景：
#   该脚本保留为历史入口；当前仓库已改用本地 Phoenix 观察 trace，
#   这里只保留帮助信息与停用提示，避免误用旧的 LangSmith Studio 流程。

set -euo pipefail

SCRIPT_DIR="$(
  cd "$(dirname "${BASH_SOURCE[0]}")" && pwd
)"
PROJECT_ROOT="$SCRIPT_DIR"
SESSION_NAME="study-content-opt-studio"
WINDOW_NAME="langgraph-dev"
SERVER_HOST="127.0.0.1"
SERVER_PORT=2024
NO_ATTACH=false
STUDIO_URL="https://smith.langchain.com/studio/?baseUrl=http://${SERVER_HOST}:${SERVER_PORT}"
PHOENIX_URL="http://127.0.0.1:6006"

# 作用：
#   校验关键外部命令是否存在，避免进入 tmux 后才发现依赖缺失。
require_command() {
  local cmd="$1"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "缺少依赖命令: $cmd" >&2
    exit 1
  fi
}

# 作用：
#   输出脚本帮助信息，说明本地 Agent Server、Studio 地址和附着行为。
usage() {
  cat <<EOF
用法:
  ./run_langgraph_studio_in_tmux.sh [--no-attach]

说明:
  1. 该 LangSmith Studio 调试入口已停用，仅保留为历史脚本。
  2. 当前推荐方式是先启动本地 Phoenix，再直接运行：
     ./run_course_in_tmux.sh <course_id> <lesson_id>
  3. Phoenix UI：
     ${PHOENIX_URL}
  4. 历史上这里会使用 tmux 会话 \`${SESSION_NAME}\` 启动 langgraph dev，
     但现在默认不再推荐这条链路。

示例:
  ./run_langgraph_studio_in_tmux.sh
  ./run_langgraph_studio_in_tmux.sh --no-attach
EOF
}

# 作用：
#   解析有限的脚本参数，保持 Studio 调试入口简单稳定。
parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --no-attach)
        NO_ATTACH=true
        shift
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        echo "未知参数: $1" >&2
        usage
        exit 1
        ;;
    esac
  done
}

# 作用：
#   生成需要发送到 tmux 交互 shell 的 LangGraph dev server 启动命令。
build_langgraph_command() {
  printf 'cd %q && echo "[study-content-opt] Studio: %s" && uv run langgraph dev --config langgraph.json --host %q --port %q --no-browser; status=$?; echo; echo "[study-content-opt] LangGraph dev server 结束，退出码: ${status}"' \
    "$PROJECT_ROOT" \
    "$STUDIO_URL" \
    "$SERVER_HOST" \
    "$SERVER_PORT"
}

# 作用：
#   仅清理本脚本自己的 Studio 会话，避免影响课程处理或前后端联调会话。
reset_studio_session() {
  if tmux has-session -t "$SESSION_NAME" 2>/dev/null; then
    tmux kill-session -t "$SESSION_NAME"
  fi

  tmux new-session -d -s "$SESSION_NAME" -n "$WINDOW_NAME" "bash -i" >/dev/null
}

# 作用：
#   在 tmux 会话中注入 LangGraph dev server 启动命令。
start_langgraph_server() {
  tmux send-keys -t "$SESSION_NAME:$WINDOW_NAME" "$(build_langgraph_command)" C-m
  tmux select-window -t "$SESSION_NAME:$WINDOW_NAME"
}

# 作用：
#   根据当前终端环境决定是切换到 Studio 会话还是仅在后台启动。
attach_or_switch_session() {
  if [[ "$NO_ATTACH" == "true" ]]; then
    echo "LangGraph dev server 已在 tmux 会话 ${SESSION_NAME} 中启动。"
    echo "Studio: ${STUDIO_URL}"
    return 0
  fi

  if [[ -n "${TMUX:-}" ]]; then
    tmux switch-client -t "$SESSION_NAME"
  else
    exec tmux attach-session -t "$SESSION_NAME"
  fi
}

parse_args "$@"
echo "该 LangSmith Studio 入口已停用，请改用 Phoenix: ${PHOENIX_URL}" >&2
exit 1

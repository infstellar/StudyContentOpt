#!/usr/bin/env bash
#
# 作用：
#   在项目根目录提供一个统一的本地联调入口，
#   使用专用 tmux 会话同时启动后端 Web 服务与前端 Vite 开发服务。
#
# 调用场景：
#   开发者希望一条命令重启并进入前后端联调环境，而不手动分别启动多个长期进程。

set -euo pipefail

SCRIPT_DIR="$(
  cd "$(dirname "${BASH_SOURCE[0]}")" && pwd
)"
PROJECT_ROOT="$SCRIPT_DIR"
SESSION_NAME="study-content-opt-dev"
BACKEND_WINDOW_NAME="backend"
FRONTEND_WINDOW_NAME="frontend"
BACKEND_PORT=8174
FRONTEND_PORT=5174
NO_ATTACH=false

# 作用：
#   校验关键外部命令是否存在，避免脚本进入半启动状态。
require_command() {
  local cmd="$1"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "缺少依赖命令: $cmd" >&2
    exit 1
  fi
}

# 作用：
#   输出脚本帮助信息，明确专用会话、默认端口和附着行为。
usage() {
  cat <<EOF
用法:
  ./run_dev_stack_in_tmux.sh [--no-attach]

说明:
  1. 脚本会使用专用 tmux 会话 \`${SESSION_NAME}\` 启动本项目本地联调环境。
  2. 如果会话已存在，脚本会先 kill 掉旧会话，再重新启动前后端。
  3. 后端默认启动命令：
     uv run study-content-opt webapp --host 0.0.0.0 --port ${BACKEND_PORT}
  4. 前端默认启动命令：
     npm run dev -- --strictPort
  5. 前端默认端口为 ${FRONTEND_PORT}，后端默认端口为 ${BACKEND_PORT}。
  6. 默认行为是在启动后切换或附着到 \`${SESSION_NAME}\`；
     传入 --no-attach 时只启动，不切换当前终端。

示例:
  ./run_dev_stack_in_tmux.sh
  ./run_dev_stack_in_tmux.sh --no-attach
EOF
}

# 作用：
#   解析有限的脚本参数，保持本地联调入口简单可记。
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
#   生成需要发送到 tmux 交互 shell 的后端启动命令。
build_backend_command() {
  printf 'cd %q && uv run study-content-opt webapp --host 0.0.0.0 --port %q; status=$?; echo; echo "[study-content-opt] 后端结束，退出码: ${status}"' \
    "$PROJECT_ROOT" \
    "$BACKEND_PORT"
}

# 作用：
#   生成需要发送到 tmux 交互 shell 的前端启动命令。
#   这里显式补上 `--strictPort`，避免 Vite 静默漂移到其他端口后让代理配置与访问习惯失配。
build_frontend_command() {
  printf 'cd %q && npm run dev -- --strictPort; status=$?; echo; echo "[study-content-opt] 前端结束，退出码: ${status}"' \
    "$PROJECT_ROOT/frontend/render-basic"
}

# 作用：
#   仅清理本脚本自己的开发会话，避免误伤课程处理会话或其他 tmux 工作区。
reset_dev_session() {
  if tmux has-session -t "$SESSION_NAME" 2>/dev/null; then
    tmux kill-session -t "$SESSION_NAME"
  fi

  tmux new-session -d -s "$SESSION_NAME" -n "$BACKEND_WINDOW_NAME" "bash -i" >/dev/null
  tmux new-window -d -t "$SESSION_NAME" -n "$FRONTEND_WINDOW_NAME" "bash -i" >/dev/null
}

# 作用：
#   在新的 tmux 开发会话中注入前后端启动命令，并选中后端窗口作为默认入口。
start_dev_processes() {
  tmux send-keys -t "$SESSION_NAME:$BACKEND_WINDOW_NAME" "$(build_backend_command)" C-m
  tmux send-keys -t "$SESSION_NAME:$FRONTEND_WINDOW_NAME" "$(build_frontend_command)" C-m
  tmux select-window -t "$SESSION_NAME:$BACKEND_WINDOW_NAME"
}

# 作用：
#   根据当前终端环境决定是切换到开发会话还是仅在后台保留。
attach_or_switch_session() {
  if [[ "$NO_ATTACH" == "true" ]]; then
    return 0
  fi

  if [[ -n "${TMUX:-}" ]]; then
    tmux switch-client -t "$SESSION_NAME"
  else
    exec tmux attach-session -t "$SESSION_NAME"
  fi
}

parse_args "$@"

require_command tmux
require_command uv
require_command npm

reset_dev_session
start_dev_processes
attach_or_switch_session

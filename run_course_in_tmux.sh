#!/usr/bin/env bash
#
# 作用：
#   在项目根目录提供一个交互式入口，读取课程 ID 与课次编号后，
#   自动在 tmux 中执行 `uv run study-content-opt run`。
#
# 调用场景：
#   开发者希望快速启动某个课程目录的处理任务，并让当前终端立即切换到对应的 tmux 会话。

set -euo pipefail

SCRIPT_DIR="$(
  cd "$(dirname "${BASH_SOURCE[0]}")" && pwd
)"
PROJECT_ROOT="$SCRIPT_DIR"
SESSION_NAME="study-content-opt"
COURSE_ID="${1:-}"
LESSON_ID="${2:-}"

# 作用：
#   校验运行所需的外部命令是否可用，避免进入 tmux 后才发现依赖缺失。
require_command() {
  local cmd="$1"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "缺少依赖命令: $cmd" >&2
    exit 1
  fi
}

# 作用：
#   交互式读取必填参数；如果调用者已通过位置参数传入，则直接复用。
#
# 关键输入输出：
#   输入为提示文案和当前值；输出为最终的非空字符串。
#
# 调用场景：
#   用户直接执行脚本且未传完整参数时，用于补齐 `course_id` 和课次编号。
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
#   校验输入是否为纯数字，避免拼接出错误的课程目录路径。
validate_numeric_id() {
  local field_name="$1"
  local field_value="$2"

  if [[ ! "$field_value" =~ ^[0-9]+$ ]]; then
    echo "$field_name 必须是纯数字，当前值: $field_value" >&2
    exit 1
  fi
}

# 作用：
#   生成需要在交互 shell 中执行的课程处理命令。
#
# 关键输入输出：
#   输入为课程目录与产物目录绝对路径；输出为一条可直接发送到 tmux pane 的命令字符串。
#
# 调用场景：
#   创建好 tmux 会话或窗口后，通过 `tmux send-keys` 注入命令，使其进入 shell 历史。
build_run_command() {
  local course_dir="$1"
  local output_dir="$2"

  printf 'cd %q && uv run study-content-opt run --course-dir %q --output-dir %q; status=$?; echo; echo "[study-content-opt] 任务结束，退出码: ${status}"' \
    "$PROJECT_ROOT" \
    "$course_dir" \
    "$output_dir"
}

# 作用：
#   在 tmux 中创建目标会话或窗口，并返回可供后续发送命令的 pane 目标。
#
# 关键输入输出：
#   输入为 session 名和窗口名；输出为 `session:window` 形式的 tmux 目标字符串。
#
# 调用场景：
#   课程任务启动前调用，确保后续命令发送到一个交互式 bash pane。
create_tmux_target() {
  local session_name="$1"
  local window_name="$2"

  if tmux has-session -t "$session_name" 2>/dev/null; then
    tmux new-window -d -t "$session_name" -n "$window_name" "bash -i" >/dev/null
  else
    tmux new-session -d -s "$session_name" -n "$window_name" "bash -i" >/dev/null
  fi

  printf '%s:%s' "$session_name" "$window_name"
}

# 作用：
#   基于目标课程生成窗口名；如重名则追加递增后缀，避免打断已有 tmux 窗口中的任务。
#
# 关键输入输出：
#   输入为 session 名和基础窗口名；输出为当前可用的窗口名。
resolve_window_name() {
  local session_name="$1"
  local base_window_name="$2"
  local candidate_name="$base_window_name"
  local suffix_index=1

  if tmux has-session -t "$session_name" 2>/dev/null; then
    while tmux list-windows -t "$session_name" -F '#W' | grep -Fxq "$candidate_name"; do
      candidate_name="${base_window_name}-${suffix_index}"
      suffix_index=$((suffix_index + 1))
    done
  fi

  printf '%s' "$candidate_name"
}

usage() {
  cat <<'EOF'
用法:
  ./run_course_in_tmux.sh [course_id] [lesson_id]

说明:
  1. 不传参数时，脚本会交互式询问 course_id 和 lesson_id。
  2. 脚本会在 tmux 会话中执行：
     uv run study-content-opt run --course-dir courses/<course_id>/<lesson_id> --output-dir artifacts/courses_<course_id>_<lesson_id>
  3. 执行后会自动切换当前终端到对应 tmux 会话。

示例:
  ./run_course_in_tmux.sh
  ./run_course_in_tmux.sh 71998 1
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

require_command tmux
require_command uv

COURSE_ID="$(prompt_required_value '请输入 course_id: ' "$COURSE_ID")"
LESSON_ID="$(prompt_required_value '请输入课次编号（如 1）: ' "$LESSON_ID")"

validate_numeric_id "course_id" "$COURSE_ID"
validate_numeric_id "lesson_id" "$LESSON_ID"

COURSE_DIR="$PROJECT_ROOT/courses/$COURSE_ID/$LESSON_ID"
OUTPUT_DIR="$PROJECT_ROOT/artifacts/courses_${COURSE_ID}_${LESSON_ID}"
WINDOW_NAME="$(resolve_window_name "$SESSION_NAME" "course-${COURSE_ID}-${LESSON_ID}")"
TMUX_TARGET=""
RUN_COMMAND="$(build_run_command "$COURSE_DIR" "$OUTPUT_DIR")"

if [[ ! -d "$COURSE_DIR" ]]; then
  echo "课程目录不存在: $COURSE_DIR" >&2
  exit 1
fi

mkdir -p "$PROJECT_ROOT/artifacts"

TMUX_TARGET="$(create_tmux_target "$SESSION_NAME" "$WINDOW_NAME")"
tmux send-keys -t "$TMUX_TARGET" "$RUN_COMMAND" C-m

tmux select-window -t "$SESSION_NAME:$WINDOW_NAME"

if [[ -n "${TMUX:-}" ]]; then
  tmux switch-client -t "$SESSION_NAME"
else
  exec tmux attach-session -t "$SESSION_NAME"
fi

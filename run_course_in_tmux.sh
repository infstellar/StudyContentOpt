#!/usr/bin/env bash
#
# 作用：
#   在 tmux 中启动现有课程生成命令，并提供失败重试与 SMTP 通知。
#
# 调用场景：
#   开发者临时运行尚待后续 change 收口到 HTTP 的生成链路。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$SCRIPT_DIR"
SESSION_NAME="study-content-opt"
COURSE_ID=""
LESSON_ID=""
COURSE_TMUX_RETRY_ENABLED="true"
COURSE_TMUX_RETRY_DELAY_SECONDS="60"
COURSE_TMUX_MAX_RETRIES="6"
COURSE_TMUX_SMTP_HOST=""
COURSE_TMUX_SMTP_PORT="587"
COURSE_TMUX_SMTP_USERNAME=""
COURSE_TMUX_SMTP_PASSWORD=""
COURSE_TMUX_SMTP_USE_TLS="true"
COURSE_TMUX_SMTP_FROM=""
COURSE_TMUX_SMTP_TO=""

usage() {
  cat <<'EOF'
用法:
  ./run_course_in_tmux.sh [course_id] [lesson_id]

说明:
  1. 不传参数时，脚本会交互式询问 course_id 和规范 lesson_id。
  2. 脚本只启动现有 System A 与 System B 生成命令，不维护课程源数据。
  3. 生成命令本身尚未收口 HTTP，将由 scope-generation-output-by-user 处理。
  4. 任务失败时默认 60 秒后重试，最多重试 6 次；可用
     SCO_COURSE_TMUX_RETRY_* 配置。
  5. 每次重试前按 SCO_COURSE_TMUX_SMTP_* 配置尽力发送邮件通知。

示例:
  ./run_course_in_tmux.sh
  ./run_course_in_tmux.sh 71998 524638
EOF
}

parse_args() {
  while [[ "$#" -gt 0 ]]; do
    case "$1" in
      -h|--help)
        usage
        exit 0
        ;;
      -*)
        echo "未知参数: $1" >&2
        usage >&2
        exit 1
        ;;
      *)
        if [[ -z "$COURSE_ID" ]]; then
          COURSE_ID="$1"
        elif [[ -z "$LESSON_ID" ]]; then
          LESSON_ID="$1"
        else
          echo "参数过多。" >&2
          exit 1
        fi
        shift
        ;;
    esac
  done
}

require_command() {
  local command_name="$1"
  if ! command -v "$command_name" >/dev/null 2>&1; then
    echo "缺少依赖命令: $command_name" >&2
    exit 1
  fi
}

prompt_required_value() {
  local prompt_text="$1"
  local current_value="$2"
  local input_value=""
  if [[ -n "$current_value" ]]; then
    printf '%s' "$current_value"
    return
  fi
  while [[ -z "$input_value" ]]; do
    read -r -p "$prompt_text" input_value
  done
  printf '%s' "$input_value"
}

validate_numeric_id() {
  local field_name="$1"
  local field_value="$2"
  if [[ ! "$field_value" =~ ^[0-9]+$ ]]; then
    echo "$field_name 必须是纯数字，当前值: $field_value" >&2
    exit 1
  fi
}

load_course_tmux_config() {
  python3 - "$PROJECT_ROOT/.env" <<'PY'
from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path

env_path = Path(sys.argv[1])
defaults = {
    "SCO_COURSE_TMUX_RETRY_ENABLED": "true",
    "SCO_COURSE_TMUX_RETRY_DELAY_SECONDS": "60",
    "SCO_COURSE_TMUX_MAX_RETRIES": "6",
    "SCO_COURSE_TMUX_SMTP_HOST": "",
    "SCO_COURSE_TMUX_SMTP_PORT": "587",
    "SCO_COURSE_TMUX_SMTP_USERNAME": "",
    "SCO_COURSE_TMUX_SMTP_PASSWORD": "",
    "SCO_COURSE_TMUX_SMTP_USE_TLS": "true",
    "SCO_COURSE_TMUX_SMTP_FROM": "",
    "SCO_COURSE_TMUX_SMTP_TO": "",
}


def parse_value(raw_value: str) -> str:
    """解析常见 dotenv 值，不执行 shell 表达式。"""

    try:
        parts = shlex.split(raw_value, comments=True, posix=True)
    except ValueError:
        return raw_value.strip()
    return " ".join(parts)


dotenv_values: dict[str, str] = {}
if env_path.is_file():
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        key, value = line.split("=", 1)
        key = key.strip()
        if key in defaults:
            dotenv_values[key] = parse_value(value.strip())

for key, default in defaults.items():
    value = os.environ.get(key, dotenv_values.get(key, default))
    print(f"{key}={shlex.quote(value)}")
PY
}

load_and_validate_course_tmux_config() {
  source <(load_course_tmux_config)
  COURSE_TMUX_RETRY_ENABLED="$SCO_COURSE_TMUX_RETRY_ENABLED"
  COURSE_TMUX_RETRY_DELAY_SECONDS="$SCO_COURSE_TMUX_RETRY_DELAY_SECONDS"
  COURSE_TMUX_MAX_RETRIES="$SCO_COURSE_TMUX_MAX_RETRIES"
  COURSE_TMUX_SMTP_HOST="$SCO_COURSE_TMUX_SMTP_HOST"
  COURSE_TMUX_SMTP_PORT="$SCO_COURSE_TMUX_SMTP_PORT"
  COURSE_TMUX_SMTP_USERNAME="$SCO_COURSE_TMUX_SMTP_USERNAME"
  COURSE_TMUX_SMTP_PASSWORD="$SCO_COURSE_TMUX_SMTP_PASSWORD"
  COURSE_TMUX_SMTP_USE_TLS="$SCO_COURSE_TMUX_SMTP_USE_TLS"
  COURSE_TMUX_SMTP_FROM="$SCO_COURSE_TMUX_SMTP_FROM"
  COURSE_TMUX_SMTP_TO="$SCO_COURSE_TMUX_SMTP_TO"
  if [[ ! "$COURSE_TMUX_RETRY_DELAY_SECONDS" =~ ^[0-9]+$ ]]; then
    echo "SCO_COURSE_TMUX_RETRY_DELAY_SECONDS 必须是非负整数。" >&2
    exit 1
  fi
  if [[ ! "$COURSE_TMUX_MAX_RETRIES" =~ ^[0-9]+$ ]]; then
    echo "SCO_COURSE_TMUX_MAX_RETRIES 必须是非负整数。" >&2
    exit 1
  fi
}

write_course_tmux_wrapper() {
  local course_id="$1"
  local lesson_id="$2"
  local window_name="$3"
  local wrapper_dir="$PROJECT_ROOT/artifacts/course_tmux_wrappers"
  local wrapper_path="$wrapper_dir/course-$course_id-$lesson_id-$$.sh"
  mkdir -p "$wrapper_dir"
  {
    cat <<'SH'
#!/usr/bin/env bash
set -uo pipefail
SH
    printf 'cd %q\n' "$PROJECT_ROOT"
    printf 'export SCO_COURSE_TMUX_RETRY_ENABLED=%q\n' "$COURSE_TMUX_RETRY_ENABLED"
    printf 'export SCO_COURSE_TMUX_RETRY_DELAY_SECONDS=%q\n' "$COURSE_TMUX_RETRY_DELAY_SECONDS"
    printf 'export SCO_COURSE_TMUX_MAX_RETRIES=%q\n' "$COURSE_TMUX_MAX_RETRIES"
    printf 'export SCO_COURSE_TMUX_SMTP_HOST=%q\n' "$COURSE_TMUX_SMTP_HOST"
    printf 'export SCO_COURSE_TMUX_SMTP_PORT=%q\n' "$COURSE_TMUX_SMTP_PORT"
    printf 'export SCO_COURSE_TMUX_SMTP_USERNAME=%q\n' "$COURSE_TMUX_SMTP_USERNAME"
    printf 'export SCO_COURSE_TMUX_SMTP_PASSWORD=%q\n' "$COURSE_TMUX_SMTP_PASSWORD"
    printf 'export SCO_COURSE_TMUX_SMTP_USE_TLS=%q\n' "$COURSE_TMUX_SMTP_USE_TLS"
    printf 'export SCO_COURSE_TMUX_SMTP_FROM=%q\n' "$COURSE_TMUX_SMTP_FROM"
    printf 'export SCO_COURSE_TMUX_SMTP_TO=%q\n' "$COURSE_TMUX_SMTP_TO"
    printf 'export SCO_COURSE_TMUX_COURSE_ID=%q\n' "$course_id"
    printf 'export SCO_COURSE_TMUX_LESSON_ID=%q\n' "$lesson_id"
    printf 'export SCO_COURSE_TMUX_WINDOW_NAME=%q\n' "$window_name"
    printf 'run_system_a() { uv run study-content-opt run --course-id %q --lesson-id %q; }\n' \
      "$course_id" "$lesson_id"
    printf 'run_system_b() { uv run study-content-opt enrich-material --course-id %q --lesson-id %q; }\n' \
      "$course_id" "$lesson_id"
    cat <<'SH'

send_retry_email() {
  python3 - "$1" "$2" <<'PY'
import os
import smtplib
import ssl
import sys
from email.message import EmailMessage

host = os.environ.get("SCO_COURSE_TMUX_SMTP_HOST", "").strip()
from_addr = os.environ.get("SCO_COURSE_TMUX_SMTP_FROM", "").strip()
to_addr = os.environ.get("SCO_COURSE_TMUX_SMTP_TO", "").strip()
if not host or not from_addr or not to_addr:
    raise SystemExit(0)
port = int(os.environ.get("SCO_COURSE_TMUX_SMTP_PORT", "587"))
message = EmailMessage()
message["Subject"] = (
    "[study-content-opt] 课程任务失败，将重试 "
    f"{os.environ['SCO_COURSE_TMUX_COURSE_ID']}/"
    f"{os.environ['SCO_COURSE_TMUX_LESSON_ID']}"
)
message["From"] = from_addr
message["To"] = to_addr
message.set_content(f"exit_status={sys.argv[1]}\nnext_retry={sys.argv[2]}")
try:
    use_tls = os.environ.get("SCO_COURSE_TMUX_SMTP_USE_TLS", "true").lower() in {
        "1", "true", "yes", "on"
    }
    username = os.environ.get("SCO_COURSE_TMUX_SMTP_USERNAME", "")
    password = os.environ.get("SCO_COURSE_TMUX_SMTP_PASSWORD", "")
    if use_tls and port == 465:
        client_context = smtplib.SMTP_SSL(host, port, timeout=20)
    else:
        client_context = smtplib.SMTP(host, port, timeout=20)
    with client_context as smtp:
        if use_tls and port != 465:
            smtp.starttls(context=ssl.create_default_context())
        if username:
            smtp.login(username, password)
        smtp.send_message(message)
except Exception as error:
    print(f"[study-content-opt] SMTP 通知发送失败: {error}", file=sys.stderr)
PY
}

attempt=0
while true; do
  status=0
  run_system_a || status=$?
  if [[ "$status" -eq 0 ]]; then
    run_system_b || status=$?
  fi
  if [[ "$status" -eq 0 ]]; then
    echo "[study-content-opt] 任务结束，退出码: 0"
    exit 0
  fi
  if [[ "$SCO_COURSE_TMUX_RETRY_ENABLED" != "true" && "$SCO_COURSE_TMUX_RETRY_ENABLED" != "1" ]]; then
    exit "$status"
  fi
  if [[ "$attempt" -ge "$SCO_COURSE_TMUX_MAX_RETRIES" ]]; then
    exit "$status"
  fi
  send_retry_email "$status" "$((attempt + 1))" || true
  sleep "$SCO_COURSE_TMUX_RETRY_DELAY_SECONDS"
  attempt=$((attempt + 1))
done
SH
  } >"$wrapper_path"
  chmod 700 "$wrapper_path"
  printf '%s' "$wrapper_path"
}

resolve_window_name() {
  local session_name="$1"
  local base_name="$2"
  local candidate="$base_name"
  local suffix=1
  if tmux has-session -t "$session_name" 2>/dev/null; then
    while tmux list-windows -t "$session_name" -F '#W' | grep -Fxq "$candidate"; do
      candidate="$base_name-$suffix"
      suffix=$((suffix + 1))
    done
  fi
  printf '%s' "$candidate"
}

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

parse_args "$@"
require_command tmux
require_command uv
require_command python3
load_and_validate_course_tmux_config

COURSE_ID="$(prompt_required_value '请输入 course_id: ' "$COURSE_ID")"
LESSON_ID="$(prompt_required_value '请输入规范 lesson_id: ' "$LESSON_ID")"
validate_numeric_id "course_id" "$COURSE_ID"
validate_numeric_id "lesson_id" "$LESSON_ID"

WINDOW_NAME="$(resolve_window_name "$SESSION_NAME" "course-$COURSE_ID-$LESSON_ID")"
WRAPPER_PATH="$(write_course_tmux_wrapper "$COURSE_ID" "$LESSON_ID" "$WINDOW_NAME")"
TMUX_TARGET="$(create_tmux_target "$SESSION_NAME" "$WINDOW_NAME")"
tmux send-keys -t "$TMUX_TARGET" "bash $WRAPPER_PATH" C-m
tmux select-window -t "$SESSION_NAME:$WINDOW_NAME"

TMUX_VALUE="$(printenv TMUX || true)"
if [[ -n "$TMUX_VALUE" ]]; then
  tmux switch-client -t "$SESSION_NAME"
else
  exec tmux attach-session -t "$SESSION_NAME"
fi

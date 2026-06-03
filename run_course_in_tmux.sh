#!/usr/bin/env bash
#
# 作用：
#   在项目根目录提供一个交互式入口，读取课程 ID 与课次编号后，
#   自动在 tmux 中执行 `uv run study-content-opt run --course-id ... --lesson-id ...`。
#
# 调用场景：
#   开发者希望快速启动某个课程目录的处理任务，并让当前终端立即切换到对应的 tmux 会话。

set -euo pipefail

SCRIPT_DIR="$(
  cd "$(dirname "${BASH_SOURCE[0]}")" && pwd
)"
PROJECT_ROOT="$SCRIPT_DIR"
SESSION_NAME="study-content-opt"
REGISTER_MISSING="prompt"
COURSE_ID=""
LESSON_ID=""

# 作用：
#   解析脚本参数，支持在启动分析前按需补齐课程注册表。
#
# 关键输入输出：
#   输入为命令行参数；输出为全局 `REGISTER_MISSING`、`COURSE_ID` 和 `LESSON_ID`。
#
# 调用场景：
#   主流程读取交互参数前调用，避免可选开关被误当作 course_id。
parse_args() {
  while [[ "$#" -gt 0 ]]; do
    case "$1" in
      -h|--help)
        usage
        exit 0
        ;;
      --register-missing)
        REGISTER_MISSING="auto"
        shift
        ;;
      --no-register)
        REGISTER_MISSING="never"
        shift
        ;;
      --)
        shift
        break
        ;;
      -*)
        echo "未知参数: $1" >&2
        usage
        exit 1
        ;;
      *)
        break
        ;;
    esac
  done

  if [[ "$#" -gt 2 ]]; then
    echo "参数过多。" >&2
    usage
    exit 1
  fi

  COURSE_ID="${1:-}"
  LESSON_ID="${2:-}"
}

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
#   读取 registry 和本地 manifest，计算本次运行应使用的稳定课次身份与 registry 状态。
#
# 关键输入输出：
#   输入为 course_id 与用户输入的 lesson_id；输出为可被 bash source 的变量赋值。
#
# 调用场景：
#   启动 tmux 前判断是否需要补齐 `courses/course_registry.json`。
load_registry_candidate() {
  local course_id="$1"
  local lesson_id="$2"

  python3 - "$PROJECT_ROOT" "$course_id" "$lesson_id" <<'PY'
from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path

project_root = Path(sys.argv[1])
course_id = sys.argv[2]
lesson_id = sys.argv[3]
course_root = project_root / "courses" / course_id
registry_path = project_root / "courses" / "course_registry.json"


def fail(message: str) -> None:
    """输出 registry 检查错误并终止 shell helper。"""

    print(message, file=sys.stderr)
    raise SystemExit(1)


if not registry_path.is_file():
    fail(f"课程注册表不存在: {registry_path}")
try:
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
except json.JSONDecodeError as error:
    fail(f"课程注册表不是合法 JSON: {registry_path}: {error}")
if not isinstance(registry, dict) or not isinstance(registry.get("categories"), dict):
    fail(f"课程注册表缺少 categories object: {registry_path}")

canonical_lesson_id = lesson_id
manifest_path = course_root / ".course_materials_manifest.json"
if manifest_path.is_file():
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        fail(f"课程资料 manifest 不是合法 JSON: {manifest_path}: {error}")
    lessons = manifest.get("lessons")
    if not isinstance(lessons, list):
        fail(f"课程资料 manifest 缺少 lessons 数组: {manifest_path}")
    sub_ids = {
        str(lesson.get("sub_id") or "").strip()
        for lesson in lessons
        if isinstance(lesson, dict)
    }
    if lesson_id not in sub_ids:
        for lesson in lessons:
            if not isinstance(lesson, dict):
                continue
            order = str(lesson.get("order") or "").strip()
            sub_id = str(lesson.get("sub_id") or "").strip()
            if order == lesson_id and sub_id:
                canonical_lesson_id = sub_id
                break

course_dir = course_root / canonical_lesson_id
material_key = f"courses_{course_id}_{canonical_lesson_id}"
artifact_path = f"{course_id}/{material_key}"
category = registry["categories"].get(course_id)
category_exists = isinstance(category, dict)
materials = category.get("materials") if category_exists else []
materials_list = materials if isinstance(materials, list) else []
material_exists = any(
    isinstance(material, dict)
    and str(material.get("material_key") or "").strip() == material_key
    for material in materials_list
)
category_name_default = (
    str(category.get("name") or "").strip()
    if category_exists
    else ""
)
system_b_path_default = (
    str(category.get("system_b_path") or "").strip()
    if category_exists
    else ""
)

values = {
    "REGISTRY_LESSON_ID": canonical_lesson_id,
    "REGISTRY_MATERIAL_KEY": material_key,
    "REGISTRY_ARTIFACT_PATH": artifact_path,
    "REGISTRY_CATEGORY_EXISTS": "1" if category_exists else "0",
    "REGISTRY_MATERIAL_EXISTS": "1" if material_exists else "0",
    "REGISTRY_COURSE_DIR_EXISTS": "1" if course_dir.is_dir() else "0",
    "REGISTRY_CATEGORY_NAME_DEFAULT": category_name_default or course_id,
    "REGISTRY_SYSTEM_B_PATH_DEFAULT": system_b_path_default or course_id,
}
for key, value in values.items():
    print(f"{key}={shlex.quote(value)}")
PY
}

# 作用：
#   把缺失的课程 material 登记写入 `courses/course_registry.json`。
#
# 关键输入输出：
#   输入为课程分类、稳定课次身份、分类名称和 System B 路径；成功后更新注册表文件。
#
# 调用场景：
#   用户确认或传入 `--register-missing` 后，在启动分析前补齐 registry。
write_registry_material() {
  local course_id="$1"
  local lesson_id="$2"
  local category_name="$3"
  local system_b_path="$4"

  python3 - "$PROJECT_ROOT" "$course_id" "$lesson_id" "$category_name" "$system_b_path" <<'PY'
from __future__ import annotations

import json
import sys
from pathlib import Path

project_root = Path(sys.argv[1])
course_id = sys.argv[2]
lesson_id = sys.argv[3]
category_name = sys.argv[4].strip() or course_id
system_b_path = sys.argv[5].strip() or course_id
registry_path = project_root / "courses" / "course_registry.json"
material_key = f"courses_{course_id}_{lesson_id}"
artifact_path = f"{course_id}/{material_key}"

registry = json.loads(registry_path.read_text(encoding="utf-8"))
categories = registry.setdefault("categories", {})
if not isinstance(categories, dict):
    print(f"课程注册表 categories 必须是 object: {registry_path}", file=sys.stderr)
    raise SystemExit(1)

category = categories.get(course_id)
if category is None:
    category = {
        "name": category_name,
        "system_b_path": system_b_path,
        "materials": [],
    }
    categories[course_id] = category
if not isinstance(category, dict):
    print(f"课程分类 {course_id} 必须是 object。", file=sys.stderr)
    raise SystemExit(1)
category.setdefault("name", category_name)
category.setdefault("system_b_path", system_b_path)
materials = category.setdefault("materials", [])
if not isinstance(materials, list):
    print(f"课程分类 {course_id} 的 materials 必须是 array。", file=sys.stderr)
    raise SystemExit(1)

for existing_category_id, raw_category in categories.items():
    if not isinstance(raw_category, dict):
        continue
    for material in raw_category.get("materials") or []:
        if not isinstance(material, dict):
            continue
        existing_key = str(material.get("material_key") or "").strip()
        existing_path = str(material.get("artifact_path") or "").strip()
        if existing_key == material_key:
            registry_path.write_text(
                json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            raise SystemExit(0)
        if existing_path == artifact_path:
            print(
                "artifact_path 已被其他 material_key 使用: "
                f"{artifact_path} ({existing_category_id}/{existing_key})",
                file=sys.stderr,
            )
            raise SystemExit(1)

materials.append(
    {
        "material_key": material_key,
        "artifact_path": artifact_path,
    }
)
registry_path.write_text(
    json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8",
)
PY
}

# 作用：
#   提示用户确认是否补齐缺失 registry 条目。
#
# 关键输入输出：
#   输入为待新增 material 信息；用户同意时返回 0，否则返回 1。
#
# 调用场景：
#   未传 `--register-missing` 的交互式启动流程中调用。
confirm_registry_update() {
  local material_key="$1"
  local artifact_path="$2"

  if [[ "$REGISTER_MISSING" == "auto" ]]; then
    return 0
  fi
  if [[ "$REGISTER_MISSING" == "never" ]]; then
    return 1
  fi
  if [[ ! -t 0 ]]; then
    return 1
  fi

  local answer=""
  read -r -p "registry 缺少 ${material_key}，是否新增到 artifact_path=${artifact_path}？[y/N] " answer
  [[ "$answer" == "y" || "$answer" == "Y" || "$answer" == "yes" || "$answer" == "YES" ]]
}

# 作用：
#   在启动分析前确保课程 material 已登记；必要时交互或自动补齐。
#
# 关键输入输出：
#   输入为全局 `COURSE_ID` 和 `LESSON_ID`；可能把 `LESSON_ID` 规范为稳定 sub_id。
#
# 调用场景：
#   构建 tmux 命令前调用，避免进入 tmux 后才发现 registry 缺项。
ensure_course_registry_material() {
  source <(load_registry_candidate "$COURSE_ID" "$LESSON_ID")
  LESSON_ID="$REGISTRY_LESSON_ID"

  if [[ "$REGISTRY_COURSE_DIR_EXISTS" != "1" ]]; then
    echo "课程目录不存在: $PROJECT_ROOT/courses/$COURSE_ID/$LESSON_ID" >&2
    exit 1
  fi
  if [[ "$REGISTRY_MATERIAL_EXISTS" == "1" ]]; then
    return 0
  fi
  if ! confirm_registry_update "$REGISTRY_MATERIAL_KEY" "$REGISTRY_ARTIFACT_PATH"; then
    echo "registry 缺少 $REGISTRY_MATERIAL_KEY；请先登记后再启动分析。" >&2
    exit 1
  fi

  local category_name="$REGISTRY_CATEGORY_NAME_DEFAULT"
  local system_b_path="$REGISTRY_SYSTEM_B_PATH_DEFAULT"
  if [[ "$REGISTER_MISSING" == "prompt" && "$REGISTRY_CATEGORY_EXISTS" != "1" && -t 0 ]]; then
    local input_value=""
    read -r -p "课程分类名称 [${category_name}]: " input_value
    category_name="${input_value:-$category_name}"
    read -r -p "System B 路径 [${system_b_path}]: " input_value
    system_b_path="${input_value:-$system_b_path}"
  fi

  write_registry_material "$COURSE_ID" "$LESSON_ID" "$category_name" "$system_b_path"
  echo "已补齐 registry: $REGISTRY_MATERIAL_KEY -> $REGISTRY_ARTIFACT_PATH"
}

# 作用：
#   生成需要在交互 shell 中执行的课程处理命令。
#
# 关键输入输出：
#   输入为课程 ID 与课次编号；输出为一条可直接发送到 tmux pane 的命令字符串。
#
# 调用场景：
#   创建好 tmux 会话或窗口后，通过 `tmux send-keys` 注入命令，使其进入 shell 历史。
build_run_command() {
  local course_id="$1"
  local lesson_id="$2"

  printf 'cd %q && uv run study-content-opt run --course-id %q --lesson-id %q; status=$?; echo; echo "[study-content-opt] 任务结束，退出码: ${status}"' \
    "$PROJECT_ROOT" \
    "$course_id" \
    "$lesson_id"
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
  ./run_course_in_tmux.sh [--register-missing|--no-register] [course_id] [lesson_id]

说明:
  1. 不传参数时，脚本会交互式询问 course_id 和 lesson_id。
     lesson_id 优先使用稳定 sub_id；旧排序序号仅作为兼容输入。
  2. 启动分析前，脚本会检查 courses/course_registry.json。
     缺少当前 material 时，交互式运行会询问是否新增；
     传 --register-missing 时自动新增，传 --no-register 时不修改注册表。
  3. 脚本会在 tmux 会话中执行：
     uv run study-content-opt run --course-id <course_id> --lesson-id <lesson_id>
     输出目录由 courses/course_registry.json 中的 artifact_path 决定。
  4. 执行后会自动切换当前终端到对应 tmux 会话。

示例:
  ./run_course_in_tmux.sh
  ./run_course_in_tmux.sh 71998 524606
  ./run_course_in_tmux.sh --register-missing 71998 524638
EOF
}

parse_args "$@"

require_command tmux
require_command uv
require_command python3

COURSE_ID="$(prompt_required_value '请输入 course_id: ' "$COURSE_ID")"
LESSON_ID="$(prompt_required_value '请输入 lesson_id（优先使用 sub_id，旧序号兼容）: ' "$LESSON_ID")"

validate_numeric_id "course_id" "$COURSE_ID"
validate_numeric_id "lesson_id" "$LESSON_ID"
ensure_course_registry_material

WINDOW_NAME="$(resolve_window_name "$SESSION_NAME" "course-${COURSE_ID}-${LESSON_ID}")"
TMUX_TARGET=""
RUN_COMMAND="$(build_run_command "$COURSE_ID" "$LESSON_ID")"

mkdir -p "$PROJECT_ROOT/artifacts"

TMUX_TARGET="$(create_tmux_target "$SESSION_NAME" "$WINDOW_NAME")"
tmux send-keys -t "$TMUX_TARGET" "$RUN_COMMAND" C-m

tmux select-window -t "$SESSION_NAME:$WINDOW_NAME"

if [[ -n "${TMUX:-}" ]]; then
  tmux switch-client -t "$SESSION_NAME"
else
  exec tmux attach-session -t "$SESSION_NAME"
fi

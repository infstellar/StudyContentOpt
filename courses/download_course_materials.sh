#!/usr/bin/env bash
#
# 作用：
#   作为 StudyContentOpt 课程同步 API 的轻量 HTTP 客户端。
#
# 调用场景：
#   开发者按课程 ID 和可选开发用户 ID 请求服务端同步课程资料。

set -euo pipefail

API_URL="http://localhost:8174"
COURSE_ID=""
USER_ID=""

usage() {
  cat <<'EOF'
用法:
  ./download_course_materials.sh <course_id> [--api-url URL] [--user-id USER_ID]

参数:
  <course_id>            课程 ID，必填
  -b, --base-url,
      --api-url          StudyContentOpt API 地址，默认: http://localhost:8174
  --user-id              开发环境用户 ID；提供后发送 X-User-Id
  -h, --help             显示帮助

说明:
  API 地址只决定脚本连接哪个 StudyContentOpt 服务，不是上游课程资料地址。
  脚本不会下载上游文件，也不会读取或写入本地 registry、manifest 和课程目录。

示例:
  ./download_course_materials.sh 71998
  ./download_course_materials.sh 71998 --api-url http://127.0.0.1:8174 --user-id 3
EOF
}

require_command() {
  local command_name="$1"
  if ! command -v "$command_name" >/dev/null 2>&1; then
    echo "缺少依赖命令: $command_name" >&2
    exit 1
  fi
}

while [[ "$#" -gt 0 ]]; do
  case "$1" in
    -b|--base-url|--api-url)
      if [[ "$#" -lt 2 || -z "$2" ]]; then
        echo "$1 缺少地址参数。" >&2
        exit 1
      fi
      API_URL="$2"
      shift 2
      ;;
    --user-id)
      if [[ "$#" -lt 2 || -z "$2" ]]; then
        echo "--user-id 缺少用户 ID。" >&2
        exit 1
      fi
      USER_ID="$2"
      shift 2
      ;;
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
      if [[ -n "$COURSE_ID" ]]; then
        echo "多余参数: $1" >&2
        exit 1
      fi
      COURSE_ID="$1"
      shift
      ;;
  esac
done

if [[ ! "$COURSE_ID" =~ ^[0-9]+$ ]]; then
  echo "course_id 必须是纯数字。" >&2
  exit 1
fi
if [[ -n "$USER_ID" && ! "$USER_ID" =~ ^(0|[1-9][0-9]*)$ ]]; then
  echo "user_id 必须是规范的非负十进制整数。" >&2
  exit 1
fi

require_command curl
API_URL="$(printf '%s' "$API_URL" | sed 's:/*$::')"
request_url="$API_URL/api/courses/$COURSE_ID/sync"

if [[ -n "$USER_ID" ]]; then
  if ! response="$(curl -sS -X POST -H "Content-Type: application/json" \
    -H "X-User-Id: $USER_ID" -d "{}" -w $'\n%{http_code}' "$request_url")"; then
    echo "无法连接 StudyContentOpt API: $request_url" >&2
    exit 1
  fi
else
  if ! response="$(curl -sS -X POST -H "Content-Type: application/json" \
    -d "{}" -w $'\n%{http_code}' "$request_url")"; then
    echo "无法连接 StudyContentOpt API: $request_url" >&2
    exit 1
  fi
fi

http_status="$(printf '%s\n' "$response" | tail -n 1)"
response_body="$(printf '%s\n' "$response" | sed '$d')"
if [[ ! "$http_status" =~ ^2[0-9][0-9]$ ]]; then
  echo "课程同步 API 返回 HTTP $http_status: $response_body" >&2
  exit 1
fi

printf '%s\n' "$response_body"

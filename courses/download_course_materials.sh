#!/usr/bin/env bash
#
# 作用：
#   通过后端课程资料 manifest 逐文件下载字幕和课件，并在 courses 目录下整理为
#   `<course_id>/<sub_id>/` 的稳定课程目录结构。
#
# 调用场景：
#   开发者按课程 ID 拉取后端已解析的课程资料，并直接用于后续本地处理流程。

set -euo pipefail
cd ./courses
API_BASE="http://localhost:61225"
COURSE_ID=""

# 作用：
#   校验脚本运行依赖是否存在，缺失时立即中断，避免后续流程产生半成品。
require_command() {
  local cmd="$1"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "缺少依赖命令: $cmd" >&2
    exit 1
  fi
}

usage() {
  cat <<'EOF'
用法:
  ./download_course_materials.sh <course_id> [-b api_base]

参数:
  <course_id>            课程 ID，必填
  -b, --base-url         视频后端地址，默认: http://localhost:61225
  -h, --help             显示帮助

说明:
  脚本只使用后端 manifest 逐文件下载课程资料，不再保存或回退整包 zip。
  旧 -o/--output zip 输出参数已停用。

示例:
  ./download_course_materials.sh 123456
  ./download_course_materials.sh 123456 -b http://127.0.0.1:61225
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -b|--base-url)
      API_BASE="${2:-}"
      shift 2
      ;;
    -o|--output)
      echo "不再支持 -o/--output：脚本现在使用 manifest 逐文件下载，不保存整包 zip。" >&2
      exit 1
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    -*)
      echo "未知参数: $1" >&2
      usage
      exit 1
      ;;
    *)
      if [[ -z "$COURSE_ID" ]]; then
        COURSE_ID="$1"
      else
        echo "多余参数: $1" >&2
        usage
        exit 1
      fi
      shift
      ;;
  esac
done

if [[ -z "$COURSE_ID" ]]; then
  echo "缺少 course_id" >&2
  usage
  exit 1
fi

require_command curl
require_command python3

API_BASE="${API_BASE%/}"

python3 - "$API_BASE" "$COURSE_ID" <<'PY'
"""课程资料 manifest 下载实现。

作用：
    解析后端课程资料 manifest，按 `files[].download_url` 逐文件下载资料，
    并把本地目录稳定写入 `courses/<course_id>/<sub_id>/`。

调用场景：
    由 `courses/download_course_materials.sh` 入口调用，避免 bash 直接解析 JSON。
"""

from __future__ import annotations

import email.message
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urljoin, urlparse


API_BASE = sys.argv[1].rstrip("/")
COURSE_ID = sys.argv[2]
MAX_ATTEMPTS = 3


class DownloadError(RuntimeError):
    """课程资料下载错误。"""


def _resolve_url(raw_url: str) -> str:
    """把 manifest 中的下载 URL 解析为 curl 可请求的完整 URL。"""

    parsed = urlparse(raw_url)
    if parsed.scheme and parsed.netloc:
        return raw_url
    return urljoin(f"{API_BASE}/", raw_url.lstrip("/"))


def _curl_to_file(url: str, output_path: Path) -> tuple[int, Path, str]:
    """调用 curl 下载单个 URL，并返回 HTTP 状态、响应头路径和 stderr。"""

    headers_path = Path(tempfile.mkstemp(prefix="headers_")[1])
    command = [
        "curl",
        "-sS",
        "-L",
        "-D",
        str(headers_path),
        "-o",
        str(output_path),
        "-w",
        "%{http_code}",
        url,
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
    )
    stdout = result.stdout.strip()
    if result.returncode != 0:
        raise DownloadError(f"请求失败: {url}\n{result.stderr.strip()}")
    try:
        http_code = int(stdout[-3:])
    except ValueError as error:
        raise DownloadError(f"无法解析 HTTP 状态码: {url} -> {stdout!r}") from error
    return http_code, headers_path, result.stderr


def _download_with_retries(url: str, output_path: Path) -> Path:
    """下载单个文件；失败时只重试当前文件。"""

    last_error = ""
    headers_path: Path | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        output_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            http_code, headers_path, _stderr = _curl_to_file(url, output_path)
        except DownloadError as error:
            last_error = str(error)
            if attempt == MAX_ATTEMPTS:
                raise
            continue
        if 200 <= http_code < 300:
            return headers_path
        last_error = f"HTTP {http_code}"
        if attempt < MAX_ATTEMPTS:
            continue
    raise DownloadError(f"下载失败: {url} ({last_error})")


def _load_manifest() -> dict[str, Any]:
    """请求并解析后端课程资料 manifest。"""

    manifest_url = f"{API_BASE}/api/v1/courses/{COURSE_ID}/materials/manifest"
    with tempfile.NamedTemporaryFile(delete=False) as body_file:
        body_path = Path(body_file.name)
    try:
        headers_path = _download_with_retries(manifest_url, body_path)
        headers_path.unlink(missing_ok=True)
        try:
            payload = json.loads(body_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise DownloadError("manifest 不是合法 JSON。") from error
    finally:
        body_path.unlink(missing_ok=True)
    if not isinstance(payload, dict):
        raise DownloadError("manifest 根节点必须是 JSON object。")
    return payload


def _manifest_lessons(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """从 manifest 中提取课次列表，并校验必要字段。"""

    raw_lessons = payload.get("lessons") or payload.get("items") or payload.get("materials")
    if not isinstance(raw_lessons, list) or not raw_lessons:
        raise DownloadError("manifest 必须包含非空 lessons/items/materials 数组。")
    lessons: list[dict[str, Any]] = []
    for index, raw_lesson in enumerate(raw_lessons, start=1):
        if not isinstance(raw_lesson, dict):
            raise DownloadError(f"manifest 第 {index} 个课次不是 object。")
        sub_id = str(raw_lesson.get("sub_id") or "").strip()
        if not sub_id:
            raise DownloadError(f"manifest 第 {index} 个课次缺少 sub_id。")
        raw_files = raw_lesson.get("files")
        if not isinstance(raw_files, list) or not raw_files:
            raise DownloadError(f"manifest 课次 {sub_id} 缺少 files[] 下载清单。")
        for file_index, raw_file in enumerate(raw_files, start=1):
            if not isinstance(raw_file, dict):
                raise DownloadError(f"manifest 课次 {sub_id} 第 {file_index} 个文件不是 object。")
            if not str(raw_file.get("download_url") or "").strip():
                raise DownloadError(f"manifest 课次 {sub_id} 第 {file_index} 个文件缺少 download_url。")
        lessons.append(raw_lesson)
    return lessons


def _header_message(headers_path: Path) -> email.message.Message:
    """把 curl 保存的响应头解析为 email message，便于读取大小写不敏感字段。"""

    raw_headers = headers_path.read_text(encoding="utf-8", errors="replace")
    blocks = [block for block in re.split(r"\r?\n\r?\n", raw_headers) if block.strip()]
    last_block = blocks[-1] if blocks else ""
    lines = last_block.splitlines()
    header_text = "\n".join(line for line in lines if ":" in line)
    return email.message_from_string(header_text)


def _content_disposition_filename(headers: email.message.Message) -> str | None:
    """从 Content-Disposition 响应头推断文件名。"""

    disposition = headers.get("Content-Disposition")
    if not disposition:
        return None
    match = re.search(r"filename\*=UTF-8''([^;\s]+)", disposition)
    if match:
        return unquote(match.group(1))
    match = re.search(r'filename="([^"]+)"', disposition)
    if match:
        return match.group(1)
    match = re.search(r"filename=([^;\s]+)", disposition)
    if match:
        return match.group(1)
    return None


def _safe_filename(raw_name: str) -> str:
    """清理文件名，避免 manifest 或响应头带入路径分隔符。"""

    name = Path(raw_name).name.strip()
    if not name:
        raise DownloadError("文件名不能为空。")
    return re.sub(r'[\\/:*?"<>|]', "_", name)


def _sha256(path: Path) -> str:
    """计算文件 sha256。"""

    digest = hashlib.sha256()
    with path.open("rb") as file_obj:
        for chunk in iter(lambda: file_obj.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_subtitle_file(raw_file: dict[str, Any]) -> bool:
    """判断 manifest 文件条目是否为字幕。"""

    file_type = str(raw_file.get("type") or raw_file.get("kind") or "").strip().lower()
    filename = str(raw_file.get("filename") or raw_file.get("name") or "").strip().lower()
    download_url = str(raw_file.get("download_url") or "").strip().lower()
    return (
        file_type in {"subtitle", "transcript"}
        or filename == "subtitle_ragflow.md"
        or filename == "subtitle_ragflow.txt"
        or "/subtitle" in download_url
    )


def _lesson_sort_key(lesson: dict[str, Any]) -> tuple[str, int, str]:
    """从课次标题或字幕标题提取实际上课时间排序键。"""

    title = str(lesson.get("title") or "").strip()
    if not title:
        title = str(lesson.get("subtitle_title") or "").strip()
    match = re.search(r"([0-9]{4}-[0-9]{2}-[0-9]{2})第([0-9]+)", title)
    if match:
        return (match.group(1), int(match.group(2)), str(lesson["sub_id"]))
    return ("9999-99-99", 9999, str(lesson["sub_id"]))


def _download_lesson(course_root: Path, raw_lesson: dict[str, Any]) -> dict[str, Any]:
    """下载单个课次的所有文件，并返回本地 manifest 条目。"""

    sub_id = str(raw_lesson["sub_id"]).strip()
    target_dir = course_root / sub_id
    temp_dir = Path(tempfile.mkdtemp(prefix=f".download_{sub_id}_", dir=course_root))
    downloaded_files: list[dict[str, Any]] = []
    subtitle_title = ""
    try:
        for file_index, raw_file in enumerate(raw_lesson["files"], start=1):
            download_url = str(raw_file["download_url"]).strip()
            resolved_url = _resolve_url(download_url)
            temp_path = temp_dir / f".file_{file_index}.part"
            headers_path = _download_with_retries(resolved_url, temp_path)
            headers = _header_message(headers_path)
            headers_path.unlink(missing_ok=True)

            is_subtitle = _is_subtitle_file(raw_file)
            manifest_name = str(raw_file.get("filename") or raw_file.get("name") or "").strip()
            if is_subtitle:
                target_name = "subtitle_ragflow.txt"
            else:
                target_name = manifest_name or _content_disposition_filename(headers) or ""
                if not target_name:
                    target_name = f"courseware_{sub_id}_{file_index}.pdf"
                target_name = _safe_filename(target_name)

            actual_sha256 = _sha256(temp_path)
            expected_sha256 = ""
            checksum_source = ""
            if is_subtitle:
                expected_sha256 = str(raw_file.get("sha256") or "").strip()
                checksum_source = "manifest.sha256" if expected_sha256 else ""
            else:
                expected_sha256 = str(headers.get("X-Checksum-SHA256") or "").strip()
                checksum_source = "response.X-Checksum-SHA256" if expected_sha256 else ""
            if expected_sha256 and actual_sha256.lower() != expected_sha256.lower():
                raise DownloadError(
                    f"文件校验失败: sub_id={sub_id}, url={download_url}, "
                    f"expected={expected_sha256}, actual={actual_sha256}"
                )

            final_path = temp_dir / target_name
            os.replace(temp_path, final_path)
            if is_subtitle:
                first_line = final_path.read_text(encoding="utf-8", errors="replace").splitlines()
                subtitle_title = first_line[0] if first_line else ""
            downloaded_files.append(
                {
                    "type": "subtitle" if is_subtitle else "courseware",
                    "filename": target_name,
                    "source_filename": manifest_name or None,
                    "download_url": download_url,
                    "resolved_download_url": resolved_url,
                    "size": final_path.stat().st_size,
                    "sha256": actual_sha256,
                    "checksum_source": checksum_source or None,
                }
            )

        if target_dir.exists():
            shutil.rmtree(target_dir)
        os.replace(temp_dir, target_dir)
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise

    downloaded_types = {file_info["type"] for file_info in downloaded_files}
    if "subtitle" not in downloaded_types or "courseware" not in downloaded_types:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise DownloadError(f"课次资料不完整: sub_id={sub_id}，缺少字幕或课件")

    title = str(raw_lesson.get("title") or subtitle_title).strip()
    return {
        "order": 0,
        "sub_id": sub_id,
        "title": title,
        "subtitle_title": subtitle_title,
        "video_name": str(raw_lesson.get("video_name") or raw_lesson.get("name") or "").strip(),
        "files": downloaded_files,
    }


def main() -> None:
    """执行课程资料下载和本地 manifest 写入。"""

    payload = _load_manifest()
    raw_lessons = _manifest_lessons(payload)
    course_root = Path(COURSE_ID)
    course_root.mkdir(parents=True, exist_ok=True)

    lessons: list[dict[str, Any]] = []
    skipped_lessons: list[dict[str, str]] = []
    for raw_lesson in raw_lessons:
        sub_id = str(raw_lesson.get("sub_id") or "").strip()
        title = str(raw_lesson.get("title") or "").strip()
        try:
            lessons.append(_download_lesson(course_root, raw_lesson))
        except DownloadError as error:
            skipped_lessons.append(
                {
                    "sub_id": sub_id,
                    "title": title,
                    "reason": str(error),
                }
            )
    lessons.sort(key=_lesson_sort_key)
    for order, lesson in enumerate(lessons, start=1):
        lesson["order"] = order

    local_manifest = {
        "course_id": COURSE_ID,
        "source_manifest_url": f"{API_BASE}/api/v1/courses/{COURSE_ID}/materials/manifest",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "lessons": lessons,
    }
    manifest_path = course_root / ".course_materials_manifest.json"
    manifest_path.write_text(
        json.dumps(local_manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"课程资料下载完成: {course_root}")
    print(f"本地 manifest 已更新: {manifest_path}")
    if skipped_lessons:
        print(f"已跳过 {len(skipped_lessons)} 个不完整课次:")
        for skipped_lesson in skipped_lessons:
            title_suffix = f" {skipped_lesson['title']}" if skipped_lesson["title"] else ""
            print(
                f"- {skipped_lesson['sub_id']}{title_suffix}: "
                f"{skipped_lesson['reason']}"
            )


try:
    main()
except DownloadError as error:
    print(f"manifest 下载失败: {error}", file=sys.stderr)
    sys.exit(1)
PY

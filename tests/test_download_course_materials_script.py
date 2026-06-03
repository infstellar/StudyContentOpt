"""课程资料下载脚本的 manifest 下载测试模块。

作用：
    以黑盒方式验证 `courses/download_course_materials.sh` 会使用后端 manifest
    逐文件下载课程资料，并以稳定 `sub_id` 作为本地课次目录身份。

调用场景：
    调整课程资料下载脚本的后端 API、目录命名、重试或校验逻辑后运行。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _sha256(payload: bytes) -> str:
    """计算测试夹具内容的 sha256。"""

    return hashlib.sha256(payload).hexdigest()


def _write_manifest_payload(
    path: Path,
    *,
    include_middle_lesson: bool = True,
    include_unavailable_lesson: bool = False,
) -> None:
    """写入测试用 manifest，覆盖乱序 sub_id、相对 URL、绝对 URL 和单文件重试。"""

    subtitle_first = "# 2026-03-16第1-2节\n\nfirst".encode()
    subtitle_second = "# 2026-03-18第1-2节\n\nsecond".encode()
    subtitle_third = "# 2026-03-23第1-2节\n\nthird".encode()
    lessons = [
        {
            "sub_id": "406978",
            "title": "2026-03-23第1-2节",
            "video_name": "第三课",
            "files": [
                {
                    "type": "subtitle",
                    "filename": "subtitle_ragflow.md",
                    "download_url": "/files/406978/subtitle",
                    "sha256": _sha256(subtitle_third),
                },
                {
                    "type": "courseware",
                    "download_url": "/files/406978/retry.pdf",
                },
            ],
        },
        {
            "sub_id": "406974",
            "title": "2026-03-16第1-2节",
            "video_name": "第一课",
            "files": [
                {
                    "type": "subtitle",
                    "filename": "subtitle_ragflow.md",
                    "download_url": "/files/406974/subtitle",
                    "sha256": _sha256(subtitle_first),
                },
                {
                    "type": "courseware",
                    "filename": "ppt_64570_406974.pdf",
                    "download_url": "/files/406974/slides.pdf",
                },
            ],
        },
    ]
    if include_middle_lesson:
        lessons.append(
            {
                "sub_id": "407022",
                "title": "2026-03-18第1-2节",
                "video_name": "第二课",
                "files": [
                    {
                        "type": "subtitle",
                        "filename": "subtitle_ragflow.md",
                        "download_url": "/files/407022/subtitle",
                        "sha256": _sha256(subtitle_second),
                    },
                    {
                        "type": "courseware",
                        "filename": "ppt_64570_407022.pdf",
                        "download_url": "http://assets.example.test/files/407022/slides.pdf",
                    },
                ],
            }
        )
    if include_unavailable_lesson:
        lessons.append(
            {
                "sub_id": "999999",
                "title": "2026-03-20第1-2节",
                "video_name": "缺课件课次",
                "files": [
                    {
                        "type": "subtitle",
                        "filename": "subtitle_ragflow.md",
                        "download_url": "/files/999999/subtitle",
                        "sha256": _sha256("# 2026-03-20第1-2节\n\nskip".encode()),
                    },
                    {
                        "type": "courseware",
                        "filename": "ppt_64570_999999.pdf",
                        "download_url": "/files/999999/missing.pdf",
                    },
                ],
            }
        )
    path.write_text(
        json.dumps(
            {
                "course_id": "64570",
                "lessons": lessons,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _write_fake_curl_script(script_path: Path) -> None:
    """写入测试专用 curl 替身，模拟 manifest API 与逐文件下载响应。"""

    script_path.write_text(
        """#!/usr/bin/env bash
set -euo pipefail

headers_path=""
output_path=""
write_http_code=false
url=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    -D)
      headers_path="$2"
      shift 2
      ;;
    -o)
      output_path="$2"
      shift 2
      ;;
    -w)
      write_http_code=true
      shift 2
      ;;
    -sS|-s|-S|-L)
      shift
      ;;
    *)
      url="$1"
      shift
      ;;
  esac
done

mkdir -p "$(dirname "$STUB_REQUEST_LOG")"
printf '%s\n' "$url" >>"$STUB_REQUEST_LOG"

status=200
body=""
checksum=""
filename=""

case "$url" in
  */api/v1/courses/64570/materials/manifest)
    cp "$STUB_MANIFEST" "$output_path"
    ;;
  */api/v1/courses/64570/materials/download)
    printf 'legacy zip endpoint should not be called' >"$output_path"
    status=599
    ;;
  */files/406974/subtitle)
    printf '# 2026-03-16第1-2节\n\nfirst' >"$output_path"
    ;;
  */files/406974/slides.pdf)
    body='%PDF-1.4 first lesson'
    printf '%s' "$body" >"$output_path"
    checksum="$(printf '%s' "$body" | sha256sum | awk '{print $1}')"
    filename='ppt_64570_406974.pdf'
    ;;
  */files/407022/subtitle)
    printf '# 2026-03-18第1-2节\n\nsecond' >"$output_path"
    ;;
  http://assets.example.test/files/407022/slides.pdf)
    body='%PDF-1.4 second lesson'
    printf '%s' "$body" >"$output_path"
    checksum="$(printf '%s' "$body" | sha256sum | awk '{print $1}')"
    filename='ppt_64570_407022.pdf'
    ;;
  */files/406978/subtitle)
    printf '# 2026-03-23第1-2节\n\nthird' >"$output_path"
    ;;
  */files/406978/retry.pdf)
    attempts_file="$STUB_ATTEMPTS_DIR/retry_pdf"
    attempts=0
    if [[ -f "$attempts_file" ]]; then
      attempts="$(cat "$attempts_file")"
    fi
    attempts=$((attempts + 1))
    printf '%s' "$attempts" >"$attempts_file"
    if [[ "$attempts" -eq 1 ]]; then
      printf 'temporary failure' >"$output_path"
      status=503
    else
      body='%PDF-1.4 third lesson'
      printf '%s' "$body" >"$output_path"
      checksum="$(printf '%s' "$body" | sha256sum | awk '{print $1}')"
      filename='ppt_64570_406978.pdf'
    fi
    ;;
  */files/999999/subtitle)
    printf '# 2026-03-20第1-2节\n\nskip' >"$output_path"
    ;;
  */files/999999/missing.pdf)
    printf '{"detail":"课程资料文件不存在"}' >"$output_path"
    status=404
    ;;
  *)
    printf 'unexpected url: %s' "$url" >"$output_path"
    status=598
    ;;
esac

{
  printf 'HTTP/1.1 %s Test\\r\\n' "$status"
  if [[ -n "$checksum" ]]; then
    printf 'X-Checksum-SHA256: %s\\r\\n' "$checksum"
  fi
  if [[ -n "$filename" ]]; then
    printf 'Content-Disposition: attachment; filename="%s"\\r\\n' "$filename"
  fi
  printf '\\r\\n'
} >"$headers_path"

if [[ "$write_http_code" == true ]]; then
  printf '%s' "$status"
fi
""",
        encoding="utf-8",
    )
    script_path.chmod(script_path.stat().st_mode | stat.S_IXUSR)


def _prepare_script_run(tmp_path: Path) -> tuple[Path, dict[str, str], Path, Path]:
    """复制 courses 目录并准备 fake curl 运行环境。"""

    project_copy = tmp_path / "project"
    shutil.copytree(PROJECT_ROOT / "courses", project_copy / "courses")
    course_root = project_copy / "courses" / "64570"
    shutil.rmtree(course_root, ignore_errors=True)
    (course_root / "1").mkdir(parents=True)
    (course_root / "1" / "legacy.txt").write_text("legacy", encoding="utf-8")
    manifest_path = tmp_path / "manifest.json"
    request_log = tmp_path / "requests.log"
    attempts_dir = tmp_path / "attempts"
    attempts_dir.mkdir()
    _write_manifest_payload(manifest_path)

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _write_fake_curl_script(fake_bin / "curl")

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    env["STUB_MANIFEST"] = str(manifest_path)
    env["STUB_REQUEST_LOG"] = str(request_log)
    env["STUB_ATTEMPTS_DIR"] = str(attempts_dir)
    return project_copy, env, request_log, attempts_dir


def test_download_script_downloads_manifest_files_to_stable_sub_id_dirs(
    tmp_path: Path,
) -> None:
    """验证脚本使用 manifest 逐文件下载，并把资料写入稳定 sub_id 目录。"""

    project_copy, env, request_log, attempts_dir = _prepare_script_run(tmp_path)

    result = subprocess.run(
        ["bash", str(project_copy / "courses" / "download_course_materials.sh"), "64570"],
        cwd=project_copy,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    course_root = project_copy / "courses" / "64570"
    local_manifest = json.loads(
        (course_root / ".course_materials_manifest.json").read_text(encoding="utf-8")
    )
    request_urls = request_log.read_text(encoding="utf-8").splitlines()

    assert result.returncode == 0, result.stderr
    assert (course_root / "406974" / "subtitle_ragflow.txt").read_text(
        encoding="utf-8"
    ).startswith("# 2026-03-16")
    assert (course_root / "407022" / "subtitle_ragflow.txt").read_text(
        encoding="utf-8"
    ).startswith("# 2026-03-18")
    assert (course_root / "406978" / "subtitle_ragflow.txt").read_text(
        encoding="utf-8"
    ).startswith("# 2026-03-23")
    assert (course_root / "1").exists()
    assert not (course_root / "2").exists()
    assert (course_root / "406978" / "ppt_64570_406978.pdf").exists()
    assert local_manifest["lessons"][0]["sub_id"] == "406974"
    assert local_manifest["lessons"][1]["sub_id"] == "407022"
    assert local_manifest["lessons"][2]["sub_id"] == "406978"
    assert local_manifest["lessons"][0]["order"] == 1
    assert any(url.endswith("/materials/manifest") for url in request_urls)
    assert not any(url.endswith("/materials/download") for url in request_urls)
    assert "http://assets.example.test/files/407022/slides.pdf" in request_urls
    assert (attempts_dir / "retry_pdf").read_text(encoding="utf-8") == "2"


def test_download_script_reorders_successful_lessons_when_middle_lesson_appears(
    tmp_path: Path,
) -> None:
    """验证后补中间课次时只重排成功下载集合，目录仍使用 sub_id。"""

    project_copy, env, _request_log, _attempts_dir = _prepare_script_run(tmp_path)
    manifest_path = Path(env["STUB_MANIFEST"])
    _write_manifest_payload(manifest_path, include_middle_lesson=False)

    first_result = subprocess.run(
        ["bash", str(project_copy / "courses" / "download_course_materials.sh"), "64570"],
        cwd=project_copy,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    course_root = project_copy / "courses" / "64570"
    first_manifest = json.loads(
        (course_root / ".course_materials_manifest.json").read_text(encoding="utf-8")
    )
    _write_manifest_payload(manifest_path, include_middle_lesson=True)
    second_result = subprocess.run(
        ["bash", str(project_copy / "courses" / "download_course_materials.sh"), "64570"],
        cwd=project_copy,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    local_manifest = json.loads(
        (course_root / ".course_materials_manifest.json").read_text(encoding="utf-8")
    )

    assert first_result.returncode == 0, first_result.stderr
    assert second_result.returncode == 0, second_result.stderr
    assert (course_root / "406974").is_dir()
    assert (course_root / "407022").is_dir()
    assert (course_root / "406978").is_dir()
    assert not (course_root / "2").exists()
    assert [lesson["sub_id"] for lesson in local_manifest["lessons"]] == [
        "406974",
        "407022",
        "406978",
    ]
    assert {
        lesson["sub_id"]: lesson["order"] for lesson in first_manifest["lessons"]
    } != {
        lesson["sub_id"]: lesson["order"] for lesson in local_manifest["lessons"]
    }


def test_download_script_skips_incomplete_lessons_without_recording_them(
    tmp_path: Path,
) -> None:
    """验证不完整课次会被跳过，且不会写入本地 manifest。"""

    project_copy, env, _request_log, _attempts_dir = _prepare_script_run(tmp_path)
    manifest_path = Path(env["STUB_MANIFEST"])
    _write_manifest_payload(manifest_path, include_unavailable_lesson=True)

    result = subprocess.run(
        ["bash", str(project_copy / "courses" / "download_course_materials.sh"), "64570"],
        cwd=project_copy,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    course_root = project_copy / "courses" / "64570"
    local_manifest = json.loads(
        (course_root / ".course_materials_manifest.json").read_text(encoding="utf-8")
    )

    assert result.returncode == 0, result.stderr
    assert "已跳过 1 个不完整课次" in result.stdout
    assert "999999" in result.stdout
    assert not (course_root / "999999").exists()
    assert "999999" not in [lesson["sub_id"] for lesson in local_manifest["lessons"]]


def test_download_script_fails_when_manifest_is_unavailable(tmp_path: Path) -> None:
    """验证 manifest 不可用时脚本失败，且不会静默回退旧整包下载。"""

    project_copy, env, request_log, _attempts_dir = _prepare_script_run(tmp_path)
    env["STUB_MANIFEST"] = str(tmp_path / "missing_manifest.json")

    result = subprocess.run(
        ["bash", str(project_copy / "courses" / "download_course_materials.sh"), "64570"],
        cwd=project_copy,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    request_urls = request_log.read_text(encoding="utf-8").splitlines()

    assert result.returncode != 0
    assert "manifest" in result.stderr
    assert not any(url.endswith("/materials/download") for url in request_urls)


def test_download_script_rejects_legacy_output_zip_option(tmp_path: Path) -> None:
    """验证旧 `-o/--output` zip 参数不再被静默接受。"""

    project_copy, env, request_log, _attempts_dir = _prepare_script_run(tmp_path)

    result = subprocess.run(
        [
            "bash",
            str(project_copy / "courses" / "download_course_materials.sh"),
            "64570",
            "-o",
            "course_64570_materials.zip",
        ],
        cwd=project_copy,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "不再支持" in result.stderr
    assert not request_log.exists()

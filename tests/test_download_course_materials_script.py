"""课程同步 HTTP 客户端脚本测试模块。

作用：
    验证下载脚本只调用 StudyContentOpt API，不再直连上游或写本地课程文件。

调用场景：
    修改课程同步 CLI 参数、请求凭证或错误退出语义时运行。
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _prepare_script(tmp_path: Path) -> tuple[Path, dict[str, str], Path]:
    """复制被测脚本并安装可记录参数的 fake curl。"""

    project = tmp_path / "project"
    courses = project / "courses"
    courses.mkdir(parents=True)
    script = courses / "download_course_materials.sh"
    shutil.copy(PROJECT_ROOT / "courses" / "download_course_materials.sh", script)
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    curl_log = tmp_path / "curl.log"
    fake_curl = fake_bin / "curl"
    fake_curl.write_text(
        """#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' "$*" >>"$FAKE_CURL_LOG"
if [[ "$FAKE_CURL_MODE" == "unavailable" ]]; then
  echo "connection refused" >&2
  exit 7
fi
if [[ "$FAKE_CURL_MODE" == "failed" ]]; then
  printf '{"status":"failed","course_id":"71998","failures":[]}\n502'
  exit 0
fi
printf '{"status":"partial","course_id":"71998","succeeded_lesson_ids":["10"],"failures":[{"lesson_id":"11","reason":"missing"}],"retained_lesson_ids":[]}\n200'
""",
        encoding="utf-8",
    )
    fake_curl.chmod(fake_curl.stat().st_mode | stat.S_IXUSR)
    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    env["FAKE_CURL_LOG"] = str(curl_log)
    env["FAKE_CURL_MODE"] = "success"
    return script, env, curl_log


def test_download_script_calls_study_content_opt_api_with_user_header(
    tmp_path: Path,
) -> None:
    """脚本应把 user ID 转为 HTTP header，并打印 partial 结果。"""

    script, env, curl_log = _prepare_script(tmp_path)

    result = subprocess.run(
        [
            "bash",
            str(script),
            "71998",
            "--api-url",
            "http://127.0.0.1:9000",
            "--user-id",
            "3",
        ],
        cwd=tmp_path / "project",
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "partial" in result.stdout
    request = curl_log.read_text(encoding="utf-8")
    assert "http://127.0.0.1:9000/api/courses/71998/sync" in request
    assert "X-User-Id: 3" in request
    assert "{}" in request
    assert not (tmp_path / "project" / "courses" / "71998").exists()
    assert not (tmp_path / "project" / "courses" / "course_registry.json").exists()


def test_download_script_api_failure_exits_nonzero_without_local_fallback(
    tmp_path: Path,
) -> None:
    """API 非成功状态不得触发本地下载或写文件 fallback。"""

    script, env, _curl_log = _prepare_script(tmp_path)
    env["FAKE_CURL_MODE"] = "failed"

    result = subprocess.run(
        ["bash", str(script), "71998"],
        cwd=tmp_path / "project",
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "failed" in result.stderr
    assert sorted(path.name for path in (tmp_path / "project" / "courses").iterdir()) == [
        "download_course_materials.sh"
    ]


def test_download_script_help_distinguishes_api_url_from_upstream(tmp_path: Path) -> None:
    """帮助文本应说明客户端地址不是上游课程资料地址。"""

    script, env, _curl_log = _prepare_script(tmp_path)

    result = subprocess.run(
        ["bash", str(script), "--help"],
        cwd=tmp_path / "project",
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "StudyContentOpt API" in result.stdout
    assert "不是上游课程资料地址" in result.stdout

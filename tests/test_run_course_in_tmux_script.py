"""课程 tmux 启动脚本测试模块。

作用：
    以黑盒方式验证 `run_course_in_tmux.sh` 在启动分析前可以补齐课程注册表，
    并继续把课程身份运行命令发送到 tmux。

调用场景：
    调整课程启动脚本、课程身份解析或 registry 维护入口时运行。
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _write_fake_tmux(script_path: Path) -> None:
    """写入测试专用 tmux 替身，记录 send-keys 参数并避免真实 attach。"""

    script_path.write_text(
        """#!/usr/bin/env bash
set -euo pipefail

printf '%s\\n' "$*" >>"$STUB_TMUX_LOG"

case "${1:-}" in
  has-session)
    exit 1
    ;;
  list-windows)
    exit 0
    ;;
  new-session|new-window|send-keys|select-window|switch-client|attach-session)
    exit 0
    ;;
  *)
    exit 0
    ;;
esac
""",
        encoding="utf-8",
    )
    script_path.chmod(script_path.stat().st_mode | stat.S_IXUSR)


def _write_fake_uv(script_path: Path) -> None:
    """写入测试专用 uv 替身；脚本只校验命令存在，不会真正执行它。"""

    script_path.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    script_path.chmod(script_path.stat().st_mode | stat.S_IXUSR)


def _prepare_tmux_launcher_project(tmp_path: Path) -> tuple[Path, dict[str, str], Path]:
    """准备最小项目副本、课程目录、registry 和 fake tmux/uv。"""

    project_copy = tmp_path / "project"
    project_copy.mkdir()
    shutil.copy(PROJECT_ROOT / "run_course_in_tmux.sh", project_copy / "run_course_in_tmux.sh")
    courses_root = project_copy / "courses"
    course_dir = courses_root / "71998" / "524638"
    course_dir.mkdir(parents=True)
    (course_dir / "subtitle_ragflow.txt").write_text("demo", encoding="utf-8")
    (course_dir / "ppt_71998_524638.pdf").write_bytes(b"%PDF-1.4\n")
    (courses_root / "course_registry.json").write_text(
        json.dumps(
            {
                "categories": {
                    "71998": {
                        "name": "信号与系统",
                        "system_b_path": "71998",
                        "materials": [
                            {
                                "material_key": "courses_71998_1",
                                "artifact_path": "71998/courses_71998_1",
                            }
                        ],
                    }
                }
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    tmux_log = tmp_path / "tmux.log"
    _write_fake_tmux(fake_bin / "tmux")
    _write_fake_uv(fake_bin / "uv")

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    env["STUB_TMUX_LOG"] = str(tmux_log)
    return project_copy, env, tmux_log


def _run_launcher(
    project_copy: Path,
    env: dict[str, str],
    *args: str,
) -> subprocess.CompletedProcess[str]:
    """运行课程 tmux 启动脚本，统一测试中的参数和输出捕获方式。"""

    return subprocess.run(
        ["bash", str(project_copy / "run_course_in_tmux.sh"), *args],
        cwd=project_copy,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _read_generated_wrapper(project_copy: Path) -> str:
    """读取课程 tmux 启动器生成的 wrapper 脚本正文。"""

    wrapper_paths = sorted((project_copy / "artifacts" / "course_tmux_wrappers").glob("*.sh"))
    assert len(wrapper_paths) == 1
    return wrapper_paths[0].read_text(encoding="utf-8")


def test_course_tmux_launcher_can_register_missing_material_before_run(
    tmp_path: Path,
) -> None:
    """验证启动脚本可在分析前补齐缺失的稳定 sub_id registry 条目。"""

    project_copy, env, tmux_log = _prepare_tmux_launcher_project(tmp_path)

    result = _run_launcher(project_copy, env, "--register-missing", "71998", "524638")

    registry = json.loads(
        (project_copy / "courses" / "course_registry.json").read_text(encoding="utf-8")
    )
    materials = registry["categories"]["71998"]["materials"]
    tmux_calls = tmux_log.read_text(encoding="utf-8")
    wrapper = _read_generated_wrapper(project_copy)

    assert result.returncode == 0, result.stderr
    assert {
        "material_key": "courses_71998_524638",
        "artifact_path": "71998/courses_71998_524638",
    } in materials
    assert "course_tmux_wrappers" in tmux_calls
    assert "--course-id \"${SCO_COURSE_TMUX_COURSE_ID}\"" in wrapper
    assert "uv run study-content-opt enrich-material" in wrapper
    assert "SCO_COURSE_TMUX_COURSE_ID=71998" in wrapper
    assert "SCO_COURSE_TMUX_LESSON_ID=524638" in wrapper


def test_course_tmux_launcher_registers_stable_sub_id_for_legacy_order(
    tmp_path: Path,
) -> None:
    """验证旧序号输入会先映射到稳定 sub_id，再补齐 registry。"""

    project_copy, env, tmux_log = _prepare_tmux_launcher_project(tmp_path)
    manifest_path = project_copy / "courses" / "71998" / ".course_materials_manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "course_id": "71998",
                "lessons": [
                    {
                        "order": 14,
                        "sub_id": "524638",
                        "title": "2026-05-18第3-4节",
                        "video_name": "稳定课次",
                        "files": [],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = _run_launcher(project_copy, env, "--register-missing", "71998", "14")

    registry = json.loads(
        (project_copy / "courses" / "course_registry.json").read_text(encoding="utf-8")
    )
    materials = registry["categories"]["71998"]["materials"]
    tmux_calls = tmux_log.read_text(encoding="utf-8")
    wrapper = _read_generated_wrapper(project_copy)

    assert result.returncode == 0, result.stderr
    assert {
        "material_key": "courses_71998_524638",
        "artifact_path": "71998/courses_71998_524638",
    } in materials
    assert {
        "material_key": "courses_71998_14",
        "artifact_path": "71998/courses_71998_14",
    } not in materials
    assert "course_tmux_wrappers" in tmux_calls
    assert "SCO_COURSE_TMUX_COURSE_ID=71998" in wrapper
    assert "SCO_COURSE_TMUX_LESSON_ID=524638" in wrapper


def test_course_tmux_launcher_wrapper_runs_system_b_after_system_a_success(
    tmp_path: Path,
) -> None:
    """wrapper 应先跑 System A，成功后默认触发独立 System B enrichment。"""

    project_copy, env, _tmux_log = _prepare_tmux_launcher_project(tmp_path)

    result = _run_launcher(project_copy, env, "--register-missing", "71998", "524638")

    wrapper = _read_generated_wrapper(project_copy)

    assert result.returncode == 0, result.stderr
    system_a = "uv run study-content-opt run"
    system_b = "uv run study-content-opt enrich-material"
    assert system_a in wrapper
    assert system_b in wrapper
    assert wrapper.index(system_a) < wrapper.index(system_b)
    assert "if [[ \"${status}\" -eq 0 ]]; then" in wrapper
    assert "System A 成功，开始执行 System B enrichment" in wrapper


def test_course_tmux_launcher_wrapper_propagates_system_b_failure(
    tmp_path: Path,
) -> None:
    """System B enrichment 失败时 wrapper 应返回失败状态供 retry 感知。"""

    project_copy, env, _tmux_log = _prepare_tmux_launcher_project(tmp_path)

    result = _run_launcher(project_copy, env, "--register-missing", "71998", "524638")

    wrapper = _read_generated_wrapper(project_copy)

    assert result.returncode == 0, result.stderr
    assert "System B enrichment 失败，退出码" in wrapper
    assert "exit \"${status}\"" in wrapper


def test_course_tmux_launcher_injects_default_retry_wrapper(tmp_path: Path) -> None:
    """验证默认注入命令会在 tmux 内执行 60 秒、最多 6 次的重试策略。"""

    project_copy, env, tmux_log = _prepare_tmux_launcher_project(tmp_path)

    result = _run_launcher(project_copy, env, "--register-missing", "71998", "524638")

    tmux_calls = tmux_log.read_text(encoding="utf-8")
    wrapper = _read_generated_wrapper(project_copy)

    assert result.returncode == 0, result.stderr
    assert "bash" in tmux_calls
    assert "course_tmux_wrappers" in tmux_calls
    assert "python3 -c" not in tmux_calls
    assert len(tmux_calls) < 2000
    assert "SCO_COURSE_TMUX_RETRY_DELAY_SECONDS=60" in wrapper
    assert "SCO_COURSE_TMUX_MAX_RETRIES=6" in wrapper
    assert "while true; do" in wrapper
    assert "sleep \"${SCO_COURSE_TMUX_RETRY_DELAY_SECONDS}\"" in wrapper
    assert "send_retry_email" in wrapper
    assert "重试次数已耗尽" in wrapper


def test_course_tmux_launcher_reads_retry_and_smtp_from_dotenv(
    tmp_path: Path,
) -> None:
    """验证 `.env` 可覆盖重试参数和 SMTP 配置，并进入 tmux wrapper 环境。"""

    project_copy, env, tmux_log = _prepare_tmux_launcher_project(tmp_path)
    (project_copy / ".env").write_text(
        "\n".join(
            [
                "SCO_COURSE_TMUX_RETRY_DELAY_SECONDS=3",
                "SCO_COURSE_TMUX_MAX_RETRIES=2",
                "SCO_COURSE_TMUX_RETRY_ENABLED=false",
                "SCO_COURSE_TMUX_SMTP_HOST=smtp.example.com",
                "SCO_COURSE_TMUX_SMTP_PORT=2525",
                "SCO_COURSE_TMUX_SMTP_USERNAME=robot@example.com",
                "SCO_COURSE_TMUX_SMTP_PASSWORD='pass with spaces'",
                "SCO_COURSE_TMUX_SMTP_USE_TLS=false",
                "SCO_COURSE_TMUX_SMTP_FROM=robot@example.com",
                "SCO_COURSE_TMUX_SMTP_TO=owner@example.com",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = _run_launcher(project_copy, env, "--register-missing", "71998", "524638")

    tmux_calls = tmux_log.read_text(encoding="utf-8")
    wrapper = _read_generated_wrapper(project_copy)

    assert result.returncode == 0, result.stderr
    assert "course_tmux_wrappers" in tmux_calls
    assert "SCO_COURSE_TMUX_RETRY_DELAY_SECONDS=3" in wrapper
    assert "SCO_COURSE_TMUX_MAX_RETRIES=2" in wrapper
    assert "SCO_COURSE_TMUX_RETRY_ENABLED=false" in wrapper
    assert "SCO_COURSE_TMUX_SMTP_HOST=smtp.example.com" in wrapper
    assert "SCO_COURSE_TMUX_SMTP_PORT=2525" in wrapper
    assert "SCO_COURSE_TMUX_SMTP_PASSWORD=pass\\ with\\ spaces" in wrapper
    assert "SCO_COURSE_TMUX_SMTP_TO=owner@example.com" in wrapper


def test_course_tmux_launcher_rejects_invalid_retry_numbers(tmp_path: Path) -> None:
    """验证重试次数和等待秒数必须是非负整数，避免 tmux 中才暴露配置错误。"""

    project_copy, env, tmux_log = _prepare_tmux_launcher_project(tmp_path)
    (project_copy / ".env").write_text(
        "SCO_COURSE_TMUX_RETRY_DELAY_SECONDS=soon\n",
        encoding="utf-8",
    )

    result = _run_launcher(project_copy, env, "--register-missing", "71998", "524638")

    assert result.returncode == 1
    assert "SCO_COURSE_TMUX_RETRY_DELAY_SECONDS 必须是非负整数" in result.stderr
    assert not tmux_log.exists()


def test_course_tmux_launcher_wrapper_skips_missing_or_failed_smtp(
    tmp_path: Path,
) -> None:
    """验证 SMTP 缺失或发送失败只输出提示，不会中断后续等待和重试。"""

    project_copy, env, tmux_log = _prepare_tmux_launcher_project(tmp_path)

    result = _run_launcher(project_copy, env, "--register-missing", "71998", "524638")

    tmux_calls = tmux_log.read_text(encoding="utf-8")
    wrapper = _read_generated_wrapper(project_copy)

    assert result.returncode == 0, result.stderr
    assert "course_tmux_wrappers" in tmux_calls
    assert "SMTP 通知已跳过：缺少必要配置" in wrapper
    assert "SMTP 通知发送失败" in wrapper
    assert "send_retry_email \"${status}\" \"$((attempt + 1))\" || true" in wrapper
    assert "sleep \"${SCO_COURSE_TMUX_RETRY_DELAY_SECONDS}\"" in wrapper


def test_course_tmux_launcher_generated_wrapper_has_valid_bash_syntax(
    tmp_path: Path,
) -> None:
    """生成的 wrapper 脚本必须能被 bash 解析，避免 tmux 中进入续行提示。"""

    project_copy, env, _tmux_log = _prepare_tmux_launcher_project(tmp_path)

    result = _run_launcher(project_copy, env, "--register-missing", "71998", "524638")

    wrapper_paths = sorted((project_copy / "artifacts" / "course_tmux_wrappers").glob("*.sh"))
    assert result.returncode == 0, result.stderr
    assert len(wrapper_paths) == 1
    syntax_result = subprocess.run(
        ["bash", "-n", str(wrapper_paths[0])],
        cwd=project_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert syntax_result.returncode == 0, syntax_result.stderr

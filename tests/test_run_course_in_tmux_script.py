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


def test_course_tmux_launcher_can_register_missing_material_before_run(
    tmp_path: Path,
) -> None:
    """验证启动脚本可在分析前补齐缺失的稳定 sub_id registry 条目。"""

    project_copy, env, tmux_log = _prepare_tmux_launcher_project(tmp_path)

    result = subprocess.run(
        [
            "bash",
            str(project_copy / "run_course_in_tmux.sh"),
            "--register-missing",
            "71998",
            "524638",
        ],
        cwd=project_copy,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    registry = json.loads(
        (project_copy / "courses" / "course_registry.json").read_text(encoding="utf-8")
    )
    materials = registry["categories"]["71998"]["materials"]
    tmux_calls = tmux_log.read_text(encoding="utf-8")

    assert result.returncode == 0, result.stderr
    assert {
        "material_key": "courses_71998_524638",
        "artifact_path": "71998/courses_71998_524638",
    } in materials
    assert "--course-id 71998 --lesson-id 524638" in tmux_calls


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

    result = subprocess.run(
        [
            "bash",
            str(project_copy / "run_course_in_tmux.sh"),
            "--register-missing",
            "71998",
            "14",
        ],
        cwd=project_copy,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    registry = json.loads(
        (project_copy / "courses" / "course_registry.json").read_text(encoding="utf-8")
    )
    materials = registry["categories"]["71998"]["materials"]
    tmux_calls = tmux_log.read_text(encoding="utf-8")

    assert result.returncode == 0, result.stderr
    assert {
        "material_key": "courses_71998_524638",
        "artifact_path": "71998/courses_71998_524638",
    } in materials
    assert {
        "material_key": "courses_71998_14",
        "artifact_path": "71998/courses_71998_14",
    } not in materials
    assert "--course-id 71998 --lesson-id 524638" in tmux_calls

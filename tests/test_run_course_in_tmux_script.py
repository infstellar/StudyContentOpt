"""课程 tmux 启动器边界测试模块。

作用：
    验证启动器不再读取或写入 registry/manifest，只保留旧生成命令启动职责。

调用场景：
    修改课程 tmux 启动参数或生成入口迁移边界时运行。
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _prepare_launcher(tmp_path: Path) -> tuple[Path, dict[str, str], Path]:
    """复制启动器并安装不会创建真实 tmux 会话的命令替身。"""

    project = tmp_path / "project"
    project.mkdir()
    launcher = project / "run_course_in_tmux.sh"
    shutil.copy(PROJECT_ROOT / "run_course_in_tmux.sh", launcher)
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    tmux_log = tmp_path / "tmux.log"
    for name, body in {
        "tmux": """#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' "$*" >>"$STUB_TMUX_LOG"
case "$1" in
  has-session) exit 1 ;;
  *) exit 0 ;;
esac
""",
        "uv": "#!/usr/bin/env bash\nexit 0\n",
    }.items():
        path = fake_bin / name
        path.write_text(body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    env["STUB_TMUX_LOG"] = str(tmux_log)
    return launcher, env, tmux_log


def test_tmux_launcher_starts_generation_without_course_data_files(tmp_path: Path) -> None:
    """启动器不得要求本地 registry、manifest 或课程源目录存在。"""

    launcher, env, tmux_log = _prepare_launcher(tmp_path)

    result = subprocess.run(
        ["bash", str(launcher), "71998", "524638"],
        cwd=tmp_path / "project",
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "course-71998-524638" in tmux_log.read_text(encoding="utf-8")
    wrapper = next(
        (tmp_path / "project" / "artifacts" / "course_tmux_wrappers").glob("*.sh")
    ).read_text(encoding="utf-8")
    assert "study-content-opt run --course-id 71998 --lesson-id 524638" in wrapper
    assert "study-content-opt enrich-material --course-id 71998 --lesson-id 524638" in wrapper


def test_tmux_launcher_rejects_removed_registry_flags(tmp_path: Path) -> None:
    """旧自动登记参数应作为未知参数失败，不能继续修改 registry。"""

    launcher, env, _tmux_log = _prepare_launcher(tmp_path)

    result = subprocess.run(
        ["bash", str(launcher), "--register-missing", "71998", "524638"],
        cwd=tmp_path / "project",
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "未知参数" in result.stderr
    assert not (tmp_path / "project" / "courses").exists()


def test_tmux_launcher_source_contains_no_registry_or_manifest_maintenance() -> None:
    """脚本源码不得保留课程数据直读写 helper 或参数。"""

    source = (PROJECT_ROOT / "run_course_in_tmux.sh").read_text(encoding="utf-8")

    forbidden = (
        "load_registry_candidate",
        "write_registry_material",
        "ensure_course_registry_material",
        "course_registry.json",
        ".course_materials_manifest.json",
        "--no-register",
    )
    assert all(token not in source for token in forbidden)

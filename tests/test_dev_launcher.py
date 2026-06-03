"""本地联调启动脚本与端口配置测试模块。

作用：
    验证 tmux 本地联调脚本已经提供帮助入口，并确保前后端默认端口与代理目标保持一致。

调用场景：
    开发者调整联调启动脚本或前后端端口定义后，通过 pytest 运行本文件做回归验证。
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_dev_launcher_help_mentions_ports_and_session() -> None:
    """验证本地联调脚本存在且帮助信息说明默认端口与专用会话。"""

    script_path = PROJECT_ROOT / "run_dev_stack_in_tmux.sh"

    result = subprocess.run(
        ["bash", str(script_path), "--help"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "8174" in result.stdout
    assert "5174" in result.stdout
    assert "study-content-opt-dev" in result.stdout


def test_langgraph_studio_launcher_help_mentions_legacy_notice() -> None:
    """验证 LangSmith Studio 启动脚本帮助信息会提示已停用。"""

    script_path = PROJECT_ROOT / "run_langgraph_studio_in_tmux.sh"

    result = subprocess.run(
        ["bash", str(script_path), "--help"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "study-content-opt-studio" in result.stdout
    assert "已停用" in result.stdout
    assert "run_course_in_tmux.sh" in result.stdout


def test_course_in_studio_launcher_help_mentions_legacy_notice() -> None:
    """验证历史 Studio 课程脚本帮助信息会提示已停用。"""

    script_path = PROJECT_ROOT / "run_course_in_studio.sh"

    result = subprocess.run(
        ["bash", str(script_path), "--help"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "run_course_in_studio.sh [course_id] [lesson_id]" in result.stdout
    assert "已停用" in result.stdout
    assert "run_course_in_tmux.sh" in result.stdout


def test_course_tmux_launcher_uses_course_identity_instead_of_legacy_output_path() -> None:
    """验证课程 tmux 脚本不再硬编码旧式顶层产物目录。"""

    script_path = PROJECT_ROOT / "run_course_in_tmux.sh"
    script_text = script_path.read_text(encoding="utf-8")

    assert "--course-id %q --lesson-id %q" in script_text
    assert "artifacts/courses_${COURSE_ID}_${LESSON_ID}" not in script_text
    assert "COURSE_DIR=\"$PROJECT_ROOT/courses/$COURSE_ID/$LESSON_ID\"" not in script_text


def test_frontend_dev_port_and_proxy_target_are_aligned() -> None:
    """验证前端开发端口与代理目标已经统一到新的本地联调约定。"""

    package_json_path = PROJECT_ROOT / "frontend" / "render-basic" / "package.json"
    vite_config_path = PROJECT_ROOT / "frontend" / "render-basic" / "vite.config.ts"

    package_json = json.loads(package_json_path.read_text(encoding="utf-8"))
    vite_config = vite_config_path.read_text(encoding="utf-8")

    assert "--port 5174" in package_json["scripts"]["dev"]
    assert "port: 5174" in vite_config
    assert 'target: "http://127.0.0.1:8174"' in vite_config

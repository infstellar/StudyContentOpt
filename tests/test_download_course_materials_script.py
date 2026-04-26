"""课程资料下载脚本的目录整理测试模块。

作用：
    以黑盒方式验证 `courses/download_course_materials.sh` 在下载课程资料包后，
    能否将标准资料包结构整理为项目约定的 `courses/<course_id>/<序号>/` 目录。

调用场景：
    调整课程资料下载脚本的目录识别或整理规则后，通过 pytest 运行本文件做回归验证。
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _write_material_zip(zip_path: Path) -> None:
    """构造标准课程资料包。

    作用：
        生成与线上资料包一致的顶层多目录结构，每个目录都包含 PDF 与
        `subtitle_ragflow.md`，用于验证脚本是否按课次顺序整理目录。

    关键输入输出：
        输入为待创建 zip 的路径；输出为写入完成的 zip 文件。

    调用场景：
        下载脚本测试需要一个稳定、可重复的本地资料包夹具时调用。
    """

    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("406974/subtitle_ragflow.md", "第一课字幕")
        archive.writestr("406974/ppt_64570_406974.pdf", b"%PDF-1.4 first lesson")
        archive.writestr("407022/subtitle_ragflow.md", "第二课字幕")
        archive.writestr("407022/ppt_64570_407022.pdf", b"%PDF-1.4 second lesson")


def _write_out_of_id_order_material_zip(zip_path: Path) -> None:
    """构造视频 ID 顺序与实际上课时间不一致的资料包。

    作用：
        生成一个能暴露排序缺陷的 zip：视频 ID 较大的目录实际发生得更早，
        用于验证下载脚本不能把视频 ID 当成课次顺序。

    关键输入输出：
        输入为待创建 zip 的路径；输出为写入完成的 zip 文件。

    调用场景：
        回归验证课程目录整理必须以字幕标题中的上课时间为准时调用。
    """

    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("406974/subtitle_ragflow.md", "# 2026-03-16第1-2节\n\n第一课字幕")
        archive.writestr("406974/ppt_64570_406974.pdf", b"%PDF-1.4 first lesson")
        archive.writestr("406978/subtitle_ragflow.md", "# 2026-03-23第1-2节\n\n第三课字幕")
        archive.writestr("406978/ppt_64570_406978.pdf", b"%PDF-1.4 third lesson")
        archive.writestr("407022/subtitle_ragflow.md", "# 2026-03-18第1-2节\n\n第二课字幕")
        archive.writestr("407022/ppt_64570_407022.pdf", b"%PDF-1.4 second lesson")


def _write_fake_curl_script(script_path: Path) -> None:
    """写入测试专用的 curl 替身脚本。

    作用：
        拦截下载脚本对 `curl` 的调用，将预制 zip 复制到目标输出路径，并返回
        固定的 200 状态码，避免测试依赖真实 HTTP 服务。

    关键输入输出：
        输入为替身脚本路径；输出为可执行的 shell 脚本文件。

    调用场景：
        黑盒执行下载脚本时，需要隔离外部网络依赖并稳定控制响应内容。
    """

    script_path.write_text(
        """#!/usr/bin/env bash
set -euo pipefail

headers_path=""
output_path=""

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
    -w|-sS|-s|-S|-L)
      shift
      if [[ "${1:-}" == "%{http_code}" ]]; then
        shift
      fi
      ;;
    *)
      shift
      ;;
  esac
done

cp "$STUB_MATERIAL_ZIP" "$output_path"
cat >"$headers_path" <<'EOF'
content-disposition: attachment; filename="course_64570_materials.zip"
EOF
printf '200'
""",
        encoding="utf-8",
    )
    script_path.chmod(script_path.stat().st_mode | stat.S_IXUSR)


def test_download_script_reorganizes_generic_material_zip(tmp_path: Path) -> None:
    """验证下载脚本可整理非 64598 课程的标准资料包结构。

    作用：
        通过伪造下载响应执行真实 bash 脚本，确认标准资料包会被重排为
        `courses/<course_id>/<序号>/` 目录，并将字幕文件统一改名为 `.txt`。

    关键输入输出：
        输入为 pytest 提供的临时目录；输出为脚本执行结果与整理后的文件系统状态。

    调用场景：
        需要回归验证课程资料包整理逻辑不再依赖 `64598` 课程号时调用。
    """

    project_copy = tmp_path / "project"
    shutil.copytree(PROJECT_ROOT / "courses", project_copy / "courses")

    materials_zip = tmp_path / "course_64570_materials.zip"
    _write_material_zip(materials_zip)

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _write_fake_curl_script(fake_bin / "curl")

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    env["STUB_MATERIAL_ZIP"] = str(materials_zip)

    result = subprocess.run(
        ["bash", str(project_copy / "courses" / "download_course_materials.sh"), "64570"],
        cwd=project_copy,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    lesson_one_dir = project_copy / "courses" / "64570" / "1"
    lesson_two_dir = project_copy / "courses" / "64570" / "2"

    assert result.returncode == 0
    assert "课程目录整理完成: 64570" in result.stdout
    assert "已跳过目录整理" not in result.stdout
    assert (lesson_one_dir / "subtitle_ragflow.txt").read_text(encoding="utf-8") == "第一课字幕"
    assert (lesson_one_dir / "ppt_64570_406974.pdf").exists()
    assert (lesson_two_dir / "subtitle_ragflow.txt").read_text(encoding="utf-8") == "第二课字幕"
    assert (lesson_two_dir / "ppt_64570_407022.pdf").exists()


def test_download_script_orders_lessons_by_actual_class_time(tmp_path: Path) -> None:
    """验证下载脚本按字幕标题中的实际上课时间整理课次。

    作用：
        构造视频 ID 顺序和上课时间顺序不一致的资料包，确认脚本输出的
        `1..n` 目录遵循实际上课时间，而不是顶层视频目录名。

    关键输入输出：
        输入为 pytest 提供的临时目录；输出为脚本执行结果与整理后的文件系统状态。

    调用场景：
        修改课程资料排序逻辑后，用于防止重新退化为按视频 ID 排序。
    """

    project_copy = tmp_path / "project"
    shutil.copytree(PROJECT_ROOT / "courses", project_copy / "courses")

    materials_zip = tmp_path / "course_64570_materials.zip"
    _write_out_of_id_order_material_zip(materials_zip)

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _write_fake_curl_script(fake_bin / "curl")

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    env["STUB_MATERIAL_ZIP"] = str(materials_zip)

    result = subprocess.run(
        ["bash", str(project_copy / "courses" / "download_course_materials.sh"), "64570"],
        cwd=project_copy,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    lesson_one_dir = project_copy / "courses" / "64570" / "1"
    lesson_two_dir = project_copy / "courses" / "64570" / "2"
    lesson_three_dir = project_copy / "courses" / "64570" / "3"

    assert result.returncode == 0
    assert (lesson_one_dir / "subtitle_ragflow.txt").read_text(encoding="utf-8").startswith(
        "# 2026-03-16"
    )
    assert (lesson_two_dir / "subtitle_ragflow.txt").read_text(encoding="utf-8").startswith(
        "# 2026-03-18"
    )
    assert (lesson_two_dir / "ppt_64570_407022.pdf").exists()
    assert (lesson_three_dir / "subtitle_ragflow.txt").read_text(encoding="utf-8").startswith(
        "# 2026-03-23"
    )
    assert (lesson_three_dir / "ppt_64570_406978.pdf").exists()

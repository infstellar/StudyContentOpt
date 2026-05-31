"""课程输入解析测试模块。

作用：
    验证课程目录解析逻辑可被 CLI 与 Studio 启动入口共享，并保持严格输入约束。

调用场景：
    调整课程目录结构、CLI 参数解析或 Studio 课程启动入口时运行。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from study_content_opt.course_inputs import (
    CourseInputError,
    resolve_course_dir_inputs,
    resolve_course_identity_inputs,
)


def _create_valid_course_dir(course_dir: Path) -> tuple[Path, Path]:
    """创建一个包含唯一字幕和课件的课程目录。"""

    course_dir.mkdir(parents=True)
    transcript_path = course_dir / "lesson.txt"
    slide_path = course_dir / "slides.pdf"
    transcript_path.write_text("demo", encoding="utf-8")
    slide_path.write_bytes(b"%PDF-1.4\n")
    return transcript_path, slide_path


def _write_course_registry(project_root: Path) -> None:
    """写入包含显式 artifact_path 的课程注册表。"""

    registry_path = project_root / "courses" / "course_registry.json"
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(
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
        ),
        encoding="utf-8",
    )


def test_resolve_course_dir_inputs_accepts_single_txt_and_pdf(tmp_path: Path) -> None:
    """课程目录中有唯一 txt 与 pdf 时应解析出对应路径。"""

    course_dir = tmp_path / "courses" / "71998" / "1"
    transcript_path, slide_path = _create_valid_course_dir(course_dir)

    resolved = resolve_course_dir_inputs(course_dir)

    assert resolved.transcript_path == transcript_path
    assert resolved.slide_path == slide_path


def test_resolve_course_dir_inputs_rejects_missing_course_dir(tmp_path: Path) -> None:
    """课程目录不存在时应给出可读错误。"""

    with pytest.raises(CourseInputError, match="课程目录不存在"):
        resolve_course_dir_inputs(tmp_path / "courses" / "missing")


def test_resolve_course_dir_inputs_rejects_multiple_txt_files(tmp_path: Path) -> None:
    """多个字幕文件时不应猜测使用哪一个。"""

    course_dir = tmp_path / "courses" / "broken"
    course_dir.mkdir(parents=True)
    (course_dir / "a.txt").write_text("a", encoding="utf-8")
    (course_dir / "b.txt").write_text("b", encoding="utf-8")
    (course_dir / "slides.pdf").write_bytes(b"%PDF-1.4\n")

    with pytest.raises(CourseInputError, match="必须且只能有 1 个字幕 txt 文件"):
        resolve_course_dir_inputs(course_dir)


def test_resolve_course_dir_inputs_rejects_multiple_pdf_files(tmp_path: Path) -> None:
    """多个课件文件时不应猜测使用哪一个。"""

    course_dir = tmp_path / "courses" / "broken"
    course_dir.mkdir(parents=True)
    (course_dir / "lesson.txt").write_text("a", encoding="utf-8")
    (course_dir / "a.pdf").write_bytes(b"%PDF-1.4\n")
    (course_dir / "b.pdf").write_bytes(b"%PDF-1.4\n")

    with pytest.raises(CourseInputError, match="必须且只能有 1 个课件 pdf 文件"):
        resolve_course_dir_inputs(course_dir)


def test_resolve_course_identity_inputs_rejects_non_numeric_ids(tmp_path: Path) -> None:
    """课程 ID 与课次编号必须是纯数字。"""

    with pytest.raises(CourseInputError, match="course_id 必须是纯数字"):
        resolve_course_identity_inputs(
            project_root=tmp_path,
            course_id="course-a",
            lesson_id="1",
        )
    with pytest.raises(CourseInputError, match="lesson_id 必须是纯数字"):
        resolve_course_identity_inputs(
            project_root=tmp_path,
            course_id="71998",
            lesson_id="lesson-a",
        )


def test_resolve_course_identity_inputs_builds_default_output_dir(tmp_path: Path) -> None:
    """课程身份解析应通过注册表生成 material_key 与默认输出目录。"""

    course_dir = tmp_path / "courses" / "71998" / "1"
    transcript_path, slide_path = _create_valid_course_dir(course_dir)
    _write_course_registry(tmp_path)

    resolved = resolve_course_identity_inputs(
        project_root=tmp_path,
        course_id="71998",
        lesson_id="1",
    )

    assert resolved.course_dir == course_dir
    assert resolved.transcript_path == transcript_path
    assert resolved.slide_path == slide_path
    assert resolved.material_key == "courses_71998_1"
    assert resolved.output_dir == tmp_path / "artifacts" / "71998" / "courses_71998_1"

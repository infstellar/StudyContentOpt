"""课程输入解析模块。

作用：
    统一解析课程目录、课程身份和默认输出目录，避免 CLI 与 Studio 调试入口
    分别维护不同的输入约束。

调用场景：
    `study-content-opt run --course-dir`、课程 tmux 脚本和 LangGraph Studio
    课程启动 helper 都会复用这里的解析结果。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from study_content_opt.course_registry import CourseRegistryError, load_project_course_registry


class CourseInputError(ValueError):
    """课程输入解析错误。

    作用：
        用领域异常承载课程目录、课程 ID 或课次编号的可读错误信息。

    调用场景：
        CLI 或脚本 helper 捕获后转换为各自入口的错误输出。
    """


@dataclass(frozen=True)
class ResolvedCourseInputs:
    """已解析的课程输入路径。

    作用：
        表示课程目录中唯一确定的字幕与课件文件。

    核心字段含义：
        `transcript_path` 为字幕文本路径；`slide_path` 为课件 PDF 路径。

    调用场景：
        图初始 state 构造前读取课程输入文件路径。
    """

    transcript_path: Path
    slide_path: Path


@dataclass(frozen=True)
class ResolvedCourseIdentityInputs:
    """已解析的课程身份运行输入。

    作用：
        把 `course_id` 和 `lesson_id` 展开为课程目录、输入文件与默认输出目录。

    核心字段含义：
        `course_dir` 是课程资料目录；`material_key` 是课程材料业务身份；
        `output_dir` 是默认产物目录。

    调用场景：
        Studio 课程启动 helper 按课程身份构造 LangGraph 初始 state 时使用。
    """

    course_dir: Path
    transcript_path: Path
    slide_path: Path
    material_key: str
    output_dir: Path


def validate_numeric_id(field_name: str, field_value: str) -> None:
    """校验课程身份字段是否为纯数字。

    作用：
        避免用任意字符串拼接课程目录路径，保持脚本入口行为明确。

    关键输入输出：
        输入为字段名和字段值；校验失败时抛出 `CourseInputError`。

    调用场景：
        按 `course_id lesson_id` 启动课程处理或 Studio run 前调用。
    """

    if not field_value.isdigit():
        raise CourseInputError(f"{field_name} 必须是纯数字，当前值: {field_value}")


def resolve_course_dir_inputs(course_dir: Path) -> ResolvedCourseInputs:
    """从课程目录中严格解析唯一字幕与课件文件。

    作用：
        要求课程目录直属文件中恰好存在 1 个 `.txt` 字幕和 1 个 `.pdf` 课件。

    关键输入输出：
        输入为课程目录路径；输出为已解析的字幕和课件路径。

    调用场景：
        CLI `--course-dir` 模式和 Studio 课程启动 helper 构造初始 state 前调用。
    """

    if not course_dir.exists() or not course_dir.is_dir():
        raise CourseInputError(f"课程目录不存在: {course_dir}")

    transcript_candidates = sorted(
        path for path in course_dir.iterdir() if path.is_file() and path.suffix.lower() == ".txt"
    )
    slide_candidates = sorted(
        path for path in course_dir.iterdir() if path.is_file() and path.suffix.lower() == ".pdf"
    )
    if len(transcript_candidates) != 1:
        raise CourseInputError(
            "课程目录中必须且只能有 1 个字幕 txt 文件，"
            f"当前找到 {len(transcript_candidates)} 个："
            f"{', '.join(path.name for path in transcript_candidates) or '无'}"
        )
    if len(slide_candidates) != 1:
        raise CourseInputError(
            "课程目录中必须且只能有 1 个课件 pdf 文件，"
            f"当前找到 {len(slide_candidates)} 个："
            f"{', '.join(path.name for path in slide_candidates) or '无'}"
        )
    return ResolvedCourseInputs(
        transcript_path=transcript_candidates[0],
        slide_path=slide_candidates[0],
    )


def resolve_course_identity_inputs(
    *,
    project_root: Path,
    course_id: str,
    lesson_id: str,
    output_dir: Path | None = None,
) -> ResolvedCourseIdentityInputs:
    """按课程 ID 和课次编号解析完整运行输入。

    作用：
        生成课程目录、输入文件路径和默认输出目录，并复用课程目录严格解析规则。

    关键输入输出：
        输入为项目根目录、课程 ID、课次编号和可选输出目录；
        输出为可直接构造图初始 state 的路径集合。

    调用场景：
        Studio 课程启动脚本接收课程身份后调用。
    """

    validate_numeric_id("course_id", course_id)
    validate_numeric_id("lesson_id", lesson_id)

    course_dir = project_root / "courses" / course_id / lesson_id
    resolved_inputs = resolve_course_dir_inputs(course_dir)
    material_key = f"courses_{course_id}_{lesson_id}"
    try:
        material_registration = load_project_course_registry(project_root).resolve_material(
            material_key
        )
    except CourseRegistryError as error:
        raise CourseInputError(str(error)) from error
    resolved_output_dir = (
        output_dir or project_root / "artifacts" / material_registration.artifact_path
    )
    return ResolvedCourseIdentityInputs(
        course_dir=course_dir,
        transcript_path=resolved_inputs.transcript_path,
        slide_path=resolved_inputs.slide_path,
        material_key=material_key,
        output_dir=resolved_output_dir,
    )

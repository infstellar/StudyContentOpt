"""课程输入解析模块。

作用：
    统一解析课程目录、课程身份和默认输出目录，避免 CLI 与 Studio 调试入口
    分别维护不同的输入约束。

调用场景：
    `study-content-opt run --course-dir`、课程 tmux 脚本和 LangGraph Studio
    课程启动 helper 都会复用这里的解析结果。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from study_content_opt.course_registry import (
    CourseMaterialRegistration,
    CourseRegistry,
    CourseRegistryError,
    load_project_course_registry,
)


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


@dataclass(frozen=True)
class CourseLessonManifestEntry:
    """本地课程资料 manifest 中的课次身份条目。

    作用：
        保存当前成功下载集合中的排序序号与稳定 `sub_id` 映射，支持旧
        `lesson_id=1..n` 输入作为 convenience 入口解析到稳定目录。

    核心字段含义：
        `order` 是当前成功下载集合按上课时间计算的展示/批处理顺序，
        不承诺跨下载稳定；`sub_id` 是后端稳定课次身份。

    调用场景：
        `resolve_course_identity_inputs()` 解析课程身份输入时读取。
    """

    order: str
    sub_id: str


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


def load_course_lesson_manifest(project_root: Path, course_id: str) -> list[CourseLessonManifestEntry]:
    """读取本地课程资料 manifest 中的课次身份映射。

    作用：
        从 `courses/<course_id>/.course_materials_manifest.json` 读取当前成功下载课次的
        `order -> sub_id` 映射；manifest 不存在时返回空列表。

    关键输入输出：
        输入为项目根目录和课程 ID；输出为已规范化的课次身份条目列表。

    调用场景：
        课程身份模式需要兼容旧排序序号时调用。
    """

    manifest_path = project_root / "courses" / course_id / ".course_materials_manifest.json"
    if not manifest_path.is_file():
        return []
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise CourseInputError(f"课程资料 manifest 不是合法 JSON: {manifest_path}") from error
    if not isinstance(payload, dict):
        raise CourseInputError(f"课程资料 manifest 根节点必须是 object: {manifest_path}")
    raw_lessons = payload.get("lessons")
    if not isinstance(raw_lessons, list):
        raise CourseInputError(f"课程资料 manifest 缺少 lessons 数组: {manifest_path}")
    entries: list[CourseLessonManifestEntry] = []
    for index, raw_lesson in enumerate(raw_lessons, start=1):
        if not isinstance(raw_lesson, dict):
            raise CourseInputError(f"课程资料 manifest 第 {index} 个课次不是 object。")
        sub_id = str(raw_lesson.get("sub_id") or "").strip()
        order = str(raw_lesson.get("order") or "").strip()
        if not sub_id or not order:
            raise CourseInputError(f"课程资料 manifest 第 {index} 个课次缺少 order 或 sub_id。")
        entries.append(CourseLessonManifestEntry(order=order, sub_id=sub_id))
    return entries


def _candidate_lesson_ids(
    *,
    manifest_entries: list[CourseLessonManifestEntry],
    lesson_id: str,
) -> list[str]:
    """按稳定身份优先规则生成待尝试的课次 ID 列表。"""

    if any(entry.sub_id == lesson_id for entry in manifest_entries):
        return [lesson_id]
    for entry in manifest_entries:
        if entry.order == lesson_id:
            return [entry.sub_id, lesson_id] if entry.sub_id != lesson_id else [lesson_id]
    return [lesson_id]


def _resolve_registered_material(
    *,
    registry: CourseRegistry,
    course_id: str,
    lesson_id: str,
) -> CourseMaterialRegistration | None:
    """按课程身份解析 registry 项，未登记时返回 None。"""

    material_key = f"courses_{course_id}_{lesson_id}"
    try:
        return registry.resolve_material(material_key)
    except CourseRegistryError:
        return None


def _try_resolve_course_identity(
    *,
    project_root: Path,
    registry: CourseRegistry,
    course_id: str,
    lesson_id: str,
    output_dir: Path | None,
) -> ResolvedCourseIdentityInputs | None:
    """尝试按单个课次身份解析课程输入，缺目录或缺 registry 时返回 None。"""

    course_dir = project_root / "courses" / course_id / lesson_id
    if not course_dir.is_dir():
        return None
    material_registration = _resolve_registered_material(
        registry=registry,
        course_id=course_id,
        lesson_id=lesson_id,
    )
    if material_registration is None:
        return None
    resolved_inputs = resolve_course_dir_inputs(course_dir)
    resolved_output_dir = (
        output_dir or project_root / "artifacts" / material_registration.artifact_path
    )
    return ResolvedCourseIdentityInputs(
        course_dir=course_dir,
        transcript_path=resolved_inputs.transcript_path,
        slide_path=resolved_inputs.slide_path,
        material_key=material_registration.material_key,
        output_dir=resolved_output_dir,
    )


def resolve_course_identity_inputs(
    *,
    project_root: Path,
    course_id: str,
    lesson_id: str,
    output_dir: Path | None = None,
) -> ResolvedCourseIdentityInputs:
    """按课程 ID 和课次身份解析完整运行输入。

    作用：
        优先把 `lesson_id` 解释为稳定 `sub_id`，再通过本地 manifest 支持旧排序序号
        convenience 输入，最后保留旧数字目录和旧 registry 项作为 legacy fallback。

    关键输入输出：
        输入为项目根目录、课程 ID、课次身份和可选输出目录；
        输出为可直接构造图初始 state 的路径集合。

    调用场景：
        Studio 课程启动脚本接收课程身份后调用。
    """

    validate_numeric_id("course_id", course_id)
    validate_numeric_id("lesson_id", lesson_id)

    try:
        registry = load_project_course_registry(project_root)
    except CourseRegistryError as error:
        raise CourseInputError(str(error)) from error

    manifest_entries = load_course_lesson_manifest(project_root, course_id)
    candidate_ids = _candidate_lesson_ids(
        manifest_entries=manifest_entries,
        lesson_id=lesson_id,
    )
    for candidate_lesson_id in candidate_ids:
        resolved = _try_resolve_course_identity(
            project_root=project_root,
            registry=registry,
            course_id=course_id,
            lesson_id=candidate_lesson_id,
            output_dir=output_dir,
        )
        if resolved is not None:
            return resolved

    expected_dirs = ", ".join(
        str(project_root / "courses" / course_id / candidate_id)
        for candidate_id in candidate_ids
    )
    expected_keys = ", ".join(
        f"courses_{course_id}_{candidate_id}" for candidate_id in candidate_ids
    )
    raise CourseInputError(
        "无法解析课程身份。"
        "lesson_id 首选稳定 sub_id，旧排序序号仅按当前本地 manifest convenience 映射；"
        f"已尝试目录: {expected_dirs}；已尝试 material_key: {expected_keys}"
    )

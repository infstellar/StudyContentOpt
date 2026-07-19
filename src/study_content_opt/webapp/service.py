"""渲染层产物读取与 DTO 适配服务模块。

作用：
    读取 `artifacts` 目录中的学习材料 JSON，
    并把原始产物转换成前端直接可用的 viewer DTO。

调用场景：
    FastAPI 路由在返回材料列表、详情和资源文件时会复用这里的服务。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import quote

from fastapi import HTTPException, status

from study_content_opt.config import AppSettings
from study_content_opt.course_registry import (
    CourseMaterialRegistration,
    CourseRegistryError,
    load_project_course_registry,
)
from study_content_opt.material_editing import (
    MaterialLinePatchConflictError,
    MaterialLinePatchService,
)
from study_content_opt.system_a.graphs.assembly.markdown_normalization import (
    sanitize_markdown_text,
)
from study_content_opt.system_a.graphs.assembly.models import (
    AdaptivePeriodBlock,
    LearningMaterial,
    PeriodSectionPlan,
    RawMaterialPeriodExplanation,
    StrategyFragment,
)
from study_content_opt.system_b.service import compute_material_fingerprint
from study_content_opt.system_b.material_enrichment import (
    EffectiveLearningMaterial,
    load_effective_learning_material,
)
from study_content_opt.system_b.storage import SystemBFileStorage
from study_content_opt.webapp.models import (
    InteractionContext,
    ViewerAdaptivePeriodBlock,
    ViewerAuxiliaryEntry,
    ViewerAuxiliarySidebar,
    ViewerAuxiliarySubtitleItem,
    ViewerCitationSlideSource,
    ViewerCitationSource,
    ViewerCitationSpan,
    ViewerCitationSubtitleSource,
    ViewerCompanionBlock,
    ViewerCourseOverview,
    ViewerFAQStructuredPayload,
    ViewerInteractiveBlock,
    ViewerMaterial,
    ViewerMaterialSummary,
    ViewerPeriod,
    ViewerPeriodMetadata,
    ViewerPeriodSectionPlan,
    ViewerQuizStructuredPayload,
    ViewerSection,
    ViewerSlide,
    ViewerStructuredPayload,
)

_CITATION_CATEGORY_LABELS = {
    "faq": "问答",
    "statement": "陈述",
    "multi_perspective": "多角度",
    "rhetorical_question": "设问",
    "overview": "概览",
    "raw_material_restatement": "原文",
    "quiz": "练习",
}
_TRAILING_CITE_PATTERN = re.compile(r"\s*\[cite:[^\]]+\]\s*[。！？!?.,，；;：:、]*\s*$")
_COURSE_MATERIAL_KEY_PATTERN = re.compile(r"^courses_(?P<course_id>[^_]+)_(?P<lesson_id>.+)$")


def _strip_trailing_cite_marker(value: str) -> str:
    """去掉行尾 cite 标记后返回可与无 cite 正文匹配的文本。

    作用：
        line patch 的 match 基于无 cite 正文，而 viewer 的 `content_with_cite`
        行尾可能带 `[cite:...]`，这里用于把二者对齐。

    调用场景：
        viewer 构造 patched `content_with_cite` 时校验插入锚点。
    """

    return _TRAILING_CITE_PATTERN.sub("", value).strip()


def _resolve_citation_category_label(fragment: StrategyFragment) -> str | None:
    """解析 fragment 的正文 cite 短类别标签。

    作用：
        把内部策略或来源标签转换为面向用户的短中文类别，
        供 viewer inline cite 在不改变 cite id 的前提下增强可读性。

    关键输入输出：
        输入为单个策略 fragment；输出为短类别标签，无法识别时返回 `None`。

    调用场景：
        `_build_viewer_section()` 构造 `ViewerCitationSource` 时调用。
    """

    candidate_keys = [fragment.source_tag, fragment.strategy_name]
    for key in candidate_keys:
        if key and key in _CITATION_CATEGORY_LABELS:
            return _CITATION_CATEGORY_LABELS[key]
    return None


class ArtifactMaterialService:
    """离线产物读取服务。

    作用：
        统一封装材料列表扫描、单个材料读取、viewer DTO 组装和静态资源路径解析。

    核心字段含义：
        `artifacts_dir` 指向学习材料产物根目录；
        `project_root` 用于把相对路径资源解析到仓库范围内，避免前端拿到不可访问的本地路径。

    调用场景：
        FastAPI 应用启动后创建一个服务实例，并在每次请求中复用。
    """

    def __init__(
        self,
        *,
        artifacts_dir: Path,
        project_root: Path,
        settings: AppSettings,
    ) -> None:
        """初始化产物读取服务。

        作用：
            保存产物根目录和仓库根目录，作为后续所有读取与路径校验的基础。

        关键输入输出：
            输入为两个目录路径；输出为完成初始化的服务对象。

        调用场景：
            `create_webapp()` 在应用启动时调用一次。
        """

        self.artifacts_dir = artifacts_dir.resolve()
        self.project_root = project_root.resolve()
        self.settings = settings
        self._cache_dir = self._resolve_project_relative_path(settings.cache_dir)
        self._course_registry_path = self.project_root / "courses" / "course_registry.json"
        self._course_registry_mtime_ns = self._course_registry_path.stat().st_mtime_ns
        self.course_registry = load_project_course_registry(self.project_root)
        self.system_b_overlay_storage = self._build_system_b_overlay_storage()

    def list_materials(self) -> list[ViewerMaterialSummary]:
        """扫描可用学习材料列表。

        作用：
            遍历产物根目录下的 `learning_material.json` 文件，
            并返回适合前端列表页展示的轻量摘要。

        关键输入输出：
            无显式输入；输出为按课程分组和课次顺序排序的材料摘要列表。

        调用场景：
            材料列表接口调用。
        """

        self._reload_course_registry_if_changed()
        sortable_summaries: list[tuple[tuple[str, int, int, str], ViewerMaterialSummary]] = []
        manifest_order_cache: dict[str, dict[str, int]] = {}
        for registration in self.course_registry.iter_materials():
            material_path = self._material_json_path_from_artifact_path(
                registration.artifact_path
            )
            if not material_path.is_file():
                continue
            learning_material = self._load_learning_material(material_path)
            try:
                # 列表展示名优先使用相对仓库根目录的路径，
                # 这样能稳定区分不同产物目录，又不会把绝对路径直接暴露给前端。
                path_label = material_path.parent.relative_to(self.project_root).as_posix()
            except ValueError:
                path_label = registration.artifact_path
            lesson_id, lesson_order = self._resolve_material_lesson_metadata(
                registration=registration,
                manifest_order_cache=manifest_order_cache,
            )
            course_id = registration.scope.course_category
            course_name = registration.scope.course_category_name or course_id
            summary = ViewerMaterialSummary(
                    key=registration.material_key,
                    title=learning_material.title,
                    path_label=path_label,
                    period_count=len(learning_material.content_core.periods),
                    section_count=len(learning_material.sections),
                    course_id=course_id,
                    course_name=course_name,
                    lesson_id=lesson_id,
                    lesson_order=lesson_order,
            )
            sortable_summaries.append(
                (
                    (
                        course_id,
                        lesson_order if lesson_order is not None else 1_000_000_000,
                        registration.registry_order,
                        registration.material_key,
                    ),
                    summary,
                )
            )
        return [summary for _, summary in sorted(sortable_summaries, key=lambda item: item[0])]

    def _resolve_material_lesson_metadata(
        self,
        *,
        registration: CourseMaterialRegistration,
        manifest_order_cache: dict[str, dict[str, int]],
    ) -> tuple[str | None, int | None]:
        """解析材料摘要中的课次身份和展示顺序。

        作用：
            把 registry 身份、本地课程 manifest 和旧序号 key 统一转换为 viewer
            列表可消费的 `lesson_id` 与 `lesson_order`。

        关键输入输出：
            输入为单个注册材料和 course_id 到 manifest 映射的缓存；输出为可为空的
            课次 id 与课次展示顺序。

        调用场景：
            `list_materials()` 构造轻量材料摘要时调用。
        """

        course_id = registration.scope.course_category
        match = _COURSE_MATERIAL_KEY_PATTERN.fullmatch(registration.material_key)
        if match is None or match.group("course_id") != course_id:
            return None, None
        lesson_id = match.group("lesson_id")
        manifest_order_by_sub_id = manifest_order_cache.setdefault(
            course_id,
            self._load_course_manifest_order_lookup(course_id),
        )
        if lesson_id in manifest_order_by_sub_id:
            return lesson_id, manifest_order_by_sub_id[lesson_id]
        if lesson_id.isdigit():
            return lesson_id, int(lesson_id)
        return lesson_id, None

    def _load_course_manifest_order_lookup(self, course_id: str) -> dict[str, int]:
        """读取本地课程 manifest 中的 `sub_id -> order` 映射。

        作用：
            为稳定 `sub_id` 材料提供当前成功下载集合中的展示顺序。

        关键输入输出：
            输入为课程 id；输出为 `sub_id` 到整数 order 的映射。manifest 缺失、
            JSON 异常或单条记录不完整时返回可用部分或空映射。

        调用场景：
            `list_materials()` 解析课程材料摘要顺序时按课程懒加载调用。
        """

        manifest_path = (
            self.project_root / "courses" / course_id / ".course_materials_manifest.json"
        )
        if not manifest_path.is_file():
            return {}
        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
        lessons = payload.get("lessons") if isinstance(payload, dict) else None
        if not isinstance(lessons, list):
            return {}
        order_by_sub_id: dict[str, int] = {}
        for lesson in lessons:
            if not isinstance(lesson, dict):
                continue
            sub_id = str(lesson.get("sub_id") or "").strip()
            try:
                order = int(lesson.get("order"))
            except (TypeError, ValueError):
                continue
            if sub_id:
                order_by_sub_id[sub_id] = order
        return order_by_sub_id

    def load_viewer_material(self, material_key: str) -> ViewerMaterial:
        """读取单个材料并转换为 viewer DTO。

        作用：
            根据材料 key 加载原始学习材料对象，并输出按阅读页面组织好的详情结构。

        关键输入输出：
            输入为材料 key；输出为一个 `ViewerMaterial`。

        调用场景：
            材料详情接口调用。
        """

        material_path = self._resolve_material_json_path(material_key)
        effective_material = self._load_effective_material(
            material_key=material_key,
            material_path=material_path,
        )
        learning_material = effective_material.base_material
        projected_learning_material = effective_material.material
        raw_material = json.loads(material_path.read_text(encoding="utf-8"))
        course_scope = self._resolve_artifact_course_scope(
            material_key=material_key,
            raw_material=raw_material,
        )
        material_fingerprint = compute_material_fingerprint(raw_material)
        fragment_lookup = {
            fragment.cite_id: fragment
            for fragment in learning_material.fragments
            if fragment.cite_id is not None
        }
        explanation_lookup = self._build_raw_material_explanation_lookup(learning_material)
        slide_image_lookup = self._build_citation_slide_image_lookup(learning_material)
        projected_content_lookup = self._build_projected_section_content_lookup(
            projected_learning_material,
            effective_material=effective_material,
        )
        projected_content_with_cite_lookup = (
            self._build_projected_section_content_with_cite_lookup(projected_learning_material)
        )
        sections_by_period_id = self._group_sections_by_period(learning_material)
        section_plan_lookup = self._build_section_plan_lookup(learning_material)
        adaptive_blocks_by_period_id = self._group_adaptive_blocks_by_period(learning_material)
        period_metadata_lookup = {
            item.period_id: ViewerPeriodMetadata.model_validate(item.model_dump(mode="json"))
            for item in learning_material.period_metadata
        }
        auxiliary_sidebar = self._build_viewer_auxiliary_sidebar(
            learning_material=learning_material,
            explanation_lookup=explanation_lookup,
        )
        before_all_sections = [
            self._build_viewer_section(
                section=section,
                material_id=learning_material.material_id,
                fragment_lookup=fragment_lookup,
                explanation_lookup=explanation_lookup,
                slide_image_lookup=slide_image_lookup,
                projected_content_lookup=projected_content_lookup,
                projected_content_with_cite_lookup=projected_content_with_cite_lookup,
            )
            for section in learning_material.sections
            if section.placement == "before_all"
        ]
        after_all_sections = [
            self._build_viewer_section(
                section=section,
                material_id=learning_material.material_id,
                fragment_lookup=fragment_lookup,
                explanation_lookup=explanation_lookup,
                slide_image_lookup=slide_image_lookup,
                projected_content_lookup=projected_content_lookup,
                projected_content_with_cite_lookup=projected_content_with_cite_lookup,
            )
            for section in learning_material.sections
            if section.placement == "after_all"
        ]
        periods = [
            ViewerPeriod(
                period_id=period.period_id,
                title=period.title,
                teaching_goal=period.teaching_goal,
                period_summary=period.period_summary,
                topic_tags=list(period.topic_tags),
                metadata=period_metadata_lookup.get(period.period_id),
                companion_block=self._build_viewer_companion_block(
                    explanation_lookup.get(period.period_id)
                ),
                section_plan=self._build_viewer_section_plan(
                    section_plan_lookup.get(period.period_id)
                ),
                sections=[
                    self._build_viewer_section(
                        section=section,
                        material_id=learning_material.material_id,
                        fragment_lookup=fragment_lookup,
                        explanation_lookup=explanation_lookup,
                        slide_image_lookup=slide_image_lookup,
                        projected_content_lookup=projected_content_lookup,
                        projected_content_with_cite_lookup=projected_content_with_cite_lookup,
                    )
                    for section in sections_by_period_id.get(period.period_id, [])
                ],
                interactive_blocks=self._build_viewer_interactive_blocks(
                    period_id=period.period_id,
                    fragments=learning_material.fragments,
                    explanation_lookup=explanation_lookup,
                    slide_image_lookup=slide_image_lookup,
                ),
                adaptive_blocks=[
                    self._build_viewer_adaptive_block(block)
                    for block in adaptive_blocks_by_period_id.get(period.period_id, [])
                ],
                slides=[
                    self._build_viewer_slide(
                        period_id=period.period_id,
                        material_id=learning_material.material_id,
                        slide_index=slide_index,
                        slide_unit=slide_unit,
                    )
                    for slide_index, slide_unit in enumerate(period.slide_units)
                ],
            )
            for period in learning_material.content_core.periods
        ]
        return ViewerMaterial(
            material_key=material_key,
            material_id=learning_material.material_id,
            course_scope=course_scope,
            material_fingerprint=material_fingerprint,
            title=learning_material.title,
            capabilities={
                "question": True,
                "feedback": False,
                "annotation": False,
                "text_polishing": self.settings.viewer_text_polishing_enabled,
                "text_polishing_min_length": self.settings.viewer_text_polishing_min_length,
                "manual_strategy_invocation": True,
                "available_manual_strategies": ["drawing_explanation"],
            },
            course_overview=(
                ViewerCourseOverview.model_validate(
                    learning_material.course_overview.model_dump(mode="json")
                )
                if learning_material.course_overview is not None
                else None
            ),
            auxiliary_sidebar=auxiliary_sidebar,
            before_all_sections=before_all_sections,
            periods=periods,
            after_all_sections=after_all_sections,
            source_coverage=dict(learning_material.source_coverage),
            generation_metadata=dict(learning_material.generation_metadata),
        )

    def load_raw_material(self, material_key: str) -> dict[str, object]:
        """读取单个材料的原始 JSON。

        作用：
            返回未做 viewer DTO 适配的原始学习材料内容，便于调试和对照。

        关键输入输出：
            输入为材料 key；输出为 JSON 对象字典。

        调用场景：
            原始材料调试接口调用。
        """

        material_path = self._resolve_material_json_path(material_key)
        return json.loads(material_path.read_text(encoding="utf-8"))

    def resolve_asset_path(self, asset_path: str) -> Path:
        """把资源路径字符串解析为仓库内安全文件路径。

        作用：
            支持前端通过相对路径访问图片或源文件；当 `.cache` 是符号链接时，
            允许访问配置缓存目录内的真实文件，同时阻止路径穿越。

        关键输入输出：
            输入为资源路径字符串；输出为经过校验的绝对路径。

        调用场景：
            资源文件接口调用。
        """

        candidate = Path(asset_path.strip())
        if not candidate.is_absolute() and ".." in candidate.parts:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Asset path must stay within the project root.",
            )
        resolved = candidate if candidate.is_absolute() else (self.project_root / candidate)
        resolved = resolved.resolve()
        if not self._is_allowed_asset_file_path(resolved):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Asset path must stay within the project root.",
            )
        if not resolved.is_file():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Asset file not found.",
            )
        return resolved

    def _resolve_project_relative_path(self, path_value: Path) -> Path:
        """把配置路径解析为绝对路径。

        作用：
            将相对配置路径按当前项目根目录解析，避免测试或不同启动目录下
            `.cache` 指向不一致。

        关键输入输出：
            输入为配置路径；输出为解析后的绝对路径。

        调用场景：
            初始化资源访问白名单时调用。
        """

        if path_value.is_absolute():
            return path_value.resolve()
        return (self.project_root / path_value).resolve()

    def _is_allowed_asset_file_path(self, resolved_path: Path) -> bool:
        """判断真实资源路径是否落在允许访问的文件根目录内。

        作用：
            同时允许项目根目录和配置缓存目录，兼容 `.cache` 为外部符号链接的布局。

        关键输入输出：
            输入为已解析的真实文件路径；输出是否允许通过资源接口访问。

        调用场景：
            `/api/assets` 路由解析文件路径时调用。
        """

        return resolved_path.is_relative_to(self.project_root) or resolved_path.is_relative_to(
            self._cache_dir
        )

    def _resolve_material_json_path(self, material_key: str) -> Path:
        """把材料 key 解析为 JSON 文件路径。"""

        self._reload_course_registry_if_changed()
        try:
            registration = self.course_registry.resolve_material(material_key)
        except CourseRegistryError as error:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(error),
            ) from error
        candidate = self._material_json_path_from_artifact_path(registration.artifact_path)
        if not candidate.is_relative_to(self.artifacts_dir):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Material key must stay within the artifacts directory.",
            )
        if not candidate.is_file():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Learning material not found.",
            )
        return candidate

    def _material_json_path_from_artifact_path(self, artifact_path: str) -> Path:
        """把注册表 artifact_path 转换为学习材料 JSON 路径。"""

        return (self.artifacts_dir / artifact_path / "learning_material.json").resolve()

    def _reload_course_registry_if_changed(self) -> None:
        """在课程注册表文件变更后自动重载内存缓存。

        作用：
            让本地 viewer 在新增或迁移材料后，通过刷新页面即可看到最新注册表，
            不必重启 FastAPI 后端。

        关键输入输出：
            无显式输入；若注册表 mtime 发生变化，则更新 `course_registry` 缓存。

        调用场景：
            材料列表和材料详情解析注册表前调用。
        """

        current_mtime_ns = self._course_registry_path.stat().st_mtime_ns
        if current_mtime_ns == self._course_registry_mtime_ns:
            return
        self.course_registry = load_project_course_registry(self.project_root)
        self._course_registry_mtime_ns = current_mtime_ns
        self.system_b_overlay_storage = self._build_system_b_overlay_storage()

    def _load_learning_material(self, material_path: Path) -> LearningMaterial:
        """读取并校验单个学习材料文件。"""

        return LearningMaterial.model_validate_json(material_path.read_text(encoding="utf-8"))

    def _load_effective_material(
        self,
        *,
        material_key: str,
        material_path: Path,
    ) -> EffectiveLearningMaterial:
        """按统一世界模型读取 stable material 与 System B overlay。"""

        return load_effective_learning_material(
            material_key=material_key,
            material_path=material_path,
            storage=self.system_b_overlay_storage,
        )

    def _build_system_b_overlay_storage(self) -> SystemBFileStorage:
        """构造只负责材料级 overlay 的 System B storage。"""

        return SystemBFileStorage(
            self.artifacts_dir / "system_b",
            system_b_material_path_resolver=self.course_registry.resolve_system_b_material_path,
        )

    def _resolve_artifact_course_scope(
        self,
        *,
        material_key: str,
        raw_material: dict[str, object],
    ):
        """从 artifact 读取并校验课程作用域。

        作用：
            保证 viewer 与 System B 只使用显式登记并已迁移的课程分类。

        关键输入输出：
            输入为材料 key 和原始 learning_material JSON；输出为注册表校验后的 CourseScope。

        调用场景：
            `load_viewer_material()` 构造详情 DTO 前调用。
        """

        if "course_scope" not in raw_material:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"learning_material.json for {material_key} is missing "
                    "course_scope; run migration."
                ),
            )
        try:
            return self.course_registry.validate_course_scope(
                material_key,
                raw_material.get("course_scope"),
            )
        except CourseRegistryError as error:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(error),
            ) from error

    def _group_sections_by_period(self, learning_material: LearningMaterial) -> dict[str, list]:
        """按 period 把正文段落归组。"""

        grouped: dict[str, list] = {}
        for section in learning_material.sections:
            if section.placement != "within_period" or section.period_id is None:
                continue
            grouped.setdefault(section.period_id, []).append(section)
        return grouped

    def _build_projected_section_content_lookup(
        self,
        learning_material: LearningMaterial,
        *,
        effective_material: EffectiveLearningMaterial | None = None,
    ) -> dict[str, str]:
        """构造应用 line patches 后的 section 正文查找表。

        作用：
            让 viewer 返回和 Markdown artifact 一致的 patched 正文流，
            同时保持 `learning_material.json` 中原始 section content 不被就地修改。

        关键输入输出：
            输入为学习材料；输出为 `section_id -> patched content` 字典。

        调用场景：
            `load_viewer_material()` 构造 section DTO 前调用。
        """

        if effective_material is not None:
            if not effective_material.material.line_patches:
                return {}
            return {
                section.section_id: section.content
                for section in effective_material.projection.sections
            }
        if not learning_material.line_patches:
            return {}
        projection = MaterialLinePatchService().rebuild_latest_projection(learning_material)
        return {section.section_id: section.content for section in projection.sections}

    def _build_projected_section_content_with_cite_lookup(
        self,
        learning_material: LearningMaterial,
    ) -> dict[str, str]:
        """构造应用插入型 line patches 后的带 cite 正文查找表。

        作用：
            让 viewer 在显示 PPT Markdown 插入内容的同时，尽量保留原有 inline cite token。
            这里只处理 `insert_before` / `insert_after`，因为 PPT 插入第一版不改写正文行。

        关键输入输出：
            输入为学习材料；输出为 `section_id -> patched content_with_cite`。

        调用场景：
            `_build_viewer_section()` 构造 `content_with_cite` 前调用。
        """

        if not learning_material.line_patches:
            return {}
        content_with_cite_by_section_id = {
            section.section_id: section.content_with_cite
            for section in learning_material.sections
            if section.content_with_cite
        }
        if not content_with_cite_by_section_id:
            return {}

        try:
            projection = MaterialLinePatchService().rebuild_latest_projection_from_section_texts(
                learning_material,
                content_with_cite_by_section_id,
                match_normalizer=_strip_trailing_cite_marker,
            )
        except MaterialLinePatchConflictError:
            return {}
        return {
            section.section_id: section.content
            for section in projection.sections
            if section.section_id in content_with_cite_by_section_id
        }

    def _build_section_plan_lookup(
        self,
        learning_material: LearningMaterial,
    ) -> dict[str, PeriodSectionPlan]:
        """按 period_id 建立 section plan 查找表。"""

        return {item.period_id: item for item in learning_material.period_section_plans}

    def _group_adaptive_blocks_by_period(
        self,
        learning_material: LearningMaterial,
    ) -> dict[str, list[AdaptivePeriodBlock]]:
        """按 period_id 聚合 adaptive blocks。"""

        grouped: dict[str, list[AdaptivePeriodBlock]] = {}
        for block in learning_material.adaptive_period_blocks:
            grouped.setdefault(block.period_id, []).append(block)
        return grouped

    def _build_viewer_section_plan(
        self,
        section_plan: PeriodSectionPlan | None,
    ) -> ViewerPeriodSectionPlan | None:
        """把后端 section plan 转换为 viewer DTO。"""

        if section_plan is None:
            return None
        return ViewerPeriodSectionPlan.model_validate(section_plan.model_dump(mode="json"))

    def _build_viewer_adaptive_block(
        self,
        block: AdaptivePeriodBlock,
    ) -> ViewerAdaptivePeriodBlock:
        """把 adaptive block 转换为 viewer DTO。"""

        return ViewerAdaptivePeriodBlock.model_validate(block.model_dump(mode="json"))

    def _build_raw_material_explanation_lookup(
        self,
        learning_material: LearningMaterial,
    ) -> dict[str, RawMaterialPeriodExplanation]:
        """按 period_id 建立原始资料解释层查找表。"""

        explanation_layer = learning_material.raw_material_explanation_layer
        if explanation_layer is None:
            return {}
        return {item.period_id: item for item in explanation_layer.periods}

    def _build_viewer_auxiliary_sidebar(
        self,
        *,
        learning_material: LearningMaterial,
        explanation_lookup: dict[str, RawMaterialPeriodExplanation],
    ) -> ViewerAuxiliarySidebar:
        """构造 viewer 辅助侧栏数据。

        作用：
            从 content_core.chunks 中筛选行政类 chunk，并结合原始资料解释层
            反查字幕正文与时间范围，组装成前端可直接渲染的附加内容入口。

        关键输入输出：
            输入为完整学习材料和 period 解释查找表；输出为包含“行政安排”入口的侧栏对象。

        调用场景：
            `load_viewer_material()` 在构造 `ViewerMaterial` 详情时调用。
        """

        period_lookup = {
            period.period_id: period.title for period in learning_material.content_core.periods
        }
        period_order_lookup = {
            period.period_id: index
            for index, period in enumerate(learning_material.content_core.periods)
        }
        administrative_items: list[ViewerAuxiliarySubtitleItem] = []
        seen_subtitle_ids: set[str] = set()
        administrative_chunks = [
            chunk
            for chunk in learning_material.content_core.chunks
            if chunk.chunk_type == "administrative"
        ]
        administrative_chunks.sort(
            key=lambda chunk: (
                period_order_lookup.get(chunk.period_id, len(period_order_lookup)),
                chunk.start_ts,
                chunk.end_ts,
                chunk.chunk_id,
            )
        )
        for chunk in administrative_chunks:
            explanation_period = explanation_lookup.get(chunk.period_id)
            if explanation_period is None:
                continue
            subtitle_lookup = {
                item.subtitle_id: item for item in explanation_period.subtitle_explanations
            }
            for subtitle_id in chunk.subtitle_ids:
                if subtitle_id in seen_subtitle_ids:
                    continue
                subtitle = subtitle_lookup.get(subtitle_id)
                if subtitle is None:
                    continue
                seen_subtitle_ids.add(subtitle_id)
                administrative_items.append(
                    ViewerAuxiliarySubtitleItem(
                        subtitle_id=subtitle.subtitle_id,
                        period_id=chunk.period_id,
                        period_title=period_lookup.get(chunk.period_id, chunk.period_id),
                        start_ts=subtitle.start_ts,
                        end_ts=subtitle.end_ts,
                        text=sanitize_markdown_text(subtitle.raw_text),
                        marker=str(chunk.chunk_type.value),
                        source_chunk_id=chunk.chunk_id,
                        source_chunk_summary=(
                            sanitize_markdown_text(chunk.summary) if chunk.summary else None
                        ),
                    )
                )
        administrative_items.sort(
            key=lambda item: (
                period_order_lookup.get(item.period_id, len(period_order_lookup)),
                item.start_ts,
                item.end_ts,
                item.subtitle_id,
            )
        )
        return ViewerAuxiliarySidebar(
            entries=[
                ViewerAuxiliaryEntry(
                    entry_id="administrative_arrangements",
                    title="行政安排",
                    kind="marked_subtitles",
                    items=administrative_items,
                )
            ]
        )

    def _build_viewer_section(
        self,
        *,
        section,
        material_id: str,
        fragment_lookup: dict[str, StrategyFragment],
        explanation_lookup: dict[str, RawMaterialPeriodExplanation],
        slide_image_lookup: dict[tuple[str, str], str | None],
        projected_content_lookup: dict[str, str],
        projected_content_with_cite_lookup: dict[str, str],
    ) -> ViewerSection:
        """把原始 section 转换为 viewer section。

        作用：
            在基本 section 字段之外，把 citation spans 与 cite hover 所需来源详情一起整理成 DTO。

        关键输入输出：
            输入为原始 section、material_id 和按 cite_id 建立的 fragment 查找表；
            输出为前端可直接消费的 `ViewerSection`。

        调用场景：
            材料详情接口在构造前置、period 内和后置段落时调用。
        """

        renderer_type = (
            "raw_material_restatement"
            if section.source_tag == "raw_material_restatement"
            else "markdown_default"
        )
        source_content = projected_content_lookup.get(section.section_id, section.content)
        sanitized_content = sanitize_markdown_text(source_content)
        source_content_with_cite = projected_content_with_cite_lookup.get(
            section.section_id,
            None if section.section_id in projected_content_lookup else section.content_with_cite,
        )
        sanitized_content_with_cite = (
            sanitize_markdown_text(source_content_with_cite)
            if source_content_with_cite is not None
            else None
        )
        citation_sources = []
        for fragment_id in section.source_fragment_ids:
            fragment = fragment_lookup.get(fragment_id)
            if fragment is None:
                continue
            citation_sources.append(
                self._build_viewer_citation_source(
                    fragment_id=fragment_id,
                    fragment=fragment,
                    fallback_period_id=section.period_id,
                    explanation_lookup=explanation_lookup,
                    slide_image_lookup=slide_image_lookup,
                )
            )
        section_subtitle_ids = list(getattr(section, "source_subtitle_ids", []) or [])
        section_slide_ids = list(getattr(section, "source_slide_ids", []) or [])
        section_subtitles = self._build_viewer_section_subtitles(
            period_id=section.period_id,
            source_subtitle_ids=section_subtitle_ids,
            explanation_lookup=explanation_lookup,
        )
        return ViewerSection(
            section_id=section.section_id,
            period_id=section.period_id,
            placement=section.placement,
            order=section.order,
            content=sanitized_content,
            content_with_cite=sanitized_content_with_cite,
            renderer_type=renderer_type,
            default_collapsed=section.source_tag == "raw_material_restatement",
            source_tag=section.source_tag,
            content_type=section.content_type,
            planned_section_id=section.planned_section_id,
            section_role=section.section_role,
            learning_goal=section.learning_goal,
            citation_spans=[
                ViewerCitationSpan(
                    start=item.start,
                    end=item.end,
                    cite_ids=list(item.cite_ids),
                )
                for item in section.citation_spans
            ],
            citation_sources=citation_sources,
            source_subtitle_ids=section_subtitle_ids,
            source_slide_ids=section_slide_ids,
            section_subtitles=section_subtitles,
            source_fragment_ids=list(section.source_fragment_ids),
            source_contribution_ids=list(section.source_contribution_ids),
            source_strategies=list(section.source_strategies),
            source_tags=list(section.source_tags),
            interaction_context=InteractionContext(
                material_id=material_id,
                period_id=section.period_id,
                section_id=section.section_id,
                anchor_type="section",
            ),
        )

    def _build_viewer_section_subtitles(
        self,
        *,
        period_id: str | None,
        source_subtitle_ids: list[str],
        explanation_lookup: dict[str, RawMaterialPeriodExplanation],
    ) -> list[ViewerCitationSubtitleSource]:
        """按 section 来源范围组装字幕解释列表。

        作用：
            复用原始资料解释层，为没有正文 cite 的 section 也提供可展开的字幕与解释。

        关键输入输出：
            输入为 section 的 period 和字幕 id 列表；输出为按 id 顺序排列的 viewer 字幕来源。

        调用场景：
            `_build_viewer_section()` 构造 section 级来源框 DTO 时调用。
        """

        if period_id is None or not source_subtitle_ids:
            return []
        explanation_period = explanation_lookup.get(period_id)
        if explanation_period is None:
            return []
        subtitle_lookup = {
            item.subtitle_id: item for item in explanation_period.subtitle_explanations
        }
        subtitles: list[ViewerCitationSubtitleSource] = []
        for subtitle_id in source_subtitle_ids:
            item = subtitle_lookup.get(subtitle_id)
            if item is None:
                continue
            subtitles.append(
                ViewerCitationSubtitleSource(
                    subtitle_id=item.subtitle_id,
                    start_ts=item.start_ts,
                    end_ts=item.end_ts,
                    text=sanitize_markdown_text(item.raw_text),
                    explanation=(
                        sanitize_markdown_text(item.explanation)
                        if item.explanation
                        else None
                    ),
                    omission_reason=item.omission_reason,
                )
            )
        return subtitles

    def _build_viewer_citation_source(
        self,
        *,
        fragment_id: str,
        fragment: StrategyFragment,
        fallback_period_id: str | None,
        explanation_lookup: dict[str, RawMaterialPeriodExplanation],
        slide_image_lookup: dict[tuple[str, str], str | None],
    ) -> ViewerCitationSource:
        """把单个 fragment 映射为 viewer citation source。

        作用：
            统一 section cite 和 interactive block 的来源详情构造逻辑，
            避免 quiz 等交互块产生第二套 provenance 旁路。

        关键输入输出：
            输入为 fragment、兜底 period id 与来源查找表；
            输出为前端可直接展示的 `ViewerCitationSource`。

        调用场景：
            `_build_viewer_section()` 和 `_build_viewer_interactive_blocks()` 共用。
        """

        resolved_period_id = fragment.period_id or fallback_period_id
        explanation_period = explanation_lookup.get(resolved_period_id)
        subtitle_explanation_lookup = (
            {item.subtitle_id: item for item in explanation_period.subtitle_explanations}
            if explanation_period is not None
            else {}
        )
        sanitized_full_text = sanitize_markdown_text(fragment.content)
        return ViewerCitationSource(
            cite_id=fragment_id,
            strategy_name=fragment.strategy_name,
            source_tag=fragment.source_tag,
            content_type=fragment.content_type,
            category_label=_resolve_citation_category_label(fragment),
            preview_text=self._build_preview_text(sanitized_full_text),
            full_text=sanitized_full_text,
            structured_payload=self._build_viewer_structured_payload(fragment),
            source_subtitle_ids=list(fragment.source_subtitle_ids),
            source_slide_ids=list(fragment.source_slide_ids),
            source_subtitles=[
                ViewerCitationSubtitleSource(
                    subtitle_id=item.subtitle_id,
                    start_ts=item.start_ts,
                    end_ts=item.end_ts,
                    text=sanitize_markdown_text(item.text),
                    explanation=(
                        sanitize_markdown_text(
                            subtitle_explanation_lookup[item.subtitle_id].explanation or ""
                        )
                        if item.subtitle_id in subtitle_explanation_lookup
                        and subtitle_explanation_lookup[item.subtitle_id].explanation
                        else None
                    ),
                    omission_reason=(
                        subtitle_explanation_lookup[item.subtitle_id].omission_reason
                        if item.subtitle_id in subtitle_explanation_lookup
                        else None
                    ),
                )
                for item in fragment.source_subtitles
            ],
            source_slides=[
                ViewerCitationSlideSource(
                    slide_id=item.slide_id,
                    page_index=item.page_index,
                    image_url=(
                        slide_image_lookup.get((resolved_period_id, item.slide_id))
                        if resolved_period_id is not None
                        else None
                    ),
                    vlm_summary=sanitize_markdown_text(item.vlm_summary),
                    extracted_text=sanitize_markdown_text(item.extracted_text),
                    visual_entities=list(item.visual_entities),
                    formula_notes=[sanitize_markdown_text(note) for note in item.formula_notes],
                )
                for item in fragment.source_slides
            ],
        )

    def _build_viewer_interactive_blocks(
        self,
        *,
        period_id: str,
        fragments: list[StrategyFragment],
        explanation_lookup: dict[str, RawMaterialPeriodExplanation],
        slide_image_lookup: dict[tuple[str, str], str | None],
    ) -> list[ViewerInteractiveBlock]:
        """把当前 period 的交互型 fragment 映射为 viewer interactive blocks。"""

        blocks: list[ViewerInteractiveBlock] = []
        for index, fragment in enumerate(fragments, start=1):
            if fragment.period_id != period_id:
                continue
            if fragment.composition_mode != "preserve_as_interactive_block":
                continue
            if fragment.cite_id is None:
                continue
            structured_payload = self._build_viewer_structured_payload(fragment)
            if structured_payload is None or structured_payload.kind != "quiz":
                continue
            citation_source = self._build_viewer_citation_source(
                fragment_id=fragment.cite_id,
                fragment=fragment,
                fallback_period_id=period_id,
                explanation_lookup=explanation_lookup,
                slide_image_lookup=slide_image_lookup,
            )
            blocks.append(
                ViewerInteractiveBlock(
                    block_id=f"interactive_{period_id}_{index:03d}",
                    period_id=period_id,
                    cite_id=fragment.cite_id,
                    title=structured_payload.title,
                    structured_payload=structured_payload,
                    citation_source=citation_source,
                )
            )
        return blocks

    def _build_viewer_companion_block(
        self,
        explanation: RawMaterialPeriodExplanation | None,
    ) -> ViewerCompanionBlock | None:
        """把 period 级原始资料解释对象映射为 viewer companion 视图。"""

        if explanation is None or not explanation.companion_content:
            return None
        return ViewerCompanionBlock(
            period_id=explanation.period_id,
            title="原始资料解释",
            content=sanitize_markdown_text(explanation.companion_content),
        )

    def _build_citation_slide_image_lookup(
        self,
        learning_material: LearningMaterial,
    ) -> dict[tuple[str, str], str | None]:
        """按 period 与 slide 身份建立 cite 侧可复用的图片 URL 查找表。

        作用：
            让 cite DTO 在不依赖前端反查 `periods[].slides[]` 的前提下，
            直接获得当前 slide 对应的图片锚点 URL。

        关键输入输出：
            输入为完整学习材料对象；输出为 `(period_id, slide_id) -> image_url` 查找表。

        调用场景：
            `load_viewer_material()` 在构造 cite source DTO 前调用。
        """

        slide_image_lookup: dict[tuple[str, str], str | None] = {}
        for period in learning_material.content_core.periods:
            for slide_unit in period.slide_units:
                slide_image_lookup[(period.period_id, slide_unit.slide_id)] = (
                    self._build_asset_url(slide_unit.image_path)
                )
        return slide_image_lookup

    def _build_preview_text(self, content: str) -> str:
        """把 fragment 正文压缩为 hover 卡片中的短摘要。

        作用：
            去掉多余空白和常见 Markdown 标记，避免 cite 浮层直接显示过长原文。

        关键输入输出：
            输入为 fragment 的 Markdown 正文；输出为适合 hover 卡片展示的短文本。

        调用场景：
            `_build_viewer_section()` 在生成 `citation_sources` 时调用。
        """

        normalized = re.sub(r"[#>*`]+", " ", content)
        normalized = re.sub(r"\s+", " ", normalized).strip()
        if len(normalized) <= 140:
            return normalized
        return normalized[:137].rstrip() + "..."

    def _build_viewer_structured_payload(
        self,
        fragment: StrategyFragment,
    ) -> ViewerStructuredPayload | None:
        """把通用策略片段中的结构化载荷映射为 viewer DTO。"""

        payload = fragment.structured_payload
        if payload is None:
            return None
        if payload.kind == "faq":
            return ViewerFAQStructuredPayload.model_validate(
                payload.model_dump(mode="json"),
            )
        if payload.kind == "quiz":
            return ViewerQuizStructuredPayload.model_validate(
                payload.model_dump(mode="json"),
            )
        return None

    def _build_viewer_slide(
        self,
        *,
        period_id: str,
        material_id: str,
        slide_index: int,
        slide_unit,
    ) -> ViewerSlide:
        """把原始 slide 转换为 viewer slide。

        作用：
            为 slide 侧栏和预览弹层输出可直接消费的 viewer DTO，
            并在输出前复用正文同源的 Markdown 兼容清洗规则。

        关键输入输出：
            输入为当前 period 上下文和单个 `slide_unit`；
            输出为已经补齐资源 URL、交互上下文和可渲染文本字段的 `ViewerSlide`。

        调用场景：
            `build_material_detail()` 在组织每个 period 的 `slides[]` 列表时调用。
        """

        slide_instance_id = f"{period_id}:{slide_unit.slide_id}:{slide_index}"
        return ViewerSlide(
            slide_instance_id=slide_instance_id,
            period_id=period_id,
            slide_id=slide_unit.slide_id,
            page_index=slide_unit.page_index,
            image_url=self._build_asset_url(slide_unit.image_path),
            source_file_url=self._build_asset_url(slide_unit.source_path),
            slide_type=slide_unit.slide_type,
            visual_content_type=str(slide_unit.visual_content_type),
            extracted_text=sanitize_markdown_text(slide_unit.extracted_text),
            vlm_summary=sanitize_markdown_text(slide_unit.vlm_summary),
            visual_entities=list(slide_unit.visual_entities),
            formula_notes=list(slide_unit.formula_notes),
            interaction_context=InteractionContext(
                material_id=material_id,
                period_id=period_id,
                slide_instance_id=slide_instance_id,
                slide_id=slide_unit.slide_id,
                anchor_type="slide",
            ),
        )

    def _build_asset_url(self, path_value: Path | None) -> str | None:
        """把本地路径转换成前端可访问的资源 URL。"""

        if path_value is None:
            return None
        if path_value.is_absolute():
            relative_path = path_value.resolve().relative_to(self.project_root)
        else:
            relative_path = path_value
        return f"/api/assets?path={quote(relative_path.as_posix())}"

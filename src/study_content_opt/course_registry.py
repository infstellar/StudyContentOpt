"""课程分类注册表模块。

作用：
    读取并校验 `courses/course_registry.json`，把材料 key 显式映射到课程分类作用域、
    artifact 物理路径和 System B 课程存储路径。

调用场景：
    System A 写入学习材料 `course_scope`、webapp 读取 artifact、System B 解析画像作用域时使用。
"""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Any

from pydantic import BaseModel, field_validator


class CourseRegistryError(ValueError):
    """课程注册表错误。

    作用：
        表示课程注册表缺失、格式错误、重复登记或 material_key 未登记。

    调用场景：
        注册表加载、校验和解析课程作用域失败时抛出。
    """


class CourseScope(BaseModel):
    """材料所属课程分类作用域。

    作用：
        作为 System B 画像、问题分析和会话列表的统一作用域描述。

    核心字段含义：
        `course_category` 是显式登记的课程分类；
        `course_category_name` 是可展示名称；
        `profile_scope_id` 是 System B 存储与查询使用的稳定 key。

    调用场景：
        artifact `course_scope` 字段、System B 模型和 webapp 响应复用该对象。
    """

    course_category: str
    course_category_name: str | None = None
    profile_scope_id: str

    @field_validator("course_category", "profile_scope_id")
    @classmethod
    def require_non_blank_scope_text(cls, value: str) -> str:
        """校验作用域关键字段必须非空。"""

        stripped = value.strip()
        if not stripped:
            raise ValueError("course scope field must not be blank.")
        return stripped

    @classmethod
    def from_category(cls, category: str, name: str | None = None) -> CourseScope:
        """由课程分类构造标准画像作用域。"""

        normalized = category.strip()
        return cls(
            course_category=normalized,
            course_category_name=name.strip() if isinstance(name, str) and name.strip() else None,
            profile_scope_id=f"course_category:{normalized}",
        )


class CourseMaterialRegistration(BaseModel):
    """课程材料注册信息。

    作用：
        绑定稳定 `material_key`、artifact 相对路径、System B 存储相对路径和课程作用域。

    核心字段含义：
        `material_key` 是业务身份；`artifact_path` 是 `artifacts` 下的相对目录；
        `system_b_path` 是 `artifacts/system_b` 下的相对目录；`scope` 是课程分类作用域；
        `registry_order` 是材料在注册表中的人工登记顺序，用于缺少课次排序时稳定展示。

    调用场景：
        System A 解析默认输出目录、viewer 读取材料、System B 定位课程分片时使用。
    """

    material_key: str
    artifact_path: str
    system_b_path: str
    scope: CourseScope
    registry_order: int

    @field_validator("material_key")
    @classmethod
    def require_non_blank_material_key(cls, value: str) -> str:
        """校验材料 key 必须非空。"""

        stripped = value.strip()
        if not stripped:
            raise ValueError("material_key must not be blank.")
        return stripped


class CourseRegistry:
    """课程分类注册表。

    作用：
        保存 material_key 到材料注册信息的显式映射，并拒绝任何未登记材料。

    调用场景：
        `CourseRegistry.load()` 从 JSON 文件创建实例后，调用 `resolve()` 或
        `resolve_material()` 获取材料作用域与物理路径。
    """

    def __init__(self, materials_by_key: dict[str, CourseMaterialRegistration]) -> None:
        """初始化已校验的 material_key 映射。"""

        self._materials_by_key = dict(materials_by_key)
        self._system_b_paths_by_scope_id = {
            registration.scope.profile_scope_id: registration.system_b_path
            for registration in self._materials_by_key.values()
        }

    @classmethod
    def empty(cls) -> CourseRegistry:
        """构造没有材料登记的用户级注册表。

        作用：
            表示新用户尚未同步任何课程的合法初始状态。

        关键输入输出：
            无输入；输出不含任何材料登记的注册表对象。

        调用场景：
            用户级 loader 遇到缺失文件或显式空 `categories` 时调用。
        """

        return cls({})

    @classmethod
    def load(cls, path: Path) -> CourseRegistry:
        """从 JSON 文件读取并校验课程注册表。"""

        if not path.exists():
            raise CourseRegistryError(f"Course registry not found: {path}")
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise CourseRegistryError(f"Course registry is not valid JSON: {path}") from error
        return cls.from_payload(payload)

    @classmethod
    def from_payload(cls, payload: object) -> CourseRegistry:
        """从已解析 JSON 对象构造课程注册表。"""

        if not isinstance(payload, dict):
            raise CourseRegistryError("Course registry root must be an object.")
        categories = payload.get("categories")
        if not isinstance(categories, dict) or not categories:
            raise CourseRegistryError("Course registry must contain non-empty categories.")

        materials_by_key: dict[str, CourseMaterialRegistration] = {}
        artifact_paths: dict[str, str] = {}
        next_registry_order = 0
        for category, raw_config in categories.items():
            category_id = str(category).strip()
            if not category_id:
                raise CourseRegistryError("Course category must not be blank.")
            if not isinstance(raw_config, dict):
                raise CourseRegistryError(f"Course category {category_id} must be an object.")
            system_b_path = _normalize_relative_path(
                raw_config.get("system_b_path"),
                field_name=f"system_b_path for course category {category_id}",
            )
            scope = CourseScope.from_category(
                category_id,
                _optional_text(raw_config.get("name")),
            )
            raw_materials = raw_config.get("materials")
            if not isinstance(raw_materials, list) or not raw_materials:
                raise CourseRegistryError(
                    f"Course category {category_id} must define non-empty materials "
                    "with material_key and artifact_path."
                )
            for raw_material in raw_materials:
                if not isinstance(raw_material, dict):
                    raise CourseRegistryError(
                        f"Course category {category_id} contains invalid material entry."
                    )
                material_key = str(raw_material.get("material_key") or "").strip()
                if not material_key:
                    raise CourseRegistryError(
                        f"Course category {category_id} contains blank material_key."
                    )
                if material_key in materials_by_key:
                    raise CourseRegistryError(
                        f"material_key {material_key} is registered more than once."
                    )
                artifact_path = _normalize_relative_path(
                    raw_material.get("artifact_path"),
                    field_name=f"artifact_path for material_key {material_key}",
                )
                if artifact_path in artifact_paths:
                    raise CourseRegistryError(
                        "artifact_path "
                        f"{artifact_path} is registered more than once "
                        f"({artifact_paths[artifact_path]}, {material_key})."
                    )
                artifact_paths[artifact_path] = material_key
                materials_by_key[material_key] = CourseMaterialRegistration(
                    material_key=material_key,
                    artifact_path=artifact_path,
                    system_b_path=system_b_path,
                    scope=scope,
                    registry_order=next_registry_order,
                )
                next_registry_order += 1
        return cls(materials_by_key)

    def resolve(self, material_key: str) -> CourseScope:
        """解析材料 key 所属课程作用域，未登记时失败。"""

        return self.resolve_material(material_key).scope

    def resolve_material(self, material_key: str) -> CourseMaterialRegistration:
        """解析材料 key 对应的完整注册信息。"""

        normalized = material_key.strip()
        if not normalized:
            raise CourseRegistryError("material_key must not be blank.")
        registration = self._materials_by_key.get(normalized)
        if registration is None:
            raise CourseRegistryError(f"material_key is not registered: {normalized}")
        return registration

    def resolve_artifact_path(self, material_key: str) -> str:
        """按材料 key 解析 artifact 相对路径。"""

        return self.resolve_material(material_key).artifact_path

    def resolve_system_b_path_for_material(self, material_key: str) -> str:
        """按材料 key 解析 System B 课程存储相对路径。"""

        return self.resolve_material(material_key).system_b_path

    def resolve_system_b_material_path(self, material_key: str) -> str:
        """按材料 key 解析 System B 材料级存储相对路径。

        作用：
            在不改变课程级 `system_b_path` 语义的前提下，从稳定 artifact 登记派生
            `<course_id>/<sub_id>` 材料级目录。

        关键输入输出：
            输入为已登记 material_key；输出为 `artifacts/system_b` 下的安全相对路径。

        调用场景：
            System B material enrichment overlay 和自动概念图资源定位时调用。
        """

        registration = self.resolve_material(material_key)
        artifact_path = PurePosixPath(registration.artifact_path)
        if len(artifact_path.parts) < 2:
            return f"{registration.system_b_path}/{artifact_path.name}"
        return f"{registration.system_b_path}/{artifact_path.name}"

    def resolve_system_b_path_for_scope(self, profile_scope_id: str) -> str:
        """按画像作用域解析 System B 课程存储相对路径。"""

        normalized = profile_scope_id.strip()
        if not normalized:
            raise CourseRegistryError("profile_scope_id must not be blank.")
        system_b_path = self._system_b_paths_by_scope_id.get(normalized)
        if system_b_path is None:
            raise CourseRegistryError(f"profile_scope_id is not registered: {normalized}")
        return system_b_path

    def iter_materials(self) -> list[CourseMaterialRegistration]:
        """按注册表人工登记顺序列出全部材料注册信息。"""

        return sorted(
            self._materials_by_key.values(),
            key=lambda registration: (registration.registry_order, registration.material_key),
        )

    def iter_system_b_paths(self) -> list[str]:
        """列出已登记的 System B 课程存储相对路径。"""

        return sorted(set(self._system_b_paths_by_scope_id.values()))

    def validate_course_scope(self, material_key: str, raw_scope: object) -> CourseScope:
        """校验 artifact 中的 course_scope 与注册表一致。"""

        expected = self.resolve(material_key)
        try:
            actual = CourseScope.model_validate(raw_scope)
        except Exception as error:
            raise CourseRegistryError(
                f"Invalid course_scope for material_key {material_key}."
            ) from error
        if actual != expected:
            raise CourseRegistryError(
                f"course_scope for material_key {material_key} does not match registry."
            )
        return actual

    def model_dump(self) -> dict[str, Any]:
        """导出调试用 material_key 到注册信息映射。"""

        return {
            key: registration.model_dump(mode="json")
            for key, registration in sorted(self._materials_by_key.items())
        }


def load_project_course_registry(project_root: Path) -> CourseRegistry:
    """读取项目默认课程注册表。"""

    return CourseRegistry.load(project_root / "courses" / "course_registry.json")


def load_user_course_registry(path: Path) -> CourseRegistry:
    """读取允许缺失或显式为空的用户级课程注册表。

    作用：
        为新用户提供合法空状态，同时继续拒绝损坏 JSON 和非法非空 schema。

    关键输入输出：
        输入用户作用域内的注册表路径；输出已校验注册表对象。

    调用场景：
        用户课程查询、同步预检和提交前重新加载 registry 时调用。
    """

    if path.is_symlink():
        raise CourseRegistryError("Course registry must not be a symbolic link.")
    if not path.exists():
        return CourseRegistry.empty()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as error:
        raise CourseRegistryError(f"Course registry is not valid JSON: {path}") from error
    if isinstance(payload, dict) and payload.get("categories") == {}:
        return CourseRegistry.empty()
    return CourseRegistry.from_payload(payload)


def _optional_text(value: object) -> str | None:
    """把注册表中的可选文本字段规范化。"""

    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _normalize_relative_path(value: object, *, field_name: str) -> str:
    """规范化注册表中的相对目录路径。

    作用：
        阻止绝对路径和 `..` 逃逸，让注册表路径始终相对其约定根目录。

    关键输入输出：
        输入为任意原始字段值和字段名；输出为 POSIX 风格相对路径。

    调用场景：
        解析 `artifact_path` 和 `system_b_path` 时调用。
    """

    if not isinstance(value, str):
        raise CourseRegistryError(f"{field_name} must be a relative path string.")
    stripped = value.strip().replace("\\", "/")
    if not stripped or stripped == ".":
        raise CourseRegistryError(f"{field_name} must not be blank.")
    path = PurePosixPath(stripped)
    if path.is_absolute() or ".." in path.parts:
        raise CourseRegistryError(f"{field_name} must stay within its storage root.")
    normalized = path.as_posix()
    if normalized in {"", "."}:
        raise CourseRegistryError(f"{field_name} must not be blank.")
    return normalized

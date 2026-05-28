"""课程分类注册表模块。

作用：
    读取并校验 `courses/course_registry.json`，把材料 key 显式映射到课程分类作用域。

调用场景：
    System A 写入学习材料 `course_scope`、webapp 读取 artifact、System B 解析画像作用域时使用。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator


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


class CourseRegistry:
    """课程分类注册表。

    作用：
        保存 material_key 到 CourseScope 的显式映射，并拒绝任何未登记材料。

    调用场景：
        `CourseRegistry.load()` 从 JSON 文件创建实例后，调用 `resolve()` 获取材料作用域。
    """

    def __init__(self, scopes_by_material_key: dict[str, CourseScope]) -> None:
        """初始化已校验的 material_key 映射。"""

        self._scopes_by_material_key = dict(scopes_by_material_key)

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

        scopes_by_material_key: dict[str, CourseScope] = {}
        for category, raw_config in categories.items():
            category_id = str(category).strip()
            if not category_id:
                raise CourseRegistryError("Course category must not be blank.")
            if not isinstance(raw_config, dict):
                raise CourseRegistryError(f"Course category {category_id} must be an object.")
            scope = CourseScope.from_category(
                category_id,
                _optional_text(raw_config.get("name")),
            )
            material_keys = raw_config.get("material_keys")
            if not isinstance(material_keys, list) or not material_keys:
                raise CourseRegistryError(
                    f"Course category {category_id} must define non-empty material_keys."
                )
            for raw_key in material_keys:
                material_key = str(raw_key).strip()
                if not material_key:
                    raise CourseRegistryError(
                        f"Course category {category_id} contains blank material_key."
                    )
                if material_key in scopes_by_material_key:
                    raise CourseRegistryError(
                        f"material_key {material_key} is registered more than once."
                    )
                scopes_by_material_key[material_key] = scope
        return cls(scopes_by_material_key)

    def resolve(self, material_key: str) -> CourseScope:
        """解析材料 key 所属课程作用域，未登记时失败。"""

        normalized = material_key.strip()
        if not normalized:
            raise CourseRegistryError("material_key must not be blank.")
        scope = self._scopes_by_material_key.get(normalized)
        if scope is None:
            raise CourseRegistryError(f"material_key is not registered: {normalized}")
        return scope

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
        """导出调试用 material_key 到作用域映射。"""

        return {
            key: scope.model_dump(mode="json")
            for key, scope in sorted(self._scopes_by_material_key.items())
        }


def load_project_course_registry(project_root: Path) -> CourseRegistry:
    """读取项目默认课程注册表。"""

    return CourseRegistry.load(project_root / "courses" / "course_registry.json")


def _optional_text(value: object) -> str | None:
    """把注册表中的可选文本字段规范化。"""

    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None

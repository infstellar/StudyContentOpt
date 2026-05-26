"""课程注册表测试模块。

作用：
    验证课程分类登记、作用域解析和强约束错误语义。

调用场景：
    调整 System B 课程分类作用域或 artifact 课程 scope 写入逻辑时运行。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from study_content_opt.course_registry import (
    CourseRegistry,
    CourseRegistryError,
    CourseScope,
)


def _write_registry(path: Path, payload: dict[str, object]) -> None:
    """写入测试用课程注册表 JSON。"""

    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_registry_resolves_registered_material_without_name_fallback(tmp_path: Path) -> None:
    """注册表应只按显式登记解析课程分类。"""

    registry_path = tmp_path / "course_registry.json"
    _write_registry(
        registry_path,
        {
            "categories": {
                "71998": {
                    "name": "信号与系统",
                    "material_keys": ["courses_71998_10", "courses_71998_11"],
                }
            }
        },
    )

    registry = CourseRegistry.load(registry_path)

    assert registry.resolve("courses_71998_10") == CourseScope(
        course_category="71998",
        course_category_name="信号与系统",
        profile_scope_id="course_category:71998",
    )
    with pytest.raises(CourseRegistryError, match="not registered"):
        registry.resolve("courses_71998_99")


def test_registry_rejects_duplicate_material_keys(tmp_path: Path) -> None:
    """同一个 material_key 不得登记到多个课程分类。"""

    registry_path = tmp_path / "course_registry.json"
    _write_registry(
        registry_path,
        {
            "categories": {
                "71998": {"material_keys": ["courses_shared_1"]},
                "64570": {"material_keys": ["courses_shared_1"]},
            }
        },
    )

    with pytest.raises(CourseRegistryError, match="courses_shared_1"):
        CourseRegistry.load(registry_path)

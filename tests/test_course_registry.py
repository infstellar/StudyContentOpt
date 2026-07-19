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
    """注册表应只按显式登记解析课程分类与物理路径。"""

    registry_path = tmp_path / "course_registry.json"
    _write_registry(
        registry_path,
        {
            "categories": {
                "71998": {
                    "name": "信号与系统",
                    "system_b_path": "71998",
                    "materials": [
                        {
                            "material_key": "courses_71998_10",
                            "artifact_path": "71998/courses_71998_10",
                        },
                        {
                            "material_key": "courses_71998_11",
                            "artifact_path": "71998/courses_71998_11",
                        },
                    ],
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
    material = registry.resolve_material("courses_71998_10")
    assert material.material_key == "courses_71998_10"
    assert material.artifact_path == "71998/courses_71998_10"
    assert material.system_b_path == "71998"
    with pytest.raises(CourseRegistryError, match="not registered"):
        registry.resolve("courses_71998_99")


def test_registry_preserves_material_registration_order_for_display_fallback(
    tmp_path: Path,
) -> None:
    """注册表应保留人工登记顺序，供 viewer 在缺少课次 order 时稳定展示。"""

    registry_path = tmp_path / "course_registry.json"
    _write_registry(
        registry_path,
        {
            "categories": {
                "sample": {
                    "name": "样例课程",
                    "system_b_path": "sample",
                    "materials": [
                        {
                            "material_key": "zeta_material",
                            "artifact_path": "sample/zeta",
                        },
                        {
                            "material_key": "alpha_material",
                            "artifact_path": "sample/alpha",
                        },
                    ],
                }
            }
        },
    )

    registry = CourseRegistry.load(registry_path)

    materials = registry.iter_materials()
    assert [material.material_key for material in materials] == [
        "zeta_material",
        "alpha_material",
    ]
    assert [material.registry_order for material in materials] == [0, 1]


def test_registry_rejects_duplicate_material_keys(tmp_path: Path) -> None:
    """同一个 material_key 不得登记到多个课程分类。"""

    registry_path = tmp_path / "course_registry.json"
    _write_registry(
        registry_path,
        {
            "categories": {
                "71998": {
                    "system_b_path": "71998",
                    "materials": [
                        {
                            "material_key": "courses_shared_1",
                            "artifact_path": "71998/courses_shared_1",
                        }
                    ],
                },
                "64570": {
                    "system_b_path": "64570",
                    "materials": [
                        {
                            "material_key": "courses_shared_1",
                            "artifact_path": "64570/courses_shared_1",
                        }
                    ],
                },
            }
        },
    )

    with pytest.raises(CourseRegistryError, match="courses_shared_1"):
        CourseRegistry.load(registry_path)


def test_registry_rejects_duplicate_artifact_paths(tmp_path: Path) -> None:
    """两个材料不得登记到同一个 artifact_path。"""

    registry_path = tmp_path / "course_registry.json"
    _write_registry(
        registry_path,
        {
            "categories": {
                "71998": {
                    "system_b_path": "71998",
                    "materials": [
                        {
                            "material_key": "courses_71998_1",
                            "artifact_path": "71998/shared",
                        },
                        {
                            "material_key": "courses_71998_2",
                            "artifact_path": "71998/shared",
                        },
                    ],
                }
            }
        },
    )

    with pytest.raises(CourseRegistryError, match="artifact_path"):
        CourseRegistry.load(registry_path)


def test_registry_rejects_paths_escaping_storage_roots(tmp_path: Path) -> None:
    """artifact_path 与 system_b_path 必须是安全相对路径。"""

    registry_path = tmp_path / "course_registry.json"
    _write_registry(
        registry_path,
        {
            "categories": {
                "71998": {
                    "system_b_path": "../system_b_escape",
                    "materials": [
                        {
                            "material_key": "courses_71998_1",
                            "artifact_path": "../escape",
                        }
                    ],
                }
            }
        },
    )

    with pytest.raises(CourseRegistryError, match="path"):
        CourseRegistry.load(registry_path)


def test_registry_accepts_explicit_debug_artifact_registration(tmp_path: Path) -> None:
    """debug artifact 可以显式登记到独立调试作用域。"""

    registry_path = tmp_path / "course_registry.json"
    _write_registry(
        registry_path,
        {
            "categories": {
                "debug-signal-test": {
                    "name": "信号调试样例",
                    "system_b_path": "debug/signal-test",
                    "materials": [
                        {
                            "material_key": "debug_signal_test_001",
                            "artifact_path": "debug/signal-test/run_001",
                        }
                    ],
                }
            }
        },
    )

    registry = CourseRegistry.load(registry_path)

    material = registry.resolve_material("debug_signal_test_001")
    assert material.scope == CourseScope(
        course_category="debug-signal-test",
        course_category_name="信号调试样例",
        profile_scope_id="course_category:debug-signal-test",
    )
    assert material.artifact_path == "debug/signal-test/run_001"
    assert material.system_b_path == "debug/signal-test"


def test_registry_distinguishes_system_b_course_and_material_paths(tmp_path: Path) -> None:
    """System B 课程级路径与材料级路径应来自同一份材料登记但语义分离。"""

    registry_path = tmp_path / "course_registry.json"
    _write_registry(
        registry_path,
        {
            "categories": {
                "71998": {
                    "name": "信号与系统",
                    "system_b_path": "71998",
                    "materials": [
                        {
                            "material_key": "courses_71998_524638",
                            "artifact_path": "71998/courses_71998_524638",
                        }
                    ],
                }
            }
        },
    )

    registry = CourseRegistry.load(registry_path)

    assert (
        registry.resolve_system_b_path_for_scope("course_category:71998")
        == "71998"
    )
    assert registry.resolve_system_b_path_for_material("courses_71998_524638") == "71998"
    assert (
        registry.resolve_system_b_material_path("courses_71998_524638")
        == "71998/courses_71998_524638"
    )

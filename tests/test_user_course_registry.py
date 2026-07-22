"""用户级课程注册表测试模块。

作用：
    验证新用户可以从缺失或显式空注册表开始，同时不放宽项目级注册表校验。

调用场景：
    用户课程内容服务加载、查询或首次同步课程前运行。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from study_content_opt.course_registry import (
    CourseRegistry,
    CourseRegistryError,
    load_user_course_registry,
)


def test_user_registry_loader_accepts_missing_and_explicit_empty_registry(
    tmp_path: Path,
) -> None:
    """用户级 loader 应把缺失文件和空 categories 解释为尚未同步课程。"""

    registry_path = tmp_path / "course_registry.json"

    missing_registry = load_user_course_registry(registry_path)
    registry_path.write_text(json.dumps({"categories": {}}), encoding="utf-8")
    explicit_empty_registry = load_user_course_registry(registry_path)

    assert missing_registry.iter_materials() == []
    assert explicit_empty_registry.iter_materials() == []


def test_user_registry_loader_rejects_damage_without_relaxing_strict_loader(
    tmp_path: Path,
) -> None:
    """损坏的用户 registry 必须报错，严格 loader 仍拒绝显式空 registry。"""

    registry_path = tmp_path / "course_registry.json"
    registry_path.write_text("not-json", encoding="utf-8")

    with pytest.raises(CourseRegistryError, match="valid JSON"):
        load_user_course_registry(registry_path)

    registry_path.write_text(json.dumps({"categories": {}}), encoding="utf-8")
    with pytest.raises(CourseRegistryError, match="non-empty categories"):
        CourseRegistry.load(registry_path)

"""System B 课程作用域迁移测试模块。

作用：
    验证历史 artifacts 与 System B 文件存储可从材料指纹作用域迁移到课程分类作用域。

调用场景：
    修改课程注册表、画像存储格式或迁移脚本时运行。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from study_content_opt.system_b.course_scope_migration import migrate_system_b_course_scope


def _write_json(path: Path, payload: object) -> None:
    """写入格式化 JSON 测试文件。"""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    """写入 JSONL 测试文件。"""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )


def _build_project(tmp_path: Path) -> tuple[Path, Path]:
    """构造带 registry、artifact 和旧 System B 数据的测试项目。"""

    registry = {
        "categories": {
            "sample": {
                "name": "测试样例",
                "system_b_path": "sample",
                "materials": [
                    {
                        "material_key": "sample_course",
                        "artifact_path": "sample/sample_course",
                    }
                ],
            }
        }
    }
    _write_json(tmp_path / "courses" / "course_registry.json", registry)
    artifacts_dir = tmp_path / "artifacts"
    _write_json(
        artifacts_dir / "sample_course" / "learning_material.json",
        {"material_id": "material_test", "title": "旧材料"},
    )
    data_dir = artifacts_dir / "system_b"
    _write_json(
        data_dir / "profiles.json",
        {
            "sample_course::abc123": {
                "profile_id": "profile_1",
                "material_key": "sample_course",
                "material_id": "material_test",
                "material_fingerprint": "abc123",
                "summary": "旧画像",
                "evidence_question_ids": ["q1"],
                "updated_at": "2026-01-01T00:00:00+00:00",
            }
        },
    )
    _write_jsonl(
        data_dir / "questions.jsonl",
        [
            {
                "question_id": "q1",
                "material_key": "sample_course",
                "material_id": "material_test",
                "material_fingerprint": "abc123",
                "question_text": "什么是自由度？",
                "anchor": {"anchor_type": "material"},
                "context_snapshot": {
                    "material_key": "sample_course",
                    "material_id": "material_test",
                    "material_fingerprint": "abc123",
                    "title": "旧材料",
                },
            }
        ],
    )
    _write_jsonl(
        data_dir / "analyses.jsonl",
        [
            {
                "analysis_id": "a1",
                "question_id": "q1",
                "material_key": "sample_course",
                "material_id": "material_test",
                "material_fingerprint": "abc123",
                "status": "completed",
                "summary": "旧分析",
            }
        ],
    )
    _write_jsonl(
        data_dir / "conversations.jsonl",
        [
            {
                "conversation_id": "c1",
                "material_key": "sample_course",
                "material_id": "material_test",
                "material_fingerprint": "abc123",
                "anchor": {"anchor_type": "material"},
                "message_count": 0,
            }
        ],
    )
    _write_jsonl(
        data_dir / "conversation_messages.jsonl",
        [
            {
                "message_id": "m1",
                "conversation_id": "c1",
                "question_id": "q1",
                "role": "user",
                "message_order": 1,
                "content": "什么是自由度？",
            }
        ],
    )
    return artifacts_dir, data_dir


def test_migration_dry_run_does_not_write_files(tmp_path: Path) -> None:
    """dry-run 应只报告修改计划，不写入文件。"""

    artifacts_dir, data_dir = _build_project(tmp_path)

    result = migrate_system_b_course_scope(
        project_root=tmp_path,
        artifacts_dir=artifacts_dir,
        data_dir=data_dir,
        dry_run=True,
    )

    material = json.loads(
        (artifacts_dir / "sample_course" / "learning_material.json").read_text(encoding="utf-8")
    )
    assert "course_scope" not in material
    assert not (artifacts_dir / "sample" / "sample_course" / "learning_material.json").exists()
    assert result.planned_writes


def test_migration_writes_course_scope_and_removes_material_fingerprint(
    tmp_path: Path,
) -> None:
    """迁移应写入 profile_scope_id 并移除 System B 记录里的 material_fingerprint。"""

    artifacts_dir, data_dir = _build_project(tmp_path)

    migrate_system_b_course_scope(
        project_root=tmp_path,
        artifacts_dir=artifacts_dir,
        data_dir=data_dir,
    )

    target_material_path = artifacts_dir / "sample" / "sample_course" / "learning_material.json"
    material = json.loads(target_material_path.read_text(encoding="utf-8"))
    assert material["course_scope"]["profile_scope_id"] == "course_category:sample"

    partition_dir = data_dir / "sample"
    profiles = json.loads((partition_dir / "profiles.json").read_text(encoding="utf-8"))
    assert list(profiles) == ["course_category:sample"]
    assert profiles["course_category:sample"]["course_category"] == "sample"
    assert "material_fingerprint" not in profiles["course_category:sample"]

    question = json.loads((partition_dir / "questions.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert question["profile_scope_id"] == "course_category:sample"
    assert "material_fingerprint" not in question
    assert question["context_snapshot"]["profile_scope_id"] == "course_category:sample"
    assert "material_fingerprint" not in question["context_snapshot"]

    analysis = json.loads((partition_dir / "analyses.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert analysis["profile_scope_id"] == "course_category:sample"
    assert "material_fingerprint" not in analysis

    conversation = json.loads(
        (partition_dir / "conversations.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    assert conversation["profile_scope_id"] == "course_category:sample"
    assert "material_fingerprint" not in conversation
    message = json.loads(
        (partition_dir / "conversation_messages.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    assert message["conversation_id"] == "c1"


def test_migration_merges_profiles_in_same_course_category(tmp_path: Path) -> None:
    """同一课程分类下的多个旧画像应合并成一个 profile_scope_id 画像。"""

    artifacts_dir, data_dir = _build_project(tmp_path)
    _write_json(
        tmp_path / "courses" / "course_registry.json",
        {
            "categories": {
                "sample": {
                    "name": "测试样例",
                    "system_b_path": "sample",
                    "materials": [
                        {
                            "material_key": "sample_course",
                            "artifact_path": "sample/sample_course",
                        },
                        {
                            "material_key": "sample_course_next",
                            "artifact_path": "sample/sample_course_next",
                        },
                    ],
                }
            }
        },
    )
    _write_json(
        artifacts_dir / "sample_course_next" / "learning_material.json",
        {"material_id": "material_test_next", "title": "后续材料"},
    )
    _write_json(
        data_dir / "profiles.json",
        {
            "sample_course::abc123": {
                "profile_id": "profile_1",
                "material_key": "sample_course",
                "material_fingerprint": "abc123",
                "summary": "旧画像一",
                "evidence_question_ids": ["q1", "q2"],
                "updated_at": "2026-01-01T00:00:00+00:00",
            },
            "sample_course_next::def456": {
                "profile_id": "profile_2",
                "material_key": "sample_course_next",
                "material_fingerprint": "def456",
                "summary": "旧画像二",
                "evidence_question_ids": ["q2", "q3"],
                "updated_at": "2026-01-02T00:00:00+00:00",
            },
        },
    )

    migrate_system_b_course_scope(
        project_root=tmp_path,
        artifacts_dir=artifacts_dir,
        data_dir=data_dir,
    )

    profiles = json.loads((data_dir / "sample" / "profiles.json").read_text(encoding="utf-8"))
    assert list(profiles) == ["course_category:sample"]
    assert profiles["course_category:sample"]["summary"] == "旧画像一\n\n旧画像二"
    assert profiles["course_category:sample"]["evidence_question_ids"] == ["q1", "q2", "q3"]


def test_migration_rejects_unregistered_material(tmp_path: Path) -> None:
    """遇到未登记材料时迁移应失败，而不是按名称推断。"""

    artifacts_dir, data_dir = _build_project(tmp_path)
    _write_json(
        artifacts_dir / "unknown_course" / "learning_material.json",
        {"material_id": "material_test", "title": "未登记"},
    )

    with pytest.raises(ValueError, match="unknown_course"):
        migrate_system_b_course_scope(
            project_root=tmp_path,
            artifacts_dir=artifacts_dir,
            data_dir=data_dir,
        )


def test_migration_skips_unregistered_debug_artifact(tmp_path: Path) -> None:
    """未登记 debug artifact 应默认跳过，不阻塞正式迁移。"""

    artifacts_dir, data_dir = _build_project(tmp_path)
    _write_json(
        artifacts_dir / "debug" / "probe" / "learning_material.json",
        {"material_id": "debug_material", "title": "调试材料"},
    )

    migrate_system_b_course_scope(
        project_root=tmp_path,
        artifacts_dir=artifacts_dir,
        data_dir=data_dir,
    )

    debug_material = json.loads(
        (artifacts_dir / "debug" / "probe" / "learning_material.json").read_text(
            encoding="utf-8"
        )
    )
    assert "course_scope" not in debug_material

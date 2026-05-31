"""System B 课程作用域迁移模块。

作用：
    将历史材料指纹作用域的 artifacts 与 System B 文件存储迁移到课程分类作用域。

调用场景：
    本地开发者运行迁移脚本时调用，也供测试直接验证迁移行为。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from study_content_opt.course_registry import (
    CourseMaterialRegistration,
    CourseRegistry,
    CourseScope,
)


@dataclass
class CourseScopeMigrationResult:
    """课程作用域迁移结果。

    作用：
        汇总 dry-run 或实际迁移期间计划写入的文件，便于命令行展示和测试断言。
    """

    planned_writes: list[Path] = field(default_factory=list)
    skipped_debug_artifacts: list[Path] = field(default_factory=list)


def migrate_system_b_course_scope(
    *,
    project_root: Path,
    artifacts_dir: Path,
    data_dir: Path,
    dry_run: bool = False,
) -> CourseScopeMigrationResult:
    """迁移 artifacts 与 System B 文件存储到课程分类作用域。

    关键输入输出：
        输入为项目根目录、artifacts 根目录、System B 数据目录和 dry-run 标记；
        输出为计划写入的文件列表。非 dry-run 时会实际改写文件。

    调用场景：
        `scripts/migrate_system_b_course_scope.py` 和迁移测试调用。
    """

    project_root = project_root.resolve()
    artifacts_dir = artifacts_dir.resolve()
    data_dir = data_dir.resolve()
    registry = CourseRegistry.load(project_root / "courses" / "course_registry.json")
    result = CourseScopeMigrationResult()
    unregistered = _collect_unregistered_material_keys(
        registry=registry,
        artifacts_dir=artifacts_dir,
        data_dir=data_dir,
    )
    if unregistered:
        raise ValueError(
            "Unregistered material_key(s) found during migration: "
            + ", ".join(unregistered)
        )

    _migrate_learning_materials(
        registry=registry,
        artifacts_dir=artifacts_dir,
        result=result,
        dry_run=dry_run,
    )
    _migrate_profiles(
        registry=registry,
        profiles_path=data_dir / "profiles.json",
        result=result,
        dry_run=dry_run,
    )
    for filename in ("questions.jsonl", "analyses.jsonl", "conversations.jsonl"):
        _migrate_jsonl_records(
            registry=registry,
            path=data_dir / filename,
            result=result,
            dry_run=dry_run,
        )
    _migrate_conversation_messages(
        registry=registry,
        data_dir=data_dir,
        result=result,
        dry_run=dry_run,
    )
    return result


def _collect_unregistered_material_keys(
    *,
    registry: CourseRegistry,
    artifacts_dir: Path,
    data_dir: Path,
) -> list[str]:
    """汇总迁移输入里所有未登记的 material_key，避免只报第一个错误。"""

    material_keys: set[str] = set()
    for material_path in artifacts_dir.rglob("learning_material.json"):
        material_key = material_path.parent.relative_to(artifacts_dir).as_posix()
        if _is_debug_artifact_key(material_key):
            try:
                registry.resolve_material(material_key)
            except ValueError:
                continue
        material_keys.add(material_key)
    profiles_path = data_dir / "profiles.json"
    if profiles_path.exists():
        for legacy_key, raw_profile in _read_json_object(profiles_path).items():
            if isinstance(raw_profile, dict):
                material_key = _material_key_from_profile(legacy_key, raw_profile)
                if material_key:
                    material_keys.add(material_key)
    for filename in ("questions.jsonl", "analyses.jsonl", "conversations.jsonl"):
        path = data_dir / filename
        if not path.exists():
            continue
        for record in _read_jsonl(path):
            material_key = str(record.get("material_key") or "").strip()
            if material_key:
                material_keys.add(material_key)

    unregistered: list[str] = []
    for material_key in sorted(material_keys):
        if material_key.startswith("course_category:"):
            continue
        try:
            registry.resolve(material_key)
        except ValueError:
            unregistered.append(material_key)
    return unregistered


def _migrate_learning_materials(
    *,
    registry: CourseRegistry,
    artifacts_dir: Path,
    result: CourseScopeMigrationResult,
    dry_run: bool,
) -> None:
    """为历史 learning_material.json 写入 course_scope。"""

    for registration in registry.iter_materials():
        material_path = _find_source_material_path(
            artifacts_dir=artifacts_dir,
            registration=registration,
        )
        if material_path is None:
            continue
        scope = registration.scope
        payload = _read_json_object(material_path)
        if payload.get("course_scope") == scope.model_dump(mode="json"):
            target_path = _target_material_path(
                artifacts_dir=artifacts_dir,
                registration=registration,
            )
            if material_path == target_path:
                continue
        payload["course_scope"] = scope.model_dump(mode="json")
        target_path = _target_material_path(
            artifacts_dir=artifacts_dir,
            registration=registration,
        )
        result.planned_writes.append(target_path)
        if not dry_run:
            _write_json(target_path, payload)
    for material_path in sorted(artifacts_dir.rglob("learning_material.json")):
        material_key = material_path.parent.relative_to(artifacts_dir).as_posix()
        if _is_debug_artifact_key(material_key):
            try:
                registry.resolve_material(material_key)
            except ValueError:
                result.skipped_debug_artifacts.append(material_path.parent)


def _migrate_profiles(
    *,
    registry: CourseRegistry,
    profiles_path: Path,
    result: CourseScopeMigrationResult,
    dry_run: bool,
) -> None:
    """迁移 profiles.json 到 profile_scope_id key。"""

    if not profiles_path.exists():
        return
    raw_profiles = _read_json_object(profiles_path)
    migrated_by_path: dict[Path, dict[str, dict[str, Any]]] = {}
    for legacy_key, raw_profile in raw_profiles.items():
        if not isinstance(raw_profile, dict):
            continue
        registration = _registration_from_profile(registry, legacy_key, raw_profile)
        scope = registration.scope
        target_path = _system_b_file_path(
            data_dir=profiles_path.parent,
            registration=registration,
            filename="profiles.json",
        )
        migrated = migrated_by_path.setdefault(target_path, {})
        existing = migrated.get(scope.profile_scope_id)
        profile = _migrate_profile_payload(raw_profile, scope)
        if existing is None:
            migrated[scope.profile_scope_id] = profile
            continue
        existing["summary"] = "\n\n".join(
            item for item in [str(existing.get("summary") or ""), profile["summary"]] if item
        )
        existing["evidence_question_ids"] = _unique_strings(
            [
                *existing.get("evidence_question_ids", []),
                *profile.get("evidence_question_ids", []),
            ]
        )
    for target_path, migrated in migrated_by_path.items():
        result.planned_writes.append(target_path)
        if not dry_run:
            _write_json(target_path, migrated)


def _migrate_jsonl_records(
    *,
    registry: CourseRegistry,
    path: Path,
    result: CourseScopeMigrationResult,
    dry_run: bool,
) -> None:
    """迁移 JSONL 记录并移除 material_fingerprint。"""

    if not path.exists():
        return
    migrated_by_path: dict[Path, list[dict[str, Any]]] = {}
    for record in _read_jsonl(path):
        material_key = str(record.get("material_key") or "").strip()
        registration = registry.resolve_material(material_key)
        scope = registration.scope
        record["profile_scope_id"] = scope.profile_scope_id
        record.pop("material_fingerprint", None)
        snapshot = record.get("context_snapshot")
        if isinstance(snapshot, dict):
            snapshot["profile_scope_id"] = scope.profile_scope_id
            snapshot.pop("material_fingerprint", None)
        target_path = _system_b_file_path(
            data_dir=path.parent,
            registration=registration,
            filename=path.name,
        )
        migrated_by_path.setdefault(target_path, []).append(record)
    for target_path, migrated in migrated_by_path.items():
        result.planned_writes.append(target_path)
        if not dry_run:
            _write_jsonl(target_path, migrated)


def _migrate_conversation_messages(
    *,
    registry: CourseRegistry,
    data_dir: Path,
    result: CourseScopeMigrationResult,
    dry_run: bool,
) -> None:
    """根据 conversations 归属迁移 conversation messages。"""

    path = data_dir / "conversation_messages.jsonl"
    if not path.exists():
        return
    conversation_partitions: dict[str, CourseMaterialRegistration] = {}
    conversations_path = data_dir / "conversations.jsonl"
    if conversations_path.exists():
        for record in _read_jsonl(conversations_path):
            conversation_id = str(record.get("conversation_id") or "").strip()
            material_key = str(record.get("material_key") or "").strip()
            if conversation_id and material_key:
                conversation_partitions[conversation_id] = registry.resolve_material(material_key)
    migrated_by_path: dict[Path, list[dict[str, Any]]] = {}
    unresolved: list[str] = []
    for record in _read_jsonl(path):
        conversation_id = str(record.get("conversation_id") or "").strip()
        registration = conversation_partitions.get(conversation_id)
        if registration is None:
            unresolved.append(conversation_id or "<blank>")
            continue
        target_path = _system_b_file_path(
            data_dir=data_dir,
            registration=registration,
            filename=path.name,
        )
        migrated_by_path.setdefault(target_path, []).append(record)
    if unresolved:
        raise ValueError(
            "Cannot resolve conversation message partition(s): " + ", ".join(unresolved)
        )
    for target_path, migrated in migrated_by_path.items():
        result.planned_writes.append(target_path)
        if not dry_run:
            _write_jsonl(target_path, migrated)


def _migrate_profile_payload(raw_profile: dict[str, Any], scope: CourseScope) -> dict[str, Any]:
    """把单个旧画像 payload 转成新画像 payload。"""

    return {
        "profile_id": raw_profile.get("profile_id"),
        "profile_scope_id": scope.profile_scope_id,
        "course_category": scope.course_category,
        "summary": str(raw_profile.get("summary") or "").strip(),
        "evidence_question_ids": _unique_strings(raw_profile.get("evidence_question_ids", [])),
        "updated_at": raw_profile.get("updated_at"),
    }


def _scope_from_profile(
    registry: CourseRegistry,
    legacy_key: str,
    raw_profile: dict[str, Any],
) -> CourseScope:
    """从旧画像或已迁移画像中解析课程作用域。"""

    profile_scope_id = str(raw_profile.get("profile_scope_id") or legacy_key).strip()
    if profile_scope_id.startswith("course_category:"):
        course_category = str(
            raw_profile.get("course_category") or profile_scope_id.split(":", 1)[1]
        ).strip()
        return CourseScope.from_category(course_category)
    material_key = _material_key_from_profile(legacy_key, raw_profile)
    return registry.resolve(material_key)


def _registration_from_profile(
    registry: CourseRegistry,
    legacy_key: str,
    raw_profile: dict[str, Any],
) -> CourseMaterialRegistration:
    """从画像 payload 或旧 key 解析材料注册信息。"""

    profile_scope_id = str(raw_profile.get("profile_scope_id") or legacy_key).strip()
    if profile_scope_id.startswith("course_category:"):
        system_b_path = registry.resolve_system_b_path_for_scope(profile_scope_id)
        for registration in registry.iter_materials():
            if registration.system_b_path == system_b_path:
                return registration
    material_key = _material_key_from_profile(legacy_key, raw_profile)
    return registry.resolve_material(material_key)


def _material_key_from_profile(legacy_key: str, raw_profile: dict[str, Any]) -> str:
    """从旧画像 key 或 payload 中提取 material_key。"""

    material_key = str(raw_profile.get("material_key") or "").strip()
    if material_key:
        return material_key
    return legacy_key.split("::", 1)[0]


def _unique_strings(values: object) -> list[str]:
    """保留顺序地去重字符串列表。"""

    if not isinstance(values, list):
        return []
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = str(value).strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result


def _read_json_object(path: Path) -> dict[str, Any]:
    """读取 JSON 对象文件。"""

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return payload


def _write_json(path: Path, payload: object) -> None:
    """写入格式化 JSON。"""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    """读取 JSONL 对象列表。"""

    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        payload = json.loads(line)
        if not isinstance(payload, dict):
            raise ValueError(f"Expected JSONL object row: {path}")
        rows.append(payload)
    return rows


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    """写入 JSONL 对象列表。"""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )


def _target_material_path(
    *,
    artifacts_dir: Path,
    registration: CourseMaterialRegistration,
) -> Path:
    """计算迁移后的 learning_material.json 目标路径。"""

    return artifacts_dir / registration.artifact_path / "learning_material.json"


def _find_source_material_path(
    *,
    artifacts_dir: Path,
    registration: CourseMaterialRegistration,
) -> Path | None:
    """查找某个登记材料的历史或目标 artifact 文件。"""

    candidates = [
        _target_material_path(artifacts_dir=artifacts_dir, registration=registration),
        artifacts_dir / registration.material_key / "learning_material.json",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _system_b_file_path(
    *,
    data_dir: Path,
    registration: CourseMaterialRegistration,
    filename: str,
) -> Path:
    """计算 System B 课程分片文件路径。"""

    return data_dir / registration.system_b_path / filename


def _is_debug_artifact_key(material_key: str) -> bool:
    """判断 artifact 相对路径是否位于 debug 隔离区。"""

    return material_key == "debug" or material_key.startswith("debug/")

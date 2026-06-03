"""共享 line patch 编辑服务模块。

作用：
    提供 line snapshot 构建、patch 批次应用、latest projection 重建与缓存，
    供 System A 和 System B 共享同一套行级编辑底座。

调用场景：
    System A 的 PPT 行级插入适配器和 System B 的局部文本修改适配器都会调用这里的服务。
"""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
from typing import Any

from study_content_opt.material_editing.line_snapshot import (
    build_line_snapshots,
    fingerprint_text,
    render_lines,
    split_lines_preserving_empty,
)
from study_content_opt.material_editing.models import (
    LinePatchBatch,
    LinePatchMatch,
    LinePatchPayload,
    LinePatchRecord,
    LinePatchRequest,
    MaterialLineProjection,
    ProjectedSection,
)


class MaterialLinePatchError(RuntimeError):
    """line patch 服务基础错误。"""


class MaterialLinePatchConflictError(MaterialLinePatchError):
    """line patch 冲突错误。"""


@dataclass(frozen=True)
class _SectionWorkingState:
    """单个 section 的工作区状态。

    作用：
        在 patch 批次执行期间保存 section 的当前文本和 line snapshot。

    调用场景：
        `MaterialLinePatchService` 在应用 batch 时使用该内部结构维护 working projection。
    """

    period_id: str
    section_id: str
    order: int
    lines: list[str]
    applied_patch_ids: list[str]


class MaterialLinePatchService:
    """共享材料 line patch 服务。

    作用：
        构建 line snapshot、应用 patch batch、维护 latest projection 缓存，
        并在重启或重新加载后从 patch log 重建当前投影。

    核心字段含义：
        `_latest_projection_cache` 使用 material fingerprint 作为缓存键，
        仅保留最新版本的投影结果。

    调用场景：
        System A / System B 的 patch adapter 或测试代码都可直接复用该服务。
    """

    def __init__(self) -> None:
        """初始化空缓存。"""

        self._latest_projection_cache: dict[str, MaterialLineProjection] = {}
        self._latest_projection_key_cache: dict[str, str] = {}

    def build_section_line_snapshots(
        self,
        *,
        period_id: str,
        section_id: str,
        content: str,
    ) -> list:
        """为单个 section 构建 line snapshot。

        作用：
            把 section 的 Markdown 文本切成物理行快照。

        关键输入输出：
            输入为 `ComposedSection`；输出为该 section 的 line snapshot 列表。

        调用场景：
            构建最新投影或校验 patch target 时使用。
        """

        return build_line_snapshots(period_id=period_id, section_id=section_id, content=content)

    def build_latest_projection(self, material: Any) -> MaterialLineProjection:
        """基于学习材料和 patch log 构建最新投影。

        作用：
            从源 section 内容和已持久化 patch batch 重建当前最新视图。

        关键输入输出：
            输入为 `LearningMaterial`；输出为重建后的 `MaterialLineProjection`。

        调用场景：
            加载学习材料、缓存未命中或进程重启后恢复工作区时使用。
        """

        fingerprint = self._build_material_fingerprint(material)
        cached_key = self._latest_projection_key_cache.get(material.material_id)
        cached_projection = self._latest_projection_cache.get(material.material_id)
        if cached_key == fingerprint and cached_projection is not None:
            return cached_projection

        projection = self.rebuild_latest_projection(material)
        self._latest_projection_key_cache[material.material_id] = fingerprint
        self._latest_projection_cache[material.material_id] = projection
        return projection

    def rebuild_latest_projection(self, material: Any) -> MaterialLineProjection:
        """从源内容和 patch log 重建最新投影。

        作用：
            按批次顺序回放全部 patch，得到确定性的最新 section 视图。

        关键输入输出：
            输入为 `LearningMaterial`；输出为当前可供下一轮编辑使用的投影视图。

        调用场景：
            重启恢复、缓存失效或导出最新阅读流前使用。
        """

        sections = [
            self._build_working_section(section)
            for section in material.sections
        ]
        if not material.line_patches:
            version = self._build_base_version(material)
            projection = self._build_projection(material.material_id, version, sections, [])
            self._latest_projection_key_cache[material.material_id] = (
                self._build_material_fingerprint(material)
            )
            self._latest_projection_cache[material.material_id] = projection
            return projection

        batches = self._group_patch_records_by_batch(material.line_patches)
        current_version = self._build_base_version(material)
        applied_batch_ids: list[str] = []
        for batch in batches:
            if batch.base_version != current_version:
                raise MaterialLinePatchConflictError(
                    f"Batch '{batch.batch_id}' expects base_version '{batch.base_version}', "
                    f"but current version is '{current_version}'."
                )
            sections = self._apply_patch_batch_to_working_sections(sections, batch)
            current_version = batch.result_version
            applied_batch_ids.append(batch.batch_id)

        projection = self._build_projection(
            material.material_id,
            current_version,
            sections,
            applied_batch_ids,
        )
        self._latest_projection_key_cache[material.material_id] = (
            self._build_material_fingerprint(material)
        )
        self._latest_projection_cache[material.material_id] = projection
        return projection

    def build_patch_batch(
        self,
        *,
        material: Any,
        requests: list[LinePatchRequest],
        base_version: str | None = None,
        batch_id: str | None = None,
        batch_sequence: int = 0,
    ) -> LinePatchBatch:
        """把 patch 请求包装成带版本和顺序信息的批次。

        作用：
            统一生成 patch_id、batch_id、result_version 和记录顺序，供持久化和回放使用。

        关键输入输出：
            输入为学习材料、patch 请求和可选版本；输出为完整批次对象。

        调用场景：
            System A / System B 适配器在送入服务应用前使用。
        """

        projection = self.build_latest_projection(material)
        current_base_version = base_version or projection.version
        if current_base_version != projection.version:
            raise MaterialLinePatchConflictError(
                f"Patch batch base_version '{current_base_version}' does not match "
                f"latest projection '{projection.version}'."
            )

        normalized_batch_id = batch_id or self._build_batch_id(current_base_version, requests)
        result_version = self._build_result_version(
            current_base_version,
            normalized_batch_id,
            requests,
        )
        records: list[LinePatchRecord] = []
        for patch_sequence, request in enumerate(requests, start=1):
            records.append(
                LinePatchRecord(
                    patch_id=f"{normalized_batch_id}_{patch_sequence:04d}",
                    batch_id=normalized_batch_id,
                    batch_sequence=batch_sequence,
                    patch_sequence=patch_sequence,
                    base_version=current_base_version,
                    result_version=result_version,
                    op=request.op,
                    target=request.target,
                    match=request.match,
                    payload=request.payload,
                )
            )
        return LinePatchBatch(
            batch_id=normalized_batch_id,
            base_version=current_base_version,
            result_version=result_version,
            patches=records,
            batch_sequence=batch_sequence,
        )

    def apply_patch_batch(
        self,
        material: Any,
        batch: LinePatchBatch,
    ) -> tuple[Any, MaterialLineProjection]:
        """应用一个 patch 批次并返回更新后的学习材料和投影。

        作用：
            在 working projection 上原子性应用整批 patch，成功后再持久化。

        关键输入输出：
            输入为学习材料和批次；输出为带有新增 patch log 的学习材料和新投影。

        调用场景：
            PPT 插入和文本局部修改适配器在完成批次规划后调用。
        """

        projection = self.build_latest_projection(material)
        if batch.base_version != projection.version:
            raise MaterialLinePatchConflictError(
                f"Patch batch expects base_version '{batch.base_version}', "
                f"but latest projection is '{projection.version}'."
            )

        working_sections = self._clone_working_sections(projection.sections)
        applied_batch = self._apply_patch_batch_to_working_sections(working_sections, batch)
        new_projection = self._build_projection(
            material.material_id,
            batch.result_version,
            applied_batch,
            projection.applied_batch_ids + [batch.batch_id],
        )
        updated_material = self._copy_material_with_line_patches(material, batch.patches)
        fingerprint = self._build_material_fingerprint(updated_material)
        self._latest_projection_key_cache[updated_material.material_id] = fingerprint
        self._latest_projection_cache[updated_material.material_id] = new_projection
        return updated_material, new_projection

    def _build_working_section(self, section: Any) -> _SectionWorkingState:
        """把 section 转为可编辑工作区状态。"""

        return _SectionWorkingState(
            period_id=section.period_id or "",
            section_id=section.section_id,
            order=section.order,
            lines=split_lines_preserving_empty(section.content),
            applied_patch_ids=[],
        )

    def _clone_working_sections(
        self,
        sections: list[ProjectedSection],
    ) -> list[_SectionWorkingState]:
        """把 projection 中的 section 克隆为工作区状态。"""

        return [
            _SectionWorkingState(
                period_id=section.period_id,
                section_id=section.section_id,
                order=section.order,
                lines=split_lines_preserving_empty(section.content),
                applied_patch_ids=list(section.applied_patch_ids),
            )
            for section in sections
        ]

    def _build_projection(
        self,
        material_id: str,
        version: str,
        sections: list[_SectionWorkingState],
        applied_batch_ids: list[str],
    ) -> MaterialLineProjection:
        """把工作区状态转回最新投影。"""

        projected_sections: list[ProjectedSection] = []
        for section in sections:
            content = render_lines(section.lines)
            projected_sections.append(
                ProjectedSection(
                    period_id=section.period_id,
                    section_id=section.section_id,
                    order=section.order,
                    content=content,
                    line_snapshots=build_line_snapshots(
                        period_id=section.period_id,
                        section_id=section.section_id,
                        content=content,
                    ),
                    applied_patch_ids=list(section.applied_patch_ids),
                )
            )
        return MaterialLineProjection(
            material_id=material_id,
            version=version,
            sections=projected_sections,
            applied_batch_ids=applied_batch_ids,
            source_fingerprint="",
        )

    def _apply_patch_batch_to_working_sections(
        self,
        sections: list[_SectionWorkingState],
        batch: LinePatchBatch,
    ) -> list[_SectionWorkingState]:
        """把一批 patch 顺序应用到工作区 section。"""

        working = self._clone_section_states(sections)
        section_lookup = {section.section_id: section for section in working}
        for record in sorted(batch.patches, key=lambda item: item.patch_sequence):
            section = section_lookup.get(record.target.section_id)
            if section is None:
                raise MaterialLinePatchConflictError(
                    f"Unknown section '{record.target.section_id}' in patch '{record.patch_id}'."
                )
            if record.target.period_id != section.period_id:
                raise MaterialLinePatchConflictError(
                    f"Patch '{record.patch_id}' targets period '{record.target.period_id}', "
                    f"but section '{record.target.section_id}' belongs to "
                    f"period '{section.period_id}'."
                )
            self._apply_single_patch(section, record)
        return working

    def _apply_single_patch(
        self,
        section: _SectionWorkingState,
        record: LinePatchRecord,
    ) -> None:
        """在一个 section 的工作区上应用单个 patch。"""

        start_idx = record.target.start_line - 1
        end_idx = record.target.end_line - 1
        if start_idx >= len(section.lines) or end_idx >= len(section.lines):
            raise MaterialLinePatchConflictError(
                f"Patch '{record.patch_id}' targets lines outside section "
                f"'{record.target.section_id}'."
            )

        current_range = section.lines[start_idx : end_idx + 1]
        self._assert_match(record.match, current_range, record)
        inserted_lines = self._payload_lines(record.payload)

        if record.op == "insert_before":
            if record.target.start_line != record.target.end_line:
                raise MaterialLinePatchConflictError(
                    f"Insert patch '{record.patch_id}' must target a single line."
                )
            section.lines[start_idx:start_idx] = inserted_lines
        elif record.op == "insert_after":
            if record.target.start_line != record.target.end_line:
                raise MaterialLinePatchConflictError(
                    f"Insert patch '{record.patch_id}' must target a single line."
                )
            section.lines[end_idx + 1 : end_idx + 1] = inserted_lines
        elif record.op == "replace_line":
            if record.target.start_line != record.target.end_line:
                raise MaterialLinePatchConflictError(
                    f"replace_line patch '{record.patch_id}' must target one line."
                )
            section.lines[start_idx : end_idx + 1] = inserted_lines
        elif record.op == "replace_range":
            section.lines[start_idx : end_idx + 1] = inserted_lines
        elif record.op == "delete_range":
            section.lines[start_idx : end_idx + 1] = []
        else:
            raise MaterialLinePatchConflictError(f"Unsupported patch operation '{record.op}'.")

        section.applied_patch_ids.append(record.patch_id)

    def _assert_match(
        self,
        match: LinePatchMatch,
        current_range: list[str],
        record: LinePatchRecord,
    ) -> None:
        """校验 patch 目标是否仍然匹配预期内容。"""

        current_text = render_lines(current_range)
        if match.text is not None and current_text != match.text:
            raise MaterialLinePatchConflictError(
                f"Patch '{record.patch_id}' text mismatch in section '{record.target.section_id}'."
            )
        if match.content_hash is not None and fingerprint_text(current_text) != match.content_hash:
            raise MaterialLinePatchConflictError(
                f"Patch '{record.patch_id}' hash mismatch in section '{record.target.section_id}'."
            )

    def _payload_lines(self, payload: LinePatchPayload) -> list[str]:
        """把 payload 转换为需要插入或替换的物理行。"""

        if payload.kind == "delete":
            return []
        if payload.content is None:
            return [""]
        return split_lines_preserving_empty(payload.content)

    def _build_batch_id(
        self,
        base_version: str,
        requests: list[LinePatchRequest],
    ) -> str:
        """根据批次定义生成稳定的批次标识。"""

        payload = {
            "base_version": base_version,
            "requests": [request.model_dump(mode="json") for request in requests],
        }
        digest = sha256(
            json.dumps(
                payload,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        return f"batch_{digest[:12]}"

    def _build_result_version(
        self,
        base_version: str,
        batch_id: str,
        requests: list[LinePatchRequest],
    ) -> str:
        """根据批次内容和基线版本生成结果版本。"""

        payload = {
            "base_version": base_version,
            "batch_id": batch_id,
            "requests": [request.model_dump(mode="json") for request in requests],
        }
        digest = sha256(
            json.dumps(
                payload,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        return f"v_{digest[:16]}"

    def _build_base_version(self, material: Any) -> str:
        """根据材料源内容生成基础版本。"""

        payload = {
            "material_id": material.material_id,
            "sections": [
                {
                    "section_id": section.section_id,
                    "period_id": section.period_id,
                    "order": section.order,
                    "content": section.content,
                }
                for section in material.sections
            ],
        }
        digest = sha256(
            json.dumps(
                payload,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        return f"base_{digest[:16]}"

    def _build_material_fingerprint(self, material: Any) -> str:
        """计算用于 latest projection 缓存判断的材料指纹。"""

        payload = {
            "material_id": material.material_id,
            "sections": [
                {
                    "section_id": section.section_id,
                    "period_id": section.period_id,
                    "order": section.order,
                    "content": section.content,
                }
                for section in material.sections
            ],
            "line_patches": [
                self._dump_model(patch)
                for patch in getattr(material, "line_patches", [])
            ],
        }
        return sha256(
            json.dumps(
                payload,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()

    def _group_patch_records_by_batch(
        self,
        patches: list[LinePatchRecord],
    ) -> list[LinePatchBatch]:
        """把平铺的 patch 记录恢复成按 batch 排序的批次。"""

        grouped: dict[str, list[LinePatchRecord]] = {}
        for record in patches:
            grouped.setdefault(record.batch_id, []).append(record)

        batches: list[LinePatchBatch] = []
        for batch_id, records in grouped.items():
            ordered_records = sorted(records, key=lambda item: item.patch_sequence)
            batches.append(
                LinePatchBatch(
                    batch_id=batch_id,
                    base_version=ordered_records[0].base_version,
                    result_version=ordered_records[0].result_version,
                    patches=ordered_records,
                    batch_sequence=ordered_records[0].batch_sequence,
                )
            )
        return sorted(batches, key=lambda item: item.batch_sequence)

    def _copy_material_with_line_patches(
        self,
        material: Any,
        new_patches: list[LinePatchRecord],
    ) -> Any:
        """把 patch 记录追加到材料对象并返回新对象。"""

        existing_patches = list(getattr(material, "line_patches", []))
        update_payload = {"line_patches": existing_patches + new_patches}
        if hasattr(material, "model_copy"):
            return material.model_copy(update=update_payload)
        cloned = deepcopy(material)
        cloned.line_patches = update_payload["line_patches"]
        return cloned

    def _dump_model(self, value: Any) -> dict[str, Any]:
        """把 Pydantic 或普通对象转为可序列化字典。"""

        if hasattr(value, "model_dump"):
            return value.model_dump(mode="json")
        if isinstance(value, dict):
            return dict(value)
        raise TypeError(f"Unsupported value for serialization: {type(value)!r}")

    def _clone_section_states(
        self,
        sections: list[_SectionWorkingState],
    ) -> list[_SectionWorkingState]:
        """克隆工作区 section，避免批次应用污染原始 projection。"""

        return [
            _SectionWorkingState(
                period_id=section.period_id,
                section_id=section.section_id,
                order=section.order,
                lines=list(section.lines),
                applied_patch_ids=list(section.applied_patch_ids),
            )
            for section in sections
        ]

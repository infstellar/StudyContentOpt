"""System B 自动概念图 executor 模块。

作用：
    执行 `draw_concept_image` action：校验 effective latest projection 锚点、调用图片
    provider、写入材料级 generated_images，并把新增 Markdown line patch 追加到 overlay。

调用场景：
    System B material enrichment service 在 planner 输出预算裁剪后调用本模块。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from study_content_opt.config import AppSettings
from study_content_opt.material_editing import (
    LinePatchMatch,
    LinePatchPayload,
    LinePatchRequest,
    LinePatchTarget,
    MaterialLinePatchService,
    match_text_is_unique_in_target,
)
from study_content_opt.providers.image_generation import ImageGenerationProviderError
from study_content_opt.system_a.graphs.assembly.models import LearningMaterial
from study_content_opt.system_b.concept_image_planner import (
    DrawConceptImageAction,
    SystemBConceptImageEnrichmentPlan,
)
from study_content_opt.system_b.models import (
    DrawingExplanationPayload,
    SystemBGeneratedAsset,
    SystemBToolRun,
    SystemBValidationIssue,
)
from study_content_opt.system_b.storage import SystemBFileStorage

ConceptImageProvider = Callable[..., DrawingExplanationPayload]


@dataclass(frozen=True)
class ConceptImageExecutionResult:
    """自动概念图 executor 执行结果。

    作用：
        汇总本次新增 patch、跳过 action 和 diagnostics，供 CLI/service 生成日志。

    调用场景：
        `execute_draw_concept_image_actions()` 返回给上层 orchestration。
    """

    added_patch_ids: list[str]
    skipped_action_hashes: list[str]
    validation_issues: list[SystemBValidationIssue]


def execute_draw_concept_image_actions(
    *,
    material_key: str,
    effective_material: LearningMaterial,
    base_material_fingerprint: str,
    plan: SystemBConceptImageEnrichmentPlan,
    storage: SystemBFileStorage,
    project_root: Path,
    provider: ConceptImageProvider,
    settings: AppSettings | None,
) -> ConceptImageExecutionResult:
    """执行自动概念图 action 并追加写入 material overlay。

    作用：
        按 planner 顺序处理 action；同一 action hash 已成功时跳过；
        目标行和 match_text 不匹配时记录 diagnostics；成功时生成图片和 sysb line patch。

    关键输入输出：
        输入为 material_key、effective material、base fingerprint、plan、storage 和 provider；
        输出为新增 patch ids、跳过 action hashes 和 diagnostics。

    调用场景：
        System B concept image enrichment service 调用。
    """

    existing_overlay = storage.get_material_enrichment_overlay(material_key)
    successful_hashes = {
        tool_run.action_hash
        for tool_run in (existing_overlay.tool_runs if existing_overlay else [])
        if tool_run.status == "succeeded"
    }
    added_patch_ids: list[str] = []
    skipped_hashes: list[str] = []
    validation_issues: list[SystemBValidationIssue] = []
    patch_requests: list[LinePatchRequest] = []
    tool_runs: list[SystemBToolRun] = []
    generated_assets: list[SystemBGeneratedAsset] = []
    action_by_hash: dict[str, DrawConceptImageAction] = {}

    for action in plan.actions:
        action_hash = build_concept_image_action_hash(
            base_material_fingerprint=base_material_fingerprint,
            action=action,
            model_name=_expected_model_name(settings),
        )
        if action_hash in successful_hashes:
            skipped_hashes.append(action_hash)
            continue
        target_issue = _validate_action_target(
            material_key=material_key,
            material=effective_material,
            action=action,
            action_hash=action_hash,
        )
        if target_issue is not None:
            validation_issues.append(target_issue)
            continue
        prompt = _build_executor_prompt(action)
        output_stem = f"concept_{action_hash[:16]}"
        output_dir = storage.resolve_material_generated_images_dir(material_key)
        try:
            generated = provider(
                settings=settings,
                prompt=prompt,
                output_dir=output_dir,
                output_stem=output_stem,
                asset_url_builder=lambda path: _build_asset_url(path, project_root=project_root),
            )
        except ImageGenerationProviderError as error:
            validation_issues.append(
                SystemBValidationIssue(
                    code=error.error_code,
                    message=str(error),
                    material_key=material_key,
                    period_id=action.target.period_id,
                    section_id=action.target.section_id,
                    tool_name=action.tool_name,
                    action_hash=action_hash,
                )
            )
            continue
        asset = SystemBGeneratedAsset(
            action_hash=action_hash,
            period_id=action.target.period_id,
            section_id=action.target.section_id,
            relative_path=generated.artifact_path.relative_to(
                storage.data_dir
            ).as_posix(),
            image_url=generated.image_url,
            model_name=generated.model_name,
            prompt_hash=_hash_text(prompt),
        )
        generated_assets.append(asset)
        markdown = f"![{action.caption}]({generated.image_url})\n\n*{action.caption}*"
        patch_requests.append(
            LinePatchRequest(
                op=action.op,
                target=LinePatchTarget.model_validate(action.target.model_dump(mode="json")),
                match=LinePatchMatch(text=action.match_text),
                payload=LinePatchPayload(
                    kind="markdown",
                    content=markdown,
                    caption=action.caption,
                    metadata={
                        "source": "system_b_concept_image",
                        "action_hash": action_hash,
                        "asset_id": asset.asset_id,
                        "reason": action.reason,
                    },
                ),
            )
        )
        tool_runs.append(
            SystemBToolRun(
                planner_operation="system_b_concept_image_enrichment_planner",
                tool_name=action.tool_name,
                period_id=action.target.period_id,
                section_id=action.target.section_id,
                action_hash=action_hash,
                status="succeeded",
                asset_ids=[asset.asset_id],
                prompt_hash=_hash_text(prompt),
                action=action.model_dump(mode="json"),
            )
        )
        action_by_hash[action_hash] = action
        # 同一轮 planner 输出可能重复 action；成功生成后立即登记，避免本轮内重复调用图片模型。
        successful_hashes.add(action_hash)

    if patch_requests:
        batch = MaterialLinePatchService().build_patch_batch(
            material=effective_material,
            batch_id=_build_sysb_batch_id(
                material_key=material_key,
                action_hashes=list(action_by_hash),
            ),
            batch_sequence=_next_batch_sequence(effective_material),
            requests=patch_requests,
        )
        patch_ids = [patch.patch_id for patch in batch.patches]
        for tool_run, patch in zip(tool_runs, batch.patches, strict=False):
            tool_run.patch_ids.append(patch.patch_id)
        storage.append_material_overlay_patch_records(
            material_key=material_key,
            current_base_material_fingerprint=base_material_fingerprint,
            patches=list(batch.patches),
            tool_runs=tool_runs,
            generated_assets=generated_assets,
            validation_issues=validation_issues,
        )
        added_patch_ids.extend(patch_ids)
    elif validation_issues:
        storage.append_material_overlay_patch_records(
            material_key=material_key,
            current_base_material_fingerprint=base_material_fingerprint,
            patches=[],
            tool_runs=[],
            generated_assets=[],
            validation_issues=validation_issues,
        )
    return ConceptImageExecutionResult(
        added_patch_ids=added_patch_ids,
        skipped_action_hashes=skipped_hashes,
        validation_issues=validation_issues,
    )


def build_concept_image_action_hash(
    *,
    base_material_fingerprint: str,
    action: DrawConceptImageAction,
    model_name: str,
) -> str:
    """为自动概念图 action 生成稳定幂等 hash。"""

    payload = {
        "base_material_fingerprint": base_material_fingerprint,
        "action": action.model_dump(mode="json"),
        "model_name": model_name,
    }
    return _hash_payload(payload)


def _expected_model_name(settings: AppSettings | None) -> str:
    """解析 action hash 使用的预期图片模型名。"""

    if settings is None:
        return "default-image-model"
    return settings.drawing_explanation_image_model or "default-image-model"


def _validate_action_target(
    *,
    material_key: str,
    material: LearningMaterial,
    action: DrawConceptImageAction,
    action_hash: str,
) -> SystemBValidationIssue | None:
    """校验 action target 和 match_text 是否来自 effective latest projection。"""

    projection = MaterialLinePatchService().rebuild_latest_projection(material)
    section = next(
        (
            item
            for item in projection.sections
            if item.section_id == action.target.section_id
        ),
        None,
    )
    if section is None or section.period_id != action.target.period_id:
        return SystemBValidationIssue(
            code="invalid_action_target",
            message="draw action target is not present in effective projection.",
            material_key=material_key,
            period_id=action.target.period_id,
            section_id=action.target.section_id,
            tool_name=action.tool_name,
            action_hash=action_hash,
        )
    line = next(
        (
            item
            for item in section.line_snapshots
            if item.line_number == action.target.start_line
        ),
        None,
    )
    if line is None:
        return SystemBValidationIssue(
            code="invalid_action_target",
            message="draw action line is not present in effective projection.",
            material_key=material_key,
            period_id=action.target.period_id,
            section_id=action.target.section_id,
            tool_name=action.tool_name,
            action_hash=action_hash,
        )
    if not match_text_is_unique_in_target(
        expected_text=action.match_text,
        current_text=line.text,
    ):
        return SystemBValidationIssue(
            code="match_text_mismatch",
            message="draw action match_text does not match effective projection line.",
            material_key=material_key,
            period_id=action.target.period_id,
            section_id=action.target.section_id,
            tool_name=action.tool_name,
            action_hash=action_hash,
        )
    return None


def _build_executor_prompt(action: DrawConceptImageAction) -> str:
    """把 action 中的绘图上下文组织成 provider prompt。"""

    return (
        f"绘图目的：{action.learning_purpose}\n"
        f"上下文：{action.context_summary}\n"
        f"图题：{action.caption}\n"
        f"绘图要求：{action.drawing_prompt}"
    )


def _build_asset_url(path: Path, *, project_root: Path) -> str:
    """把落盘图片转换为 viewer 可访问资源 URL。"""

    return f"/api/assets?path={path.relative_to(project_root).as_posix()}"


def _build_sysb_batch_id(*, material_key: str, action_hashes: list[str]) -> str:
    """生成带 sysb 来源命名空间的 batch id。"""

    return f"sysb_concept_image_{_hash_payload({'material_key': material_key, 'actions': action_hashes})[:16]}"


def _next_batch_sequence(material: LearningMaterial) -> int:
    """根据现有 patch log 计算下一批次序号。"""

    existing = [patch.batch_sequence for patch in material.line_patches]
    return (max(existing) + 1) if existing else 1


def _hash_text(value: str) -> str:
    """计算文本 SHA-256 hash。"""

    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _hash_payload(payload: dict[str, Any]) -> str:
    """计算 JSON payload SHA-256 hash。"""

    normalized = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

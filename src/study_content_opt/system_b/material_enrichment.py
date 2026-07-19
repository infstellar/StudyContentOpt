"""System B 材料增强 overlay 公共读取模块。

作用：
    提供 stable `learning_material.json` 与 System B material overlay 的统一拼接入口，
    让 viewer、System B planner 和测试共享同一套 effective material/projection 世界模型。

调用场景：
    viewer 读取材料详情、System B concept image planner 构造上下文、enrichment executor
    基于最新 projection 追加 overlay patch 前都会调用本模块。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from study_content_opt.material_editing import MaterialLinePatchService
from study_content_opt.material_editing.models import MaterialLineProjection
from study_content_opt.system_a.graphs.assembly.models import LearningMaterial
from study_content_opt.system_b.models import (
    SystemBMaterialEnrichmentOverlay,
    SystemBValidationIssue,
)
from study_content_opt.system_b.storage import SystemBFileStorage


@dataclass(frozen=True)
class EffectiveLearningMaterial:
    """稳定材料与 System B overlay 拼接后的读取结果。

    作用：
        聚合 base material、有效 overlay、合并 patch 后的 material、latest projection
        和读取 diagnostics。

    核心字段含义：
        `base_material` 是磁盘 stable JSON；`overlay` 为已通过 fingerprint 校验的动态层；
        `material` 是合并 patch 后的内存对象；`projection` 是当前阅读流；
        `diagnostics` 保存 stale overlay 等读取问题。

    调用场景：
        viewer/BFF 和 System B planner 需要“当前用户可见正文”时使用。
    """

    material_key: str
    base_material: LearningMaterial
    overlay: SystemBMaterialEnrichmentOverlay | None
    material: LearningMaterial
    projection: MaterialLineProjection
    base_material_fingerprint: str
    diagnostics: list[SystemBValidationIssue]


def compute_base_material_fingerprint(material: LearningMaterial) -> str:
    """计算不含 System B overlay 的 stable material 指纹。

    作用：
        绑定 overlay 与 System A 稳定产物版本，同时避免 overlay 自身参与 fingerprint
        导致每次追加 patch 后 base 指纹变化。

    关键输入输出：
        输入为已解析 LearningMaterial；输出为 SHA-256 十六进制字符串。

    调用场景：
        创建 overlay、读取 overlay stale 校验和 enrichment 追加前校验时调用。
    """

    payload = material.model_dump(mode="json")
    normalized = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def load_effective_learning_material(
    *,
    material_key: str,
    material_path: Path,
    storage: SystemBFileStorage,
) -> EffectiveLearningMaterial:
    """读取 stable material 与 System B overlay 并构造统一 projection。

    作用：
        先加载 System A `learning_material.json`，再按 material_key 读取 System B overlay；
        overlay 存在且 base fingerprint 匹配时拼接 `base.line_patches + overlay.line_patches`，
        否则回退到 stable material projection。

    关键输入输出：
        输入为 material_key、stable JSON 路径和 System B storage；
        输出为包含 effective material/projection 的结果对象。

    调用场景：
        viewer 展示、System B planner 准备上下文、测试验证拼接顺序时调用。
    """

    base_material = _load_learning_material(material_path)
    base_fingerprint = compute_base_material_fingerprint(base_material)
    overlay = storage.get_material_enrichment_overlay(material_key)
    diagnostics: list[SystemBValidationIssue] = []
    effective_overlay = overlay
    if overlay is not None and overlay.base_material_fingerprint != base_fingerprint:
        diagnostics.append(
            SystemBValidationIssue(
                code="stale_base_fingerprint",
                message=(
                    "System B overlay base fingerprint does not match current "
                    "learning_material.json; overlay patches are ignored."
                ),
                material_key=material_key,
            )
        )
        effective_overlay = None

    effective_material = base_material
    if effective_overlay is not None and effective_overlay.line_patches:
        effective_material = base_material.model_copy(
            update={
                "line_patches": list(base_material.line_patches)
                + list(effective_overlay.line_patches)
            }
        )
    projection = MaterialLinePatchService().rebuild_latest_projection(effective_material)
    return EffectiveLearningMaterial(
        material_key=material_key,
        base_material=base_material,
        overlay=effective_overlay,
        material=effective_material,
        projection=projection,
        base_material_fingerprint=base_fingerprint,
        diagnostics=diagnostics,
    )


def _load_learning_material(material_path: Path) -> LearningMaterial:
    """从磁盘读取 stable learning material JSON。"""

    raw_payload: Any = json.loads(material_path.read_text(encoding="utf-8"))
    return LearningMaterial.model_validate(raw_payload)

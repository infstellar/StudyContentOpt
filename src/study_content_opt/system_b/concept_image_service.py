"""System B 自动概念图 enrichment service 模块。

作用：
    提供材料级 System B enrichment 的 service 入口，负责读取 effective material、
    构造 planner plan，并调用 draw executor 写入 overlay。

调用场景：
    `study-content-opt enrich-material` CLI 和外部 orchestrator 在 System A 稳定产物
    生成成功后调用本模块。
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from study_content_opt.config import AppSettings
from study_content_opt.providers.llm import build_text_model
from study_content_opt.providers.llm_cache import invoke_structured_output_with_cache
from study_content_opt.providers.image_generation import generate_drawing_explanation_image
from study_content_opt.system_b.concept_image_executor import (
    ConceptImageExecutionResult,
    execute_draw_concept_image_actions,
)
from study_content_opt.system_b.concept_image_planner import (
    SystemBConceptImageEnrichmentPlan,
    build_concept_image_enrichment_prompt,
    build_concept_image_planner_context,
    enforce_concept_image_budget,
)
from study_content_opt.system_b.material_enrichment import load_effective_learning_material
from study_content_opt.system_b.storage import SystemBFileStorage

PlannerProvider = Callable[..., SystemBConceptImageEnrichmentPlan]


class SystemBConceptImageEnrichmentService:
    """System B 自动概念图材料增强服务。

    作用：
        作为 System B material enrichment 的 Python service 边界，聚合 storage、
        planner、图片 provider 和 effective material loader。

    核心字段含义：
        `storage` 负责材料级 overlay；`planner_provider` 输出受限 draw plan；
        `image_provider` 复用底层图片生成能力但写入自动概念图目录。

    调用场景：
        独立 CLI、tmux wrapper 和未来后台任务触发 System B enrichment 时使用。
    """

    def __init__(
        self,
        *,
        storage: SystemBFileStorage,
        project_root: Path,
        settings: AppSettings | None = None,
        planner_provider: PlannerProvider | None = None,
        image_provider=None,
    ) -> None:
        """初始化 service 依赖。"""

        self.storage = storage
        self.project_root = project_root
        self.settings = settings
        self.planner_provider = planner_provider or self._default_planner_provider
        self.image_provider = image_provider or self._default_image_provider

    def enrich_material(
        self,
        *,
        material_key: str,
        material_path: Path,
    ) -> ConceptImageExecutionResult:
        """为单份 stable material 运行 System B 自动概念图增强。

        作用：
            使用统一 effective loader 获取当前正文，调用 planner 生成 draw plan，
            经预算裁剪后交给 executor 写入 overlay。

        关键输入输出：
            输入为稳定 material_key 和 `learning_material.json` 路径；
            输出为 executor 汇总结果。

        调用场景：
            CLI `enrich-material` 在 System A run 成功后调用。
        """

        effective = load_effective_learning_material(
            material_key=material_key,
            material_path=material_path,
            storage=self.storage,
        )
        plan = enforce_concept_image_budget(self._build_plan_for_material(effective))
        return execute_draw_concept_image_actions(
            material_key=material_key,
            effective_material=effective.material,
            base_material_fingerprint=effective.base_material_fingerprint,
            plan=plan,
            storage=self.storage,
            project_root=self.project_root,
            provider=self.image_provider,
            settings=self.settings,
        )

    def _default_planner_provider(
        self,
        *,
        prompt: str,
        context,
        settings: AppSettings | None,
        **_kwargs,
    ) -> SystemBConceptImageEnrichmentPlan:
        """调用默认 structured LLM planner。"""

        if settings is None:
            return SystemBConceptImageEnrichmentPlan()
        return invoke_structured_output_with_cache(
            settings=settings,
            schema=SystemBConceptImageEnrichmentPlan,
            model_factory=build_text_model,
            invoke_input=prompt,
            operation_name="system_b_concept_image_enrichment_planner",
            model_role="text",
            cache_input_payload={
                "material_key": getattr(context, "material_key", ""),
                "period_id": getattr(context, "period_id", ""),
                "prompt": prompt,
            },
        )

    def _build_plan_for_material(self, effective) -> SystemBConceptImageEnrichmentPlan:
        """按 period 构造 planner context 并合并 planner 输出。"""

        merged = SystemBConceptImageEnrichmentPlan()
        for period in effective.base_material.content_core.periods:
            context = build_concept_image_planner_context(
                effective_material=effective,
                period_id=period.period_id,
            )
            prompt = build_concept_image_enrichment_prompt(
                material_key=context.material_key,
                base_material_fingerprint=context.base_material_fingerprint,
                period_id=context.period_id,
                period_title=context.period_title,
                effective_line_snapshot=context.effective_line_snapshot,
                existing_image_summary=context.existing_image_summary,
                existing_overlay_summary=context.existing_overlay_summary,
                learner_profile_summary=context.learner_profile_summary,
            )
            period_plan = self.planner_provider(
                effective_material=effective,
                context=context,
                prompt=prompt,
                settings=self.settings,
            )
            merged.actions.extend(period_plan.actions)
            merged.validation_issues.extend(period_plan.validation_issues)
        return merged

    def _default_image_provider(self, **kwargs):
        """默认图片 provider 适配器。"""

        return generate_drawing_explanation_image(**kwargs)

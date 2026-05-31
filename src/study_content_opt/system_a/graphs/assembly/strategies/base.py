"""教学策略协议与基类模块。

作用：
    定义策略元数据协议，并提供基于 LLM 的共享执行骨架。

调用场景：
    具体策略继承这里的基类，registry 也依赖这里的协议做统一调度。
"""

from __future__ import annotations

import base64
from abc import ABC, abstractmethod
from typing import Any, Protocol, runtime_checkable

from langchain_core.messages import HumanMessage
from loguru import logger
from pydantic import BaseModel

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import SlideVisualContentType
from study_content_opt.io.slides import load_slide_image
from study_content_opt.providers.llm import (
    build_text_model,
    build_vision_model,
    resolve_model_route,
)
from study_content_opt.providers.llm_cache import invoke_structured_output_with_cache
from study_content_opt.providers.llm_writing_styles import resolve_llm_writing_style
from study_content_opt.system_a.graphs.assembly.models import (
    AllPeriodsStrategyContext,
    CompositionMode,
    ContributionRole,
    InputScope,
    Placement,
    SinglePeriodStrategyContext,
    StrategyContext,
    StrategyFragment,
)
from study_content_opt.system_a.graphs.assembly.prompts import build_strategy_execution_prompt
from study_content_opt.system_a.graphs.assembly.schemas import LLMStrategyFragmentResponse


@runtime_checkable
class TeachingStrategy(Protocol):
    """教学策略协议。

    作用：
        统一约束教学策略的注册元数据和运行入口，便于框架做机械编排与执行。

    调用场景：
        registry 和执行器只依赖该协议，不感知具体策略实现细节。
    """

    name: str
    input_scope: InputScope
    output_placement: Placement
    source_tag: str
    description: str
    applicability_hint: str
    integration_hint: str
    composition_mode: CompositionMode
    requires_raw_transcript: bool
    requires_slide_images: bool

    def run(self, context: StrategyContext) -> list[StrategyFragment]:
        """执行策略并返回一个或多个策略片段。"""


class BaseLLMTeachingStrategy(ABC):
    """基于 LLM 的教学策略基类。

    作用：
        复用模型调用、结构化解析和片段对象构建逻辑，让具体策略只关心教学意图和 prompt 任务描述。

    调用场景：
        MVP 内的陈述策略、反问策略和梗概策略都继承该基类。
    """

    name: str
    input_scope: InputScope
    output_placement: Placement
    source_tag: str
    description: str
    applicability_hint: str
    integration_hint: str
    composition_mode: CompositionMode = "compose_into_article"
    requires_raw_transcript: bool = False
    requires_slide_images: bool = False
    automatic_assignment_enabled: bool = True

    def __init__(self, settings: AppSettings) -> None:
        """保存全局配置，供运行时创建模型实例。"""

        self.settings = settings

    @abstractmethod
    def build_task_instruction(self) -> str:
        """返回当前策略的专属任务说明。"""

    def build_prompt(
        self,
        context: StrategyContext,
        *,
        style_instruction: str | None = None,
    ) -> str:
        """构造当前策略的执行 prompt。

        作用：
            使用已经解析好的文风提示渲染策略 prompt；直接测试调用时会按文本主路由解析。

        关键输入输出：
            输入为策略上下文和可选文风提示；输出为完整 prompt 字符串。

        调用场景：
            `run()` 在确定 text 或 vision operation 后传入文风；单元测试可直接调用。
        """

        if style_instruction is None:
            style_instruction = resolve_llm_writing_style(
                self.settings,
                operation_name=f"strategy_execution_text_{self.name}",
                model_role="text",
            ).style_instruction
        return build_strategy_execution_prompt(
            strategy_name=self.name,
            description=self.description,
            applicability_hint=self.applicability_hint,
            source_tag=self.source_tag,
            task_instruction=self.build_task_instruction(),
            context=context,
            style_instruction=style_instruction,
        )

    def get_response_schema(self) -> type[BaseModel]:
        """返回当前策略使用的结构化响应 schema。"""

        return LLMStrategyFragmentResponse

    def build_fragments_from_response(
        self,
        response: Any,
        *,
        period_id: str | None,
    ) -> list[StrategyFragment]:
        """把结构化响应转换成通用策略片段列表。"""

        fragments: list[StrategyFragment] = []
        for item in response.fragments:
            content = item.content.strip()
            if not content:
                logger.info(
                    "Skipping empty strategy fragment",
                    strategy_name=self.name,
                    period_id=period_id,
                    content_type=item.content_type,
                )
                continue
            fragments.append(
                StrategyFragment(
                    strategy_name=self.name,
                    period_id=period_id,
                    content_type=item.content_type.strip() or self.name,
                    source_tag=self.source_tag,
                    content=content,
                    target_section_id=(
                        item.section_id.strip()
                        if getattr(item, "section_id", None)
                        and item.section_id.strip()
                        else None
                    ),
                    contribution_role=_normalize_contribution_role(
                        getattr(item, "contribution_role", None)
                    ),
                    source_subtitle_ids=list(item.source_subtitle_ids),
                    source_slide_ids=list(item.source_slide_ids),
                )
            )
        return fragments

    def run(self, context: StrategyContext) -> list[StrategyFragment]:
        """执行基于 LLM 的教学策略。"""

        if self.input_scope == "single_period" and not isinstance(
            context, SinglePeriodStrategyContext
        ):
            raise TypeError(f"{self.name} requires SinglePeriodStrategyContext.")
        if self.input_scope == "all_periods" and not isinstance(context, AllPeriodsStrategyContext):
            raise TypeError(f"{self.name} requires AllPeriodsStrategyContext.")

        period_id = (
            context.period.period_id
            if isinstance(context, SinglePeriodStrategyContext)
            else None
        )
        slide_images: list[bytes] = []
        requested_slide_image_count = 0
        eligible_slide_image_count = 0
        available_slide_image_count = 0
        skipped_other_slide_units: list[str] = []
        skipped_text_only_slide_units: list[str] = []
        missing_slide_image_units: list[str] = []
        if isinstance(context, SinglePeriodStrategyContext) and context.include_slide_images:
            requested_slide_image_count = len(context.period.slide_units)
            for unit in context.period.slide_units:
                if unit.slide_type.strip().lower() == "other":
                    # `other` 通常是桌面、转场或录屏杂页，传入视觉策略会显著放大请求体。
                    skipped_other_slide_units.append(unit.slide_id)
                    continue
                if unit.visual_content_type != SlideVisualContentType.GRAPHIC_RICH:
                    skipped_text_only_slide_units.append(unit.slide_id)
                    continue
                eligible_slide_image_count += 1
                image_bytes = load_slide_image(unit)
                if image_bytes is None:
                    missing_slide_image_units.append(unit.slide_id)
                    continue
                slide_images.append(image_bytes)
            available_slide_image_count = len(slide_images)

        operation_kind = "vision" if slide_images else "text"
        operation_name = f"strategy_execution_{operation_kind}_{self.name}"
        route = resolve_model_route(
            self.settings,
            model_role=operation_kind,
            operation_name=operation_name,
        )
        writing_style = resolve_llm_writing_style(
            self.settings,
            operation_name=operation_name,
            model_role=operation_kind,
            route_override=route,
        )
        prompt = self.build_prompt(
            context,
            style_instruction=writing_style.style_instruction,
        )
        prompt_length = len(prompt)

        logger.info(
            "Starting strategy model invocation",
            strategy_name=self.name,
            input_scope=self.input_scope,
            output_placement=self.output_placement,
            period_id=period_id,
            prompt_length=prompt_length,
            requires_raw_transcript=self.requires_raw_transcript,
            requires_slide_images=self.requires_slide_images,
            include_raw_transcript=(
                isinstance(context, SinglePeriodStrategyContext)
                and context.raw_transcript is not None
            ),
            include_slide_images=(
                isinstance(context, SinglePeriodStrategyContext) and context.include_slide_images
            ),
            requested_slide_image_count=requested_slide_image_count,
            eligible_slide_image_count=eligible_slide_image_count,
            available_slide_image_count=available_slide_image_count,
            skipped_other_slide_count=len(skipped_other_slide_units),
            skipped_other_slide_units=skipped_other_slide_units[:10],
            skipped_text_only_slide_count=len(skipped_text_only_slide_units),
            skipped_text_only_slide_units=skipped_text_only_slide_units[:10],
            missing_slide_image_count=len(missing_slide_image_units),
            missing_slide_image_units=missing_slide_image_units[:10],
        )

        if slide_images:
            logger.info(
                "Using vision strategy execution path",
                strategy_name=self.name,
                period_id=period_id,
                prompt_length=prompt_length,
                image_count=len(slide_images),
            )
            content_blocks: list[dict[str, object]] = [{"type": "text", "text": prompt}]
            for image_bytes in slide_images:
                encoded = base64.b64encode(image_bytes).decode("ascii")
                content_blocks.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{encoded}"},
                    }
                )
            logger.info(
                "Invoking vision model for strategy",
                strategy_name=self.name,
                period_id=period_id,
                content_block_count=len(content_blocks),
                image_count=len(slide_images),
            )
            result = invoke_structured_output_with_cache(
                settings=self.settings,
                schema=self.get_response_schema(),
                model_factory=build_vision_model,
                invoke_input=[HumanMessage(content=content_blocks)],
                operation_name=operation_name,
                model_role="vision",
                cache_input_payload={
                    "strategy_name": self.name,
                    "period_id": period_id,
                    "prompt": prompt,
                    "slide_images": slide_images,
                    "writing_style": writing_style.to_cache_payload(),
                },
            )
        else:
            logger.info(
                "Using text strategy execution path",
                strategy_name=self.name,
                period_id=period_id,
                prompt_length=prompt_length,
            )
            logger.info(
                "Invoking text model for strategy",
                strategy_name=self.name,
                period_id=period_id,
                prompt_length=prompt_length,
            )
            result = invoke_structured_output_with_cache(
                settings=self.settings,
                schema=self.get_response_schema(),
                model_factory=build_text_model,
                invoke_input=prompt,
                operation_name=operation_name,
                model_role="text",
                cache_input_payload={
                    "strategy_name": self.name,
                    "period_id": period_id,
                    "prompt": prompt,
                    "writing_style": writing_style.to_cache_payload(),
                },
            )
        logger.info(
            "Received strategy model response",
            strategy_name=self.name,
            period_id=period_id,
            raw_fragment_count=len(getattr(result, "fragments", [])),
        )
        fragments = self.build_fragments_from_response(result, period_id=period_id)
        logger.info(
            "Completed strategy execution",
            strategy_name=self.name,
            period_id=period_id,
            fragment_count=len(fragments),
            content_types=[fragment.content_type for fragment in fragments],
        )
        return fragments


def _normalize_contribution_role(value: str | None) -> ContributionRole | None:
    """把模型返回的 contribution role 收敛到受控枚举。

    作用：
        避免 LLM 偶尔返回自由文本时污染后续机器逻辑；未知值回退为空，
        由兼容适配器按策略默认角色补齐。

    关键输入输出：
        输入为模型返回的字符串或空值；输出为合法 `ContributionRole` 或 `None`。

    调用场景：
        `BaseLLMTeachingStrategy.build_fragments_from_response()` 构造 fragment 时调用。
    """

    allowed = {
        "mainline",
        "supplement",
        "clarification",
        "example",
        "rhetorical_check",
        "transition",
    }
    normalized = (value or "").strip()
    if normalized in allowed:
        return normalized  # type: ignore[return-value]
    return None

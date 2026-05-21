"""原始课程资料重述策略模块。

作用：
    将单个 period 的原始字幕单元和 PPT 页级文字信息整理为“引用块 + 解说”的覆盖型内容，
    作为学习材料开头的可追溯导入。

调用场景：
    assembly 阶段在每个 period 的固定前置策略中执行，
    为后续润色器提供可校验、可引用、可说明遗漏原因的段首材料。
"""

from __future__ import annotations

from study_content_opt.domain.models import SlideUnit, SubtitleUnit
from study_content_opt.providers.llm import build_text_model, resolve_model_route
from study_content_opt.providers.llm_cache import invoke_structured_output_with_cache
from study_content_opt.providers.llm_writing_styles import resolve_llm_writing_style
from study_content_opt.system_a.graphs.assembly.models import (
    RawMaterialPeriodExplanation,
    RawMaterialSubtitleExplanation,
    SinglePeriodStrategyContext,
    StrategyFragment,
)
from study_content_opt.system_a.graphs.assembly.prompts import (
    build_raw_material_explanation_prompt,
    build_raw_material_restatement_prompt,
)
from study_content_opt.system_a.graphs.assembly.schemas import (
    LLMRawMaterialRestatementResponse,
    LLMRawMaterialSubtitleExplanationResponse,
    LLMRawMaterialSlideCoverageItem,
    LLMRawMaterialSubtitleCoverageItem,
)
from study_content_opt.system_a.graphs.assembly.strategies.base import BaseLLMTeachingStrategy


class RawMaterialExplanationBuilder:
    """原始资料解释层构造器。

    作用：
        为单个 period 生成字幕 explanation units，并把字幕解释与 slide canonical semantics
        组织成独立的 companion Markdown 视图。

    核心字段含义：
        `settings` 仅用于创建结构化字幕解释调用时复用统一的模型与缓存配置。

    调用场景：
        `build_raw_material_explanation_layer()` 在 assembly 阶段调用，
        其输出不会再回流到正文策略或正文融合链路。
    """

    def __init__(self, settings) -> None:
        """保存全局配置，供字幕解释生成时复用。"""

        self.settings = settings

    def build_period_explanation(
        self,
        context: SinglePeriodStrategyContext,
    ) -> RawMaterialPeriodExplanation:
        """构造单个 period 的原始资料解释对象。

        作用：
            调用结构化模型逐条生成字幕 explanation / omission，
            再结合当前 period 的 slide canonical semantics 产出 companion 视图。

        关键输入输出：
            输入为单个 period 上下文；
            输出为包含字幕 explanation units 与 companion Markdown 的 period 级解释对象。

        调用场景：
            assembly 在构建原始资料解释层时逐 period 调用。
        """

        if not isinstance(context, SinglePeriodStrategyContext):
            raise TypeError("RawMaterialExplanationBuilder requires SinglePeriodStrategyContext.")

        route = resolve_model_route(
            self.settings,
            model_role="text",
            operation_name="raw_material_subtitle_explanations",
        )
        writing_style = resolve_llm_writing_style(
            self.settings,
            operation_name="raw_material_subtitle_explanations",
            model_role="text",
            route_override=route,
        )
        prompt = build_raw_material_explanation_prompt(
            context=context,
            style_instruction=writing_style.style_instruction,
        )
        response = invoke_structured_output_with_cache(
            settings=self.settings,
            schema=LLMRawMaterialSubtitleExplanationResponse,
            model_factory=build_text_model,
            invoke_input=prompt,
            operation_name="raw_material_subtitle_explanations",
            model_role="text",
            cache_input_payload={
                "period_id": context.period.period_id,
                "prompt": prompt,
                "writing_style": writing_style.to_cache_payload(),
            },
        )
        subtitle_explanations = self._normalize_subtitle_coverages(
            subtitle_units=context.subtitle_units,
            coverages=response.subtitle_coverages,
        )
        return RawMaterialPeriodExplanation(
            period_id=context.period.period_id,
            subtitle_explanations=subtitle_explanations,
            companion_content=self._render_companion_markdown(
                subtitle_explanations=subtitle_explanations,
                slide_units=context.period.slide_units,
            ),
        )

    def _normalize_subtitle_coverages(
        self,
        *,
        subtitle_units: list[SubtitleUnit],
        coverages: list[LLMRawMaterialSubtitleCoverageItem],
    ) -> list[RawMaterialSubtitleExplanation]:
        """按输入字幕顺序补齐并清洗字幕 explanation 结果。"""

        coverage_lookup = {
            item.subtitle_id: item for item in coverages if item.subtitle_id and item.subtitle_id
        }
        normalized_items: list[RawMaterialSubtitleExplanation] = []
        for unit in subtitle_units:
            item = coverage_lookup.get(unit.subtitle_id)
            explanation = item.explanation.strip() if item and item.explanation else None
            omission_reason = (
                item.omission_reason.strip() if item and item.omission_reason else None
            )
            if explanation is None and omission_reason is None:
                omission_reason = "模型未返回该字幕单元的解释或略讲原因，已自动标记为遗漏。"
            normalized_items.append(
                RawMaterialSubtitleExplanation(
                    subtitle_id=unit.subtitle_id,
                    start_ts=unit.start_ts,
                    end_ts=unit.end_ts,
                    raw_text=unit.text.strip(),
                    explanation=explanation,
                    omission_reason=omission_reason,
                )
            )
        return normalized_items

    def _render_companion_markdown(
        self,
        *,
        subtitle_explanations: list[RawMaterialSubtitleExplanation],
        slide_units: list[SlideUnit],
    ) -> str:
        """把解释层对象渲染为 period 开头 companion Markdown。

        作用：
            复用当前“逐条原文 + 解释”的阅读节奏，同时把 slide 的 canonical semantics
            直接投影进 companion 视图，而不再要求第二份 slide 解释结果。

        调用场景：
            `build_period_explanation()` 在产出 companion 视图时调用。
        """

        lines = ["### 原始资料解释", ""]
        lines.extend(["#### 字幕逐条解说", ""])
        if subtitle_explanations:
            for entry in subtitle_explanations:
                lines.extend(self._render_single_subtitle_entry(entry))
        else:
            lines.extend(["_当前 period 未提供可引用字幕。_", ""])

        lines.extend(["#### PPT 逐页解说", ""])
        if slide_units:
            for entry in slide_units:
                lines.extend(self._render_single_slide_projection(entry))
        else:
            lines.extend(["_当前 period 未关联 PPT 页面。_", ""])
        return "\n".join(lines).strip()

    def _render_single_subtitle_entry(
        self,
        entry: RawMaterialSubtitleExplanation,
    ) -> list[str]:
        """把单条字幕 explanation unit 渲染为引用块和说明文本。"""

        lines = [
            f"> [字幕 {entry.subtitle_id} | {self._format_timestamp(entry.start_ts)}-{self._format_timestamp(entry.end_ts)}] "
            f"{entry.raw_text or '（空字幕）'}"
        ]
        if entry.explanation:
            lines.extend(["", entry.explanation, ""])
        else:
            lines.extend(["", f"_未展开原因：{entry.omission_reason}_", ""])
        return lines

    def _render_single_slide_projection(self, entry: SlideUnit) -> list[str]:
        """把单页 slide 的 canonical semantics 渲染为解释性展示。"""

        lines = [f"> [PPT 第 {entry.page_index} 页 | {entry.slide_id}]"]
        if entry.extracted_text.strip():
            lines.append(f"> 抽取文字：{entry.extracted_text.strip()}")
        if entry.vlm_summary.strip():
            lines.extend(["", entry.vlm_summary.strip()])
        else:
            lines.extend(["", "_当前页暂无可用 slide 摘要。_"])
        if entry.visual_entities:
            lines.append("")
            lines.append(f"- 关键实体：{', '.join(entry.visual_entities)}")
        if entry.formula_notes:
            lines.append(f"- 公式线索：{', '.join(entry.formula_notes)}")
        lines.append("")
        return lines

    def _format_timestamp(self, seconds: float) -> str:
        """把秒数格式化为 `MM:SS` 形式。"""

        total_seconds = max(int(seconds), 0)
        minutes, remain_seconds = divmod(total_seconds, 60)
        return f"{minutes:02d}:{remain_seconds:02d}"


class RawMaterialRestatementStrategy(BaseLLMTeachingStrategy):
    """原始课程资料重述策略实现。

    作用：
        先要求模型按字幕单元和 PPT 页面返回覆盖型结构化结果，
        再由代码稳定渲染成 blockquote + 解说的 Markdown，避免遗漏项悄悄丢失。

    核心字段含义：
        `name` 与 `source_tag` 用于让执行层和润色层识别这是 period 段首重述；
        `requires_raw_transcript=True` 确保能拿到逐条字幕单元；
        `requires_slide_images=False` 明确只消费文字化 PPT 资料而不依赖原始图片。

    调用场景：
        每个 period 默认先执行一次，输出给 LLM-B 作为首段导入的候选片段。
    """

    name = "raw_material_restatement"
    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "raw_material_restatement"
    description = "基于原始字幕单元与 PPT 的页级文字信息，生成带引用和遗漏说明的原始课程资料解说。"
    applicability_hint = "适用于所有 period，尤其适合作为后续正文前的可追溯导入。"
    integration_hint = "如果存在该片段，应单独放在 period 最前面，保持其“引用块 + 解说 + omissions”结构。"
    requires_raw_transcript = True
    requires_slide_images = False

    def build_task_instruction(self) -> str:
        """返回策略说明占位文本。

        作用：
            满足基类抽象方法要求，并声明该策略实际使用自定义 prompt。

        关键输入输出：
            无额外输入；返回一段简短说明文字。

        调用场景：
            当前策略覆盖了 `run()`，这里只作为类契约占位。
        """

        return "该策略使用自定义的逐字幕/逐页覆盖 prompt，不走通用 fragments prompt。"

    def run(self, context: SinglePeriodStrategyContext) -> list[StrategyFragment]:
        """执行覆盖型原始课程资料重述。

        作用：
            调用模型获取逐字幕与逐页 PPT 的结构化覆盖结果，
            然后在本地补齐遗漏项并渲染为适合最终 Markdown 使用的引用块内容。

        关键输入输出：
            输入为单个 period 的上下文对象；
            输出固定为一个 `StrategyFragment`，内容中包含字幕解说、PPT 解说和 omissions 说明。

        调用场景：
            `execute_strategies()` 在运行 period 级策略时调用。
        """

        if not isinstance(context, SinglePeriodStrategyContext):
            raise TypeError(f"{self.name} requires SinglePeriodStrategyContext.")

        route = resolve_model_route(
            self.settings,
            model_role="text",
            operation_name=f"strategy_execution_text_{self.name}",
        )
        writing_style = resolve_llm_writing_style(
            self.settings,
            operation_name=f"strategy_execution_text_{self.name}",
            model_role="text",
            route_override=route,
        )
        prompt = build_raw_material_restatement_prompt(
            context=context,
            style_instruction=writing_style.style_instruction,
        )
        response = invoke_structured_output_with_cache(
            settings=self.settings,
            schema=LLMRawMaterialRestatementResponse,
            model_factory=build_text_model,
            invoke_input=prompt,
            operation_name=f"strategy_execution_text_{self.name}",
            model_role="text",
            cache_input_payload={
                "strategy_name": self.name,
                "period_id": context.period.period_id,
                "prompt": prompt,
                "writing_style": writing_style.to_cache_payload(),
            },
        )

        content = self._render_markdown(
            subtitle_units=context.subtitle_units,
            slide_units=context.period.slide_units,
            response=response,
        )
        return [
            StrategyFragment(
                strategy_name=self.name,
                period_id=context.period.period_id,
                content_type="原始课程资料重述",
                source_tag=self.source_tag,
                content=content,
            )
        ]

    def _render_markdown(
        self,
        *,
        subtitle_units: list[SubtitleUnit],
        slide_units: list[SlideUnit],
        response: LLMRawMaterialRestatementResponse,
    ) -> str:
        """把结构化覆盖结果渲染为 Markdown 引用块。

        作用：
            使用输入侧的原始字幕/PPT 文本作为权威引用源，
            仅借助模型返回的解释与 omission_reason 组织成可读 Markdown。

        关键输入输出：
            输入为原始输入对象和结构化覆盖响应；
            输出为稳定的 Markdown 文本，供后续 section 直接展示。

        调用场景：
            `run()` 在拿到模型输出后调用。
        """

        subtitle_entries = self._normalize_subtitle_coverages(
            subtitle_units=subtitle_units,
            coverages=response.subtitle_coverages,
        )
        slide_entries = self._normalize_slide_coverages(
            slide_units=slide_units,
            coverages=response.slide_coverages,
        )

        omission_lines: list[str] = []
        lines = ["### 原始课程资料重述", ""]

        lines.extend(["#### 字幕逐条解说", ""])
        if subtitle_entries:
            for entry in subtitle_entries:
                lines.extend(self._render_single_subtitle_entry(entry))
                if entry["omission_reason"] is not None:
                    omission_lines.append(
                        f"- 字幕 `{entry['subtitle_id']}`：{entry['omission_reason']}"
                    )
        else:
            lines.extend(["_当前 period 未提供可引用字幕。_", ""])

        lines.extend(["#### PPT 逐页解说", ""])
        if slide_entries:
            for entry in slide_entries:
                lines.extend(self._render_single_slide_entry(entry))
                if entry["omission_reason"] is not None:
                    omission_lines.append(
                        f"- PPT 第 {entry['page_index']} 页 `{entry['slide_id']}`：{entry['omission_reason']}"
                    )
        else:
            lines.extend(["_当前 period 未关联 PPT 页面。_", ""])

        lines.extend(["#### Omissions 说明", ""])
        if omission_lines:
            lines.extend(omission_lines)
            lines.append("")
        else:
            lines.extend(["- 无。", ""])

        return "\n".join(lines).strip()

    def _normalize_subtitle_coverages(
        self,
        *,
        subtitle_units: list[SubtitleUnit],
        coverages: list[LLMRawMaterialSubtitleCoverageItem],
    ) -> list[dict[str, str | float | None]]:
        """按输入字幕顺序补齐和清洗覆盖结果。"""

        coverage_lookup = {
            item.subtitle_id: item for item in coverages if item.subtitle_id and item.subtitle_id
        }
        normalized_entries: list[dict[str, str | float | None]] = []
        for unit in subtitle_units:
            item = coverage_lookup.get(unit.subtitle_id)
            explanation = item.explanation.strip() if item and item.explanation else None
            omission_reason = (
                item.omission_reason.strip() if item and item.omission_reason else None
            )
            if explanation is None and omission_reason is None:
                omission_reason = "模型未返回该字幕单元的解释或略讲原因，已自动标记为遗漏。"
            normalized_entries.append(
                {
                    "subtitle_id": unit.subtitle_id,
                    "start_ts": unit.start_ts,
                    "end_ts": unit.end_ts,
                    "text": unit.text.strip(),
                    "explanation": explanation,
                    "omission_reason": omission_reason,
                }
            )
        return normalized_entries

    def _normalize_slide_coverages(
        self,
        *,
        slide_units: list[SlideUnit],
        coverages: list[LLMRawMaterialSlideCoverageItem],
    ) -> list[dict[str, str | int | None]]:
        """按输入页顺序补齐和清洗 PPT 覆盖结果。"""

        coverage_lookup = {
            item.slide_id: item for item in coverages if item.slide_id and item.slide_id
        }
        normalized_entries: list[dict[str, str | int | None]] = []
        for unit in slide_units:
            item = coverage_lookup.get(unit.slide_id)
            explanation = item.explanation.strip() if item and item.explanation else None
            omission_reason = (
                item.omission_reason.strip() if item and item.omission_reason else None
            )
            if explanation is None and omission_reason is None:
                omission_reason = "模型未返回该 PPT 页的解释或略讲原因，已自动标记为遗漏。"
            normalized_entries.append(
                {
                    "slide_id": unit.slide_id,
                    "page_index": unit.page_index,
                    "summary": unit.vlm_summary.strip(),
                    "extracted_text": unit.extracted_text.strip(),
                    "explanation": explanation,
                    "omission_reason": omission_reason,
                }
            )
        return normalized_entries

    def _render_single_subtitle_entry(self, entry: dict[str, str | float | None]) -> list[str]:
        """把单条字幕覆盖项渲染为引用块和说明文本。"""

        subtitle_id = str(entry["subtitle_id"])
        start_ts = self._format_timestamp(float(entry["start_ts"]))
        end_ts = self._format_timestamp(float(entry["end_ts"]))
        quoted_text = str(entry["text"] or "（空字幕）")
        lines = [f"> [字幕 {subtitle_id} | {start_ts}-{end_ts}] {quoted_text}"]
        explanation = entry["explanation"]
        omission_reason = entry["omission_reason"]
        if isinstance(explanation, str) and explanation:
            lines.extend(["", explanation, ""])
        else:
            lines.extend(["", f"_未展开原因：{omission_reason}_", ""])
        return lines

    def _render_single_slide_entry(self, entry: dict[str, str | int | None]) -> list[str]:
        """把单页 PPT 覆盖项渲染为引用块和说明文本。"""

        slide_id = str(entry["slide_id"])
        page_index = int(entry["page_index"])
        summary = str(entry["summary"] or "")
        extracted_text = str(entry["extracted_text"] or "")
        lines = [f"> [PPT 第 {page_index} 页 | {slide_id}]"]
        if summary:
            lines.append(f"> VLM 摘要：{summary}")
        if extracted_text:
            lines.append(f"> 抽取文字：{extracted_text}")
        if not summary and not extracted_text:
            lines.append("> 无可引用文字化内容。")

        explanation = entry["explanation"]
        omission_reason = entry["omission_reason"]
        if isinstance(explanation, str) and explanation:
            lines.extend(["", explanation, ""])
        else:
            lines.extend(["", f"_未展开原因：{omission_reason}_", ""])
        return lines

    def _format_timestamp(self, seconds: float) -> str:
        """把秒数格式化为 `MM:SS` 形式。"""

        total_seconds = max(int(seconds), 0)
        minutes, remain_seconds = divmod(total_seconds, 60)
        return f"{minutes:02d}:{remain_seconds:02d}"

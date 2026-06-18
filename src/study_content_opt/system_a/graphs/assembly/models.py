"""系统 A 组装阶段数据模型模块。

作用：
    定义内容内核、策略上下文、策略产物以及最终学习材料对象，
    作为第二层“可插拔教学策略”和第三层“可变呈现形式”的共享契约。

调用场景：
    assembly 子图各节点、策略实现、渲染器和结果协议都会复用这里的模型。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from study_content_opt.course_registry import CourseScope
from study_content_opt.domain.models import Chunk, ChunkType, Period, SubtitleUnit
from study_content_opt.material_editing.models import LinePatchRecord

Placement = Literal["before_all", "within_period", "after_all"]
InputScope = Literal["single_period", "all_periods"]
CompositionMode = Literal["compose_into_article", "preserve_as_interactive_block"]
SectionRole = Literal[
    "orientation",
    "exposition",
    "reasoning",
    "procedure",
    "application",
    "clarification",
    "synthesis",
]
ContributionRole = Literal[
    "mainline",
    "supplement",
    "clarification",
    "example",
    "rhetorical_check",
    "transition",
]
SectionEmphasisLevel = Literal["high", "normal", "low", "administrative"]
SectionEvidenceStrength = Literal["strong", "medium", "weak"]
SectionExpansionBudget = Literal["full", "normal", "concise", "one_paragraph", "skip"]
AdaptiveBlockPlacement = Literal[
    "inside_section",
    "between_sections",
    "period_supplement",
    "derived_section",
]
InteractionType = Literal[
    "faq",
    "quiz",
    "drawing_explanation",
    "rhetorical_check",
]


class ContentCore(BaseModel):
    """稳定内容内核对象。

    作用：
        以零策略决策的方式承载 segmentation 和 slide_processing 的稳定输出，
        回答“教什么”这一层问题。

    关键输入输出：
        输入由图状态中的 period/chunk 两类稳定对象组成，
        其中 slide 数据通过 `period.slide_units` 间接可达，
        输出为策略编排和执行阶段共享的统一内容视图。

    调用场景：
        `build_content_core()` 节点构造后写入图状态，后续编排器与渲染器都会消费。
    """

    periods: list[Period] = Field(default_factory=list)
    chunks: list[Chunk] = Field(default_factory=list)


class ChunkBrief(BaseModel):
    """chunk 摘要对象。

    作用：
        为策略层提供轻量级 chunk 视图，避免把完整 chunk 对象直接暴露给所有 prompt。

    调用场景：
        单 period 和全局策略上下文都会使用该对象组织摘要信息。
    """

    chunk_id: str
    chunk_type: ChunkType
    summary: str


class ContentBriefs(BaseModel):
    """period 级摘要对象。

    作用：
        聚合同一个 period 的主题摘要和 chunk 摘要，作为策略输入的最小必要信息。

    调用场景：
        `SinglePeriodStrategyContext` 和 `PeriodBrief` 共用该抽象。
    """

    period_summary: str
    chunk_summaries: list[ChunkBrief] = Field(default_factory=list)


class SectionPlanningSubtitleReference(BaseModel):
    """section planner 可引用字幕候选。

    作用：
        暴露 planner 判断 section 边界与选取 provenance 所需的字幕证据，
        避免额外再传一份拼接后的原始字幕全文。

    调用场景：
        `SectionPlanningContext` 中按 period 顺序携带，供 section planner
        在生成 `source_subtitle_ids` 时基于原始字幕内容选择合法来源。
    """

    subtitle_id: str
    start_ts: float
    end_ts: float
    text: str


class SectionPlanningSlideReference(BaseModel):
    """section planner 可引用 PPT 候选。

    作用：
        暴露 planner 判断 section 边界与选取 provenance 所需的课件证据，
        避免额外再传普通课件参考块或面向用户的逐页解说。

    调用场景：
        `SectionPlanningContext` 中按 period 关联 slide 顺序携带，
        供 section planner 在生成 `source_slide_ids` 时基于课件内容选择合法来源。
    """

    slide_id: str
    page_index: int
    slide_type: str = "other"
    extracted_text: str = ""
    vlm_summary: str = ""
    visual_entities: list[str] = Field(default_factory=list)
    formula_notes: list[str] = Field(default_factory=list)


class SectionPlanningContext(BaseModel):
    """period section planner 专用上下文。

    作用：
        把 base section planning 与普通策略生成上下文分离，只携带规划所需
        的 period 元信息、摘要和合法来源候选。

    调用场景：
        `build_period_section_plan()` 构造 planner prompt 时使用，避免复用
        `SinglePeriodStrategyContext` 时把原始字幕、课件参考或展示层解释带入。
    """

    period: Period
    content_briefs: ContentBriefs
    subtitle_references: list[SectionPlanningSubtitleReference] = Field(default_factory=list)
    slide_references: list[SectionPlanningSlideReference] = Field(default_factory=list)


class PlannedSection(BaseModel):
    """period 内稳定 base section 规划项。

    作用：
        表示完成某个 period 学习目标过程中的一个主线锚点，
        由 section planner 在普通策略填充前生成。

    核心字段含义：
        `section_id` 是稳定锚点标识；`section_role` 是粗粒度教学动作；
        `source_subtitle_ids` 与 `source_slide_ids` 记录规划时参考的合法来源范围。

    调用场景：
        策略执行上下文、section 级 composition、viewer DTO 和后续个性化层都会读取。
    """

    section_id: str
    period_id: str
    order: int
    title: str
    learning_goal: str
    section_role: SectionRole
    topic_label: str | None = None
    facets: list[str] = Field(default_factory=list)
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)
    boundary_rationale: str


class PeriodSectionPlan(BaseModel):
    """单个 period 的稳定 base section plan。

    作用：
        聚合同一 period 下的 planned sections，作为策略填充和最终组合的结构边界。

    关键输入输出：
        输入来自 section planner 的结构化输出；输出被写入图状态和最终学习材料。

    调用场景：
        `build_period_section_plan()` 生成后，普通策略、composer 和 viewer 均可复用。
    """

    period_id: str
    sections: list[PlannedSection] = Field(default_factory=list)


class SectionEmphasisReview(BaseModel):
    """单个 planned section 的强调度与展开预算审校结果。

    作用：
        在策略执行前表达老师对该 section 的强调程度、证据强度和允许展开边界，
        防止弱证据内容被多个策略共同放大。

    核心字段含义：
        `emphasis_level` 表示教学主线价值；`evidence_strength` 表示来源支撑强度；
        `expansion_budget` 表示允许的展开档位；策略列表用于限制具体 contribution 落点。

    调用场景：
        `review_period_section_emphasis()` 生成后，策略 prompt、contribution 过滤器
        和最终学习材料诊断字段都会读取。
    """

    period_id: str
    section_id: str
    emphasis_level: SectionEmphasisLevel = "normal"
    evidence_strength: SectionEvidenceStrength = "medium"
    expansion_budget: SectionExpansionBudget = "normal"
    allowed_strategy_names: list[str] = Field(default_factory=list)
    disallowed_strategy_names: list[str] = Field(default_factory=list)
    rationale: str = ""
    warnings: list[str] = Field(default_factory=list)
    clamp_reasons: list[str] = Field(default_factory=list)


class PeriodSectionEmphasisPlan(BaseModel):
    """单个 period 的 section emphasis budget review。

    作用：
        聚合同一 period 内每个 planned section 的审校结果，
        作为 period 策略分配之后、section contribution 生成与过滤之前的预算契约。

    关键输入输出：
        输入来自 `period_section_emphasis_review` LLM 调用和保守兜底规则；
        输出写入图状态与最终 `learning_material.json` 诊断字段。

    调用场景：
        策略执行上下文、composer 前过滤器和渲染落盘阶段都会使用。
    """

    period_id: str
    sections: list[SectionEmphasisReview] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class PeriodBrief(BaseModel):
    """跨 period 浏览对象。

    作用：
        让 `all_periods` 策略能够按统一格式浏览每个 period 的元信息与摘要。

    调用场景：
        `AllPeriodsStrategyContext` 中逐项持有。
    """

    period: Period
    content_briefs: ContentBriefs


class SinglePeriodStrategyContext(BaseModel):
    """单 period 策略上下文。

    作用：
        为逐 period 执行的教学策略提供该 period 的元信息、摘要、
        可选原始字幕、slide 图片开关标记以及已生成的 baseline 片段。

    调用场景：
        `input_scope == "single_period"` 的策略在执行时消费该对象。
    """

    period: Period
    content_briefs: ContentBriefs
    raw_transcript: str | None = None
    subtitle_units: list[SubtitleUnit] = Field(default_factory=list)
    include_slide_images: bool = False
    section_plan: PeriodSectionPlan | None = None
    section_emphasis_plan: PeriodSectionEmphasisPlan | None = None
    baseline_fragments: list[StrategyFragment] = Field(default_factory=list)


class AllPeriodsStrategyContext(BaseModel):
    """全局策略上下文。

    作用：
        为跨 period 执行的教学策略提供整门课的 period 摘要视图。

    调用场景：
        `input_scope == "all_periods"` 的策略在执行时消费该对象。
    """

    period_briefs: list[PeriodBrief] = Field(default_factory=list)


StrategyContext = SinglePeriodStrategyContext | AllPeriodsStrategyContext


class StrategyExclusion(BaseModel):
    """策略排除诊断记录。

    作用：
        记录编排阶段被 LLM-A 排除的 period-strategy 组合及其原因，
        方便后续排查为什么某个 period 没有执行某个策略。

    调用场景：
        `normalize_strategy_plan()` 在应用有效排除项后写入图状态或学习材料诊断信息。
    """

    period_id: str
    strategy_name: str
    reason: str


class StrategyInclusion(BaseModel):
    """可选策略启用诊断记录。

    作用：
        记录编排阶段被 LLM-A 主动启用的 optional period-strategy 组合及其原因，
        方便后续排查为什么某个默认关闭的策略进入了执行计划。

    调用场景：
        `normalize_strategy_plan()` 在应用有效 inclusion 后写入图状态或学习材料诊断信息。
    """

    period_id: str
    strategy_name: str
    reason: str


class StrategyPlan(BaseModel):
    """策略编排结果对象。

    作用：
        统一描述逐 period 策略分配、全局策略分配和 inclusion/exclusion 诊断信息，
        避免把不同策略作用域硬塞进同一张表。

    调用场景：
        `orchestrate_strategies()` 节点产出后，`execute_strategies()` 节点据此执行策略。
    """

    period_strategy_map: dict[str, list[str]] = Field(default_factory=dict)
    global_strategy_names: list[str] = Field(default_factory=list)
    period_exclusions: list[StrategyExclusion] = Field(default_factory=list)
    period_inclusions: list[StrategyInclusion] = Field(default_factory=list)


class FAQStructuredPayload(BaseModel):
    """FAQ 结构化载荷对象。

    作用：
        为 FAQ 这类交互式策略提供稳定的机器可读问答结构，
        便于 viewer 在 cite companion 中直接渲染问题和答案。

    调用场景：
        FAQ 策略执行完成后写入 `StrategyFragment.structured_payload`，
        viewer DTO 适配层再把该结构透传给前端。
    """

    kind: Literal["faq"] = "faq"
    question: str
    answer: str


class QuizOptionPayload(BaseModel):
    """Quiz 选项结构化载荷对象。

    作用：
        表达单选小问中的一个可选答案，供前端稳定渲染和判题。

    调用场景：
        `QuizQuestionPayload.options` 持有该对象列表，viewer 直接透传给练习卡组件。
    """

    option_id: str
    text: str


class QuizQuestionPayload(BaseModel):
    """Quiz 小问结构化载荷对象。

    作用：
        表达练习卡中一个可独立作答、独立反馈的单选小问。

    调用场景：
        Quiz 策略执行完成后写入 `QuizStructuredPayload.questions`，
        前端练习卡按小问粒度维护作答状态。
    """

    question_id: str
    question_type: Literal["single_choice"] = "single_choice"
    prompt: str
    options: list[QuizOptionPayload] = Field(min_length=2)
    correct_option_id: str
    hint: str | None = None
    explanation: str

    @model_validator(mode="after")
    def validate_correct_option(self) -> QuizQuestionPayload:
        """校验正确答案必须来自当前小问的选项列表。"""

        option_ids = {item.option_id for item in self.options}
        if self.correct_option_id not in option_ids:
            raise ValueError("correct_option_id must match one of the option ids.")
        return self


class QuizStructuredPayload(BaseModel):
    """Quiz 结构化载荷对象。

    作用：
        为 period 内练习卡提供稳定的机器可读题目、答案、提示和解析。

    调用场景：
        Quiz 策略执行完成后写入 `StrategyFragment.structured_payload`，
        viewer 再把该结构透传给 period interactive block。
    """

    kind: Literal["quiz"] = "quiz"
    title: str
    purpose: str | None = None
    questions: list[QuizQuestionPayload] = Field(min_length=1, max_length=4)


StructuredPayload = FAQStructuredPayload | QuizStructuredPayload


class AdaptivePeriodBlock(BaseModel):
    """period 内非破坏性补充或交互 block。

    作用：
        承载 FAQ、quiz、drawing explanation、个性化澄清、derived section 等
        不应直接改写 base section plan 的内容。

    核心字段含义：
        `placement` 决定挂载位置；`interaction_type` 标记交互类型；
        `is_derived` 用于区分 derived section 与普通 base section。

    调用场景：
        composition 阶段从交互型策略片段或后续个性化层生成，viewer 按 placement 渲染。
    """

    block_id: str
    period_id: str
    placement: AdaptiveBlockPlacement
    purpose: str
    content: str
    anchor_section_id: str | None = None
    insertion_after_section_id: str | None = None
    insertion_before_section_id: str | None = None
    base_section_ids: list[str] = Field(default_factory=list)
    interaction_type: InteractionType | None = None
    is_derived: bool = False
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)
    source_fragment_ids: list[str] = Field(default_factory=list)


class StrategySubtitleProvenance(BaseModel):
    """fragment 字幕来源快照对象。

    作用：
        保存单个 fragment 实际引用的字幕明细，
        让最终产物和 viewer 都能展示稳定的字幕来源，而不依赖外部字幕文件。

    调用场景：
        普通策略 fragment 在 provenance 校验通过后写入该对象，
        cite 弹窗读取该对象展示字幕原文与时间范围。
    """

    subtitle_id: str
    start_ts: float
    end_ts: float
    text: str


class StrategySlideProvenance(BaseModel):
    """fragment PPT 来源快照对象。

    作用：
        保存单个 fragment 实际引用的 PPT 页明细，
        让最终产物和 viewer 都能展示 slide 来源，而不需要再回查原始对齐状态。

    调用场景：
        普通策略 fragment 在 provenance 校验通过后写入该对象，
        cite 弹窗读取该对象展示页码与文字摘要。
    """

    slide_id: str
    page_index: int
    vlm_summary: str = ""
    extracted_text: str = ""
    visual_entities: list[str] = Field(default_factory=list)
    formula_notes: list[str] = Field(default_factory=list)


class SectionContribution(BaseModel):
    """策略对某个 planned section 的填充内容。

    作用：
        把原先 period 级 fragment 转换为可按 section 局部组合的策略贡献。

    核心字段含义：
        `section_id` 指向目标 planned section；`contribution_role` 表示贡献在 section
        中的主要作用；`source_fragment_ids` 保留与旧 fragment/cite 的追踪链路。

    调用场景：
        策略执行层产出或兼容适配后写入，section composer 按 `section_id` 读取。
    """

    contribution_id: str
    period_id: str
    section_id: str
    strategy_name: str
    contribution_role: ContributionRole = "mainline"
    content: str
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)
    source_subtitles: list[StrategySubtitleProvenance] = Field(default_factory=list)
    source_slides: list[StrategySlideProvenance] = Field(default_factory=list)
    source_fragment_ids: list[str] = Field(default_factory=list)


class RawMaterialSubtitleExplanation(BaseModel):
    """原始字幕解释单元对象。

    作用：
        为单条原始字幕补充稳定的解释文本或 omission 原因，
        作为原始资料解释层中最小的可引用单元。

    调用场景：
        原始资料解释层生成后写入 `RawMaterialPeriodExplanation.subtitle_explanations`，
        viewer 在 cite companion 中按 `subtitle_id` 读取该对象。
    """

    subtitle_id: str
    start_ts: float
    end_ts: float
    raw_text: str
    explanation: str | None = None
    omission_reason: str | None = None


class RawMaterialPeriodExplanation(BaseModel):
    """period 级原始资料解释对象。

    作用：
        聚合同一个 period 的字幕解释单元，并保存可直接展示的 companion 视图内容。

    调用场景：
        assembly 在落盘前把每个 period 的原始资料解释写入该对象，
        viewer 详情接口再按 `period_id` 透传到前端。
    """

    period_id: str
    subtitle_explanations: list[RawMaterialSubtitleExplanation] = Field(default_factory=list)
    companion_content: str | None = None


class RawMaterialExplanationLayer(BaseModel):
    """原始资料解释层对象。

    作用：
        独立承载字幕 explanation units 与 period companion 视图输入，
        与正文策略层、最终正文 section 和 period metadata 统计口径解耦。

    调用场景：
        `build_raw_material_explanation_layer()` 产出后写入图状态，
        `render_artifacts()` 落盘到最终学习材料对象。
    """

    periods: list[RawMaterialPeriodExplanation] = Field(default_factory=list)


class CourseOverview(BaseModel):
    """课程梗概层对象。

    作用：
        独立承载整门课的学习目标、路线图、核心概念、重点难点和前置知识，
        避免这类全局背景继续作为普通策略片段参与正文编排。

    核心字段含义：
        `content` 是可直接展示和供 system_b 使用的自然语言梗概；
        `source_period_ids` 记录本次梗概覆盖的 period 范围；
        `generated_at` 记录固定节点生成该梗概的时间。

    调用场景：
        `build_course_overview_layer()` 生成后写入图状态，
        `render_artifacts()` 固化到最终学习材料对象。
    """

    content: str
    source_period_ids: list[str] = Field(default_factory=list)
    generated_at: str


class StrategyFragment(BaseModel):
    """策略片段对象。

    作用：
        表示单个教学策略生成的一段可组合内容，是第二层到第三层之间的标准交接格式。

    调用场景：
        策略执行层产出后，由 `compose_fragments()` 节点统一整合。
    """

    cite_id: str | None = None
    strategy_name: str
    period_id: str | None = None
    content_type: str
    source_tag: str | None = None
    content: str
    target_section_id: str | None = None
    contribution_role: ContributionRole | None = None
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)
    source_subtitles: list[StrategySubtitleProvenance] = Field(default_factory=list)
    source_slides: list[StrategySlideProvenance] = Field(default_factory=list)
    structured_payload: StructuredPayload | None = None
    composition_mode: CompositionMode = "compose_into_article"


class CitationSpan(BaseModel):
    """最终段落中的引用区间对象。

    作用：
        表示清洗掉 cite 标记后的正文中，一个连续文本区间对应了哪些来源 id，
        让后端和前端都可以基于结构化结果处理 provenance。

    调用场景：
        `compose_fragments()` 在解析 LLM 输出中的 cite 语法后生成该对象，
        渲染层和调试视图读取该对象完成来源展示。
    """

    start: int
    end: int
    cite_ids: list[str] = Field(default_factory=list)


class ComposedSection(BaseModel):
    """最终段落对象。

    作用：
        表示已经完成机械归组和结构性润色的最终内容段落，
        是渲染层直接消费的统一对象。
        `source_subtitle_ids` 与 `source_slide_ids` 表示该 section 覆盖的原始资料范围；
        `source_fragment_ids` 表示正文 cite 实际引用的策略 fragment，二者语义不同。

    调用场景：
        `compose_fragments()` 产出后写入图状态，渲染层遍历该对象生成 JSON 与 Markdown。
    """

    section_id: str
    placement: Placement
    period_id: str | None = None
    order: int
    content: str
    content_with_cite: str | None = None
    fused: bool
    source_strategy: str | None = None
    source_tag: str | None = None
    content_type: str | None = None
    planned_section_id: str | None = None
    section_role: SectionRole | None = None
    learning_goal: str | None = None
    citation_spans: list[CitationSpan] = Field(default_factory=list)
    source_subtitle_ids: list[str] = Field(default_factory=list)
    source_slide_ids: list[str] = Field(default_factory=list)
    source_fragment_ids: list[str] = Field(default_factory=list)
    source_contribution_ids: list[str] = Field(default_factory=list)
    source_strategies: list[str] = Field(default_factory=list)
    source_tags: list[str] = Field(default_factory=list)


class PeriodMetadata(BaseModel):
    """period 级派生元数据对象。

    作用：
        承载最终学习材料在单个 period 维度上的派生统计，
        让 viewer 和后续下游系统都能复用同一份指标结果。

    调用场景：
        `render_artifacts()` 在 learning material 落盘前构造该对象，
        webapp 读取产物后再按 `period_id` 透传给 `ViewerPeriod`。
    """

    period_id: str
    actual_duration_seconds: float
    output_text_unit_count: int
    estimated_duration_seconds: float
    text_count_method: str
    duration_estimation_method: str


class LearningMaterial(BaseModel):
    """最终学习材料对象。

    作用：
        聚合内容内核、策略编排、策略片段和最终段落，
        作为系统 A 新版 assembly 阶段的主输出对象。

    调用场景：
        `render_artifacts()` 节点在落盘前构造该对象，并作为最终状态返回给调用方。
    """

    material_id: str
    title: str
    course_scope: CourseScope | None = None
    content_core: ContentCore
    strategy_plan: StrategyPlan
    fragments: list[StrategyFragment] = Field(default_factory=list)
    period_section_plans: list[PeriodSectionPlan] = Field(default_factory=list)
    period_section_emphasis_plans: list[PeriodSectionEmphasisPlan] = Field(
        default_factory=list
    )
    section_contributions: list[SectionContribution] = Field(default_factory=list)
    adaptive_period_blocks: list[AdaptivePeriodBlock] = Field(default_factory=list)
    sections: list[ComposedSection] = Field(default_factory=list)
    line_patches: list[LinePatchRecord] = Field(default_factory=list)
    course_overview: CourseOverview | None = None
    raw_material_explanation_layer: RawMaterialExplanationLayer | None = None
    period_metadata: list[PeriodMetadata] = Field(default_factory=list)
    source_coverage: dict[str, int | float] = Field(default_factory=dict)
    generation_warnings: list[str] = Field(default_factory=list)
    generation_metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)

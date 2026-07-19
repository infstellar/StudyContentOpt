"""System B 自动概念图 planner schema 与 prompt 模块。

作用：
    定义 `system_b_concept_image_enrichment_planner` 的结构化输出、工具参数约束、
    预算后处理和 prompt 构造规则。

调用场景：
    System B enrichment service 调用 LLM planner 前后使用；测试也复用这些模型来
    保证 planner 与 executor 看到同一套工具协议。
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from study_content_opt.material_editing.line_snapshot import split_lines_preserving_empty
from study_content_opt.prompts.structured_output_examples import (
    render_structured_output_example,
)
from study_content_opt.system_b.material_enrichment import EffectiveLearningMaterial
from study_content_opt.system_b.models import SystemBValidationIssue

_LOCAL_PATH_PATTERN = re.compile(
    r"(/home/|/tmp/|[A-Za-z]:\\|data:image/|base64,)",
    re.IGNORECASE,
)


class DrawConceptImageTarget(BaseModel):
    """自动概念图插入锚点。

    作用：
        描述 planner 想要围绕 effective latest projection 中哪一行插入图片。

    核心字段含义：
        `period_id` 和 `section_id` 锁定正文位置；
        `start_line`/`end_line` 第一版必须是同一行。

    调用场景：
        planner structured output、executor target 校验和 prompt line snapshot 摘要使用。
    """

    period_id: str
    section_id: str
    start_line: int
    end_line: int

    @model_validator(mode="after")
    def validate_single_line_target(self) -> DrawConceptImageTarget:
        """校验第一版绘图 action 只能锚定单行。"""

        if self.start_line < 1 or self.end_line < 1:
            raise ValueError("draw_concept_image target line must be >= 1.")
        if self.start_line != self.end_line:
            raise ValueError("draw_concept_image target must be a single line.")
        return self


class ConceptImagePlannerLine(BaseModel):
    """planner 可见的 effective projection 单行快照。"""

    period_id: str
    section_id: str
    line_number: int
    text: str


class SystemBConceptImagePlannerContext(BaseModel):
    """System B 自动概念图 planner 上下文。

    作用：
        汇总 material identity、base fingerprint、period 元信息、effective line snapshot、
        学习者画像摘要、已有图片摘要和已有 overlay 摘要。

    调用场景：
        service 调用 planner provider 前构造，确保 planner 与 viewer 共用同一 projection。
    """

    material_key: str
    base_material_fingerprint: str
    period_id: str
    period_title: str
    effective_line_snapshot: list[ConceptImagePlannerLine] = Field(default_factory=list)
    learner_profile_summary: str | None = None
    existing_image_summary: str = ""
    existing_overlay_summary: str = ""


class DrawConceptImageAction(BaseModel):
    """System B 自动概念图绘制 action。

    作用：
        表示 planner 请求 executor 生成一张 AI 新画解释图/概念图并插入正文。

    核心字段含义：
        `tool_name` 固定为 `draw_concept_image`；`op` 只能前插或后插；
        prompt/caption/purpose/context 字段只描述画图需求，不允许携带最终 URL 或路径。

    调用场景：
        planner 输出校验、预算裁剪和 executor 转换为 LinePatchRequest 时使用。
    """

    model_config = ConfigDict(extra="forbid")

    tool_name: Literal["draw_concept_image"]
    op: Literal["insert_before", "insert_after"]
    target: DrawConceptImageTarget
    match_text: str
    reason: str = ""
    drawing_prompt: str
    caption: str
    learning_purpose: str
    context_summary: str

    @field_validator(
        "match_text",
        "reason",
        "drawing_prompt",
        "caption",
        "learning_purpose",
        "context_summary",
    )
    @classmethod
    def reject_local_paths_and_binary_payloads(cls, value: str) -> str:
        """拒绝 planner 参数携带本地路径、base64 或图片数据。"""

        stripped = value.strip()
        if not stripped:
            raise ValueError("draw_concept_image text fields must not be blank.")
        if _LOCAL_PATH_PATTERN.search(stripped):
            raise ValueError("draw_concept_image action must not contain local paths or base64.")
        return stripped


class SystemBConceptImageEnrichmentPlan(BaseModel):
    """System B 自动概念图 planner 输出。

    作用：
        承载按 planner 顺序排列的 draw actions 和后处理 diagnostics。

    调用场景：
        `system_b_concept_image_enrichment_planner` structured output 解析和 executor
        预算裁剪后继续传递使用。
    """

    actions: list[DrawConceptImageAction] = Field(default_factory=list)
    validation_issues: list[SystemBValidationIssue] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def wrap_bare_action_list(cls, data: object) -> object:
        """兼容模型或旧缓存偶发返回的裸 action 数组。"""

        if isinstance(data, list):
            return {"actions": data}
        return data


def enforce_concept_image_budget(
    plan: SystemBConceptImageEnrichmentPlan,
    *,
    max_per_period: int = 3,
) -> SystemBConceptImageEnrichmentPlan:
    """按第一版预算裁剪自动概念图 action。

    作用：
        保留 planner 顺序，强制每个 period 最多 3 张；被裁剪 action 记录
        diagnostics，方便后端日志定位。

    关键输入输出：
        输入为 planner plan 和预算；输出为裁剪后的 plan。

    调用场景：
        executor 执行 draw_concept_image 前调用，确保成本和阅读节奏受控。
    """

    kept: list[DrawConceptImageAction] = []
    issues = list(plan.validation_issues)
    period_counts: dict[str, int] = {}
    for action in plan.actions:
        period_id = action.target.period_id
        if period_counts.get(period_id, 0) >= max_per_period:
            issues.append(
                SystemBValidationIssue(
                    code="period_image_budget_exceeded",
                    message=f"period {period_id} exceeds concept image budget.",
                    period_id=period_id,
                    section_id=action.target.section_id,
                    tool_name=action.tool_name,
                )
            )
            continue
        kept.append(action)
        period_counts[period_id] = period_counts.get(period_id, 0) + 1
    return SystemBConceptImageEnrichmentPlan(
        actions=kept,
        validation_issues=issues,
    )


def build_concept_image_enrichment_prompt(
    *,
    material_key: str,
    base_material_fingerprint: str,
    period_id: str,
    period_title: str,
    effective_line_snapshot: list[DrawConceptImageTarget | ConceptImagePlannerLine],
    existing_image_summary: str,
    existing_overlay_summary: str,
    learner_profile_summary: str | None = None,
) -> str:
    """构造 System B 自动概念图 planner prompt。

    作用：
        明确 planner 只能输出 `draw_concept_image` 计划，不直接修改正文、不编造 URL、
        不输出 `insert_ppt_slide`，并把图片数量预算写进提示词。

    关键输入输出：
        输入为材料身份、period 元信息、effective line snapshot 和已有图片摘要；
        输出为可交给 structured output LLM 的中文 prompt。

    调用场景：
        System B concept image enrichment service 发起 planner 调用时使用。
    """

    line_snapshot_text = "\n".join(
        (
            f"- period={target.period_id}, section={target.section_id}, "
            f"line={getattr(target, 'start_line', getattr(target, 'line_number', '?'))}"
            f"{': ' + target.text if isinstance(target, ConceptImagePlannerLine) else ''}"
        )
        for target in effective_line_snapshot
    )
    learner_text = learner_profile_summary or "未提供学习者画像摘要。"
    output_example = render_structured_output_example(
        title="结构化输出格式示例",
        payload={
            "actions": [
                {
                    "tool_name": "draw_concept_image",
                    "op": "insert_after",
                    "target": {
                        "period_id": "period_fake_example",
                        "section_id": "section_fake_example",
                        "start_line": 1,
                        "end_line": 1,
                    },
                    "match_text": "示例锚点文本，真实输出必须来自 line snapshot。",
                    "reason": "该处适合用新画概念图解释关系。",
                    "drawing_prompt": "画一张中文概念图，说明当前材料中的示例关系。",
                    "caption": "示例概念图",
                    "learning_purpose": "帮助学习者建立当前概念的结构化理解。",
                    "context_summary": "当前 section 正在解释示例概念。",
                }
            ],
        },
        empty_payload={"actions": []},
        empty_result_note="如果无需自动概念图，必须保留对象外壳并返回空 actions 列表。",
        extra_notes=(
            "必须返回一个 JSON 对象，顶层不要返回裸数组。",
            "顶层字段使用 actions；不要把 action 列表直接作为最终输出。",
        ),
    )
    return (
        "你是 System B 的自动概念图增强 planner。你的任务是基于当前 effective "
        "projection，判断是否需要生成 AI 新画的解释图/概念图。\n"
        "你只能输出 draw_concept_image 工具计划；不要直接改写正文，不要编造图片 URL，"
        "不要携带本地路径或 base64。\n"
        "PPT 插入由 System A 的 ppt_line_insertion planner 负责；这里不要输出 "
        "insert_ppt_slide，也不要复制或改写 PPT 截图。\n"
        "自动解释图是稀缺资源：每个 period 建议 1-2 张，最多 3 张；"
        "如果已有 PPT 或图片已经解释清楚，就跳过。\n\n"
        f"material_key: {material_key}\n"
        f"base_material_fingerprint: {base_material_fingerprint}\n"
        f"period_id: {period_id}\n"
        f"period_title: {period_title}\n\n"
        f"## 学习者画像摘要\n{learner_text}\n\n"
        f"## 已有图片/PPT 摘要\n{existing_image_summary}\n\n"
        f"## 已有 System B overlay 摘要\n{existing_overlay_summary}\n\n"
        f"## 可用 effective line snapshot\n{line_snapshot_text or '无可用行。'}\n\n"
        f"{output_example}"
    )


def build_concept_image_planner_context(
    *,
    effective_material: EffectiveLearningMaterial,
    period_id: str,
    learner_profile_summary: str | None = None,
) -> SystemBConceptImagePlannerContext:
    """从统一 effective projection 构造 planner 上下文。

    作用：
        让 System B planner 看到 viewer 当前可见的所有 patch 叠加结果，并提供已有
        PPT/图片与 overlay 摘要，降低重复插图风险。

    关键输入输出：
        输入为 unified effective material 和 period_id；输出为 planner context。

    调用场景：
        System B enrichment service 调用 planner provider 前使用。
    """

    period_title = ""
    for period in effective_material.base_material.content_core.periods:
        if period.period_id == period_id:
            period_title = period.title
            break
    lines: list[ConceptImagePlannerLine] = []
    image_lines: list[str] = []
    for section in effective_material.projection.sections:
        if section.period_id != period_id:
            continue
        source_lines = (
            [(line.line_number, line.text) for line in section.line_snapshots]
            if section.line_snapshots
            else list(enumerate(split_lines_preserving_empty(section.content), start=1))
        )
        for line_number, text in source_lines:
            lines.append(
                ConceptImagePlannerLine(
                    period_id=section.period_id,
                    section_id=section.section_id,
                    line_number=line_number,
                    text=text,
                )
            )
            if "![" in text:
                image_lines.append(f"{section.section_id}:L{line_number}: {text}")
    overlay = effective_material.overlay
    overlay_count = len(overlay.line_patches) if overlay is not None else 0
    asset_count = len(overlay.generated_assets) if overlay is not None else 0
    return SystemBConceptImagePlannerContext(
        material_key=effective_material.material_key,
        base_material_fingerprint=effective_material.base_material_fingerprint,
        period_id=period_id,
        period_title=period_title or period_id,
        effective_line_snapshot=lines,
        learner_profile_summary=learner_profile_summary,
        existing_image_summary="\n".join(image_lines) or "当前 period 未发现已有 Markdown 图片。",
        existing_overlay_summary=(
            f"System B overlay patches: {overlay_count}; generated assets: {asset_count}."
        ),
    )

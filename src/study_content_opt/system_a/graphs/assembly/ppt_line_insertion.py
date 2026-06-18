"""PPT 正文行级插入适配模块。

作用：
    把 LLM 生成的 PPT 插入计划转换为共享 line patch 请求，
    并提供 PPT 候选过滤、URL 构造和后续 System A 节点接入所需的轻量工具。

调用场景：
    assembly graph 在最终 section composition 后、artifact 渲染前调用本模块。
"""

from __future__ import annotations

from dataclasses import dataclass

from study_content_opt.domain.models import SlideUnit, SlideVisualContentType
from study_content_opt.material_editing import (
    LinePatchMatch,
    LinePatchPayload,
    LinePatchRequest,
    LinePatchTarget,
)
from study_content_opt.system_a.graphs.assembly.schemas import (
    LLMPPTLineInsertionResponse,
)
from study_content_opt.system_a.graphs.assembly.models import LearningMaterial
from study_content_opt.material_editing.service import MaterialLinePatchService


@dataclass(frozen=True)
class PPTLineSnapshot:
    """PPT 插入阶段暴露给 LLM 的正文行快照。

    作用：
        用 period-section-line 坐标描述最终正文中的一个可插入锚点。

    调用场景：
        System A 在 `compose_fragments` 后构造 period-local prompt 时使用。
    """

    period_id: str
    section_id: str
    line_number: int
    text: str


@dataclass(frozen=True)
class PPTInsertionSlideCandidate:
    """PPT 插入阶段暴露给 LLM 的单页候选 PPT。

    作用：
        汇总 slide 摘要、类型、视觉信号和可访问图片 URL，
        让 LLM 只判断插入位置而不再判断 period 归属。

    调用场景：
        `insert_ppt_line_patches()` 按 period 构造 LLM 输入时使用。
    """

    slide_id: str
    page_index: int
    slide_type: str
    visual_content_type: str
    image_url: str
    summary: str
    extracted_text: str
    visual_entities: list[str]
    formula_notes: list[str]


@dataclass(frozen=True)
class PPTPeriodInsertionContext:
    """单个 period 的 PPT 插入 LLM 上下文。

    作用：
        同时携带当前 period 的最终正文行快照和已归属该 period 的 PPT 候选。

    调用场景：
        prompt 构造、缓存签名和单元测试诊断。
    """

    period_id: str
    period_title: str
    period_teaching_goal: str
    line_snapshots: list[PPTLineSnapshot]
    slide_candidates: list[PPTInsertionSlideCandidate]


_LOW_VALUE_SLIDE_TYPES = frozenset(
    {
        "agenda",
        "cover",
        "directory",
        "index",
        "intro",
        "opening",
        "other",
        "outline",
        "separator",
        "title",
        "transition",
    }
)


def is_low_value_slide(slide: SlideUnit) -> bool:
    """判断 slide 是否默认不适合插入正文。

    作用：
        过滤标题页、目录页、过渡页和其他低信息页，避免正文流被弱相关 PPT 打断。

    关键输入输出：
        输入为单页 `SlideUnit`；输出为是否应默认跳过。

    调用场景：
        构造 PPT 插入候选列表前调用。
    """

    slide_type = slide.slide_type.strip().lower()
    if slide_type in _LOW_VALUE_SLIDE_TYPES:
        return True
    has_visual_signal = slide.visual_content_type == SlideVisualContentType.GRAPHIC_RICH
    has_formula_signal = bool(slide.formula_notes)
    has_summary_signal = bool(slide.vlm_summary.strip() or slide.extracted_text.strip())
    return not (has_visual_signal or has_formula_signal or has_summary_signal)


def convert_ppt_insertions_to_patch_requests(
    response: LLMPPTLineInsertionResponse,
) -> list[LinePatchRequest]:
    """把 PPT 插入结构化响应转换为 line patch 请求。

    作用：
        将 LLM 的 `insert_before` / `insert_after` 计划映射到共享编辑服务可消费的
        `LinePatchRequest`，并把 Markdown 图片内容作为 `kind="markdown"` payload。

    关键输入输出：
        输入为 `LLMPPTLineInsertionResponse`；输出为有序 patch 请求列表。

    调用场景：
        PPT 插入节点获得 LLM 结构化输出后、构建 patch batch 前调用。
    """

    requests: list[LinePatchRequest] = []
    for insertion in response.insertions:
        requests.append(
            LinePatchRequest(
                op=insertion.op,
                target=LinePatchTarget(
                    period_id=insertion.target.period_id,
                    section_id=insertion.target.section_id,
                    start_line=insertion.target.start_line,
                    end_line=insertion.target.end_line,
                ),
                match=LinePatchMatch(text=insertion.match_text),
                payload=LinePatchPayload(
                    kind="markdown",
                    content=insertion.markdown,
                    slide_id=insertion.slide_id,
                    metadata={
                        "slide_url": insertion.slide_url,
                        "reason": insertion.reason,
                    },
                ),
            )
        )
    return requests


def apply_ppt_insertions_to_current_snapshot(
    *,
    material: LearningMaterial,
    response: LLMPPTLineInsertionResponse,
    service: MaterialLinePatchService | None = None,
) -> list[LinePatchRequest]:
    """把 PPT 插入响应对齐到当前快照文本。

    作用：
        LLM 只负责决定插入位置和图片选择，`match_text` 由当前最新投影中的真实行文本回填，
        以避免模型摘抄漂移导致整批 patch 被拒绝。

    关键输入输出：
        输入为学习材料和结构化插入响应；输出为可直接构建 batch 的 patch 请求列表。

    调用场景：
        `insert_ppt_line_patches()` 在构造 batch 前调用。
    """

    patch_service = service or MaterialLinePatchService()
    projection = patch_service.build_latest_projection(material)
    section_lookup = {section.section_id: section for section in projection.sections}
    requests: list[LinePatchRequest] = []
    for insertion in response.insertions:
        section = section_lookup.get(insertion.target.section_id)
        if section is None:
            raise ValueError(
                f"section is not available in latest projection: section_id={insertion.target.section_id}"
            )
        start_idx = insertion.target.start_line - 1
        end_idx = insertion.target.end_line - 1
        if start_idx < 0 or end_idx >= len(section.line_snapshots):
            raise ValueError(
                "target lines are outside latest projection: "
                f"section_id={insertion.target.section_id}, "
                f"start_line={insertion.target.start_line}, end_line={insertion.target.end_line}"
            )
        current_text = "\n".join(
            line.text for line in section.line_snapshots[start_idx : end_idx + 1]
        )
        requests.append(
            LinePatchRequest(
                op=insertion.op,
                target=LinePatchTarget(
                    period_id=insertion.target.period_id,
                    section_id=insertion.target.section_id,
                    start_line=insertion.target.start_line,
                    end_line=insertion.target.end_line,
                ),
                match=LinePatchMatch(text=current_text),
                payload=LinePatchPayload(
                    kind="markdown",
                    content=insertion.markdown,
                    slide_id=insertion.slide_id,
                    metadata={
                        "slide_url": insertion.slide_url,
                        "reason": insertion.reason,
                    },
                ),
            )
        )
    return requests

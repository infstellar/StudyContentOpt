"""结构化输出示例渲染模块。

作用：
    集中维护结构化 LLM/VLM prompt 使用的最小 JSON 示例和统一免责声明。

调用场景：
    System A 与 System B 的 prompt 在调用结构化 schema 或要求 JSON 对象输出前，
    通过 `render_structured_output_example()` 追加字段形状示例。
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

JSONPayload = Mapping[str, Any]

STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER = (
    "示例只用于说明 JSON 外壳和字段名；真实输出必须基于当前输入。"
    "不要沿用示例中的主题、内容、id、答案或来源。"
)

PERIOD_SUMMARY_EXAMPLE: JSONPayload = {
    "summary": (
        "本段围绕示例学科中的核心概念展开，先说明概念的直观意义，"
        "再通过一个简短例子帮助学生理解它在当前课程中的作用。"
        "学生应理解该概念解决什么问题，并能区分它与相近概念的差别。"
    )
}

STRATEGY_FRAGMENT_EXAMPLE: JSONPayload = {
    "fragments": [
        {
            "content_type": "概念解释",
            "content": "### 示例概念\n这里展示一段基于当前材料生成的 Markdown 正文。",
            "source_subtitle_ids": ["sub_fake_example"],
            "source_slide_ids": ["slide_fake_example"],
        }
    ]
}

FAQ_FRAGMENT_EXAMPLE: JSONPayload = {
    "fragments": [
        {
            "content_type": "概念辨析问答",
            "question": "示例问题应该如何理解？",
            "answer": "示例答案应先给直观解释，再补充必要的专业说明。",
            "source_subtitle_ids": ["sub_fake_example"],
            "source_slide_ids": ["slide_fake_example"],
        }
    ]
}

QUIZ_FRAGMENT_EXAMPLE: JSONPayload = {
    "fragments": [
        {
            "content_type": "快速理解检查",
            "title": "示例概念快速检查",
            "purpose": "确认学生是否理解示例概念的基本含义。",
            "questions": [
                {
                    "question_id": "q_fake_1",
                    "question_type": "single_choice",
                    "prompt": "关于示例概念，哪一项说法更合适？",
                    "options": [
                        {"option_id": "A", "text": "它用于描述当前材料中的核心关系。"},
                        {"option_id": "B", "text": "它与课程内容完全无关。"},
                    ],
                    "correct_option_id": "A",
                    "hint": "先回忆它在当前 period 中承担的作用。",
                    "explanation": "A 更符合示例结构；真实题目必须依据当前课程材料重新生成。",
                }
            ],
            "source_subtitle_ids": ["sub_fake_example"],
            "source_slide_ids": ["slide_fake_example"],
        }
    ]
}

STRATEGY_PLAN_EXAMPLE: JSONPayload = {
    "period_exclusions": [
        {
            "period_id": "period_fake_example",
            "strategy_name": "quiz",
            "reason": "该 period 仅为过渡说明，缺少可用于出题的核心概念。",
        }
    ],
    "period_inclusions": [
        {
            "period_id": "period_fake_example",
            "strategy_name": "faq",
            "reason": "该 period 包含常见误区，适合用问答形式补充澄清。",
        }
    ],
    "global_strategy_names": ["overview"],
}

PERIOD_STRATEGY_PLAN_EXAMPLE: JSONPayload = {
    "period_exclusions": [
        {
            "period_id": "period_fake_example",
            "strategy_name": "quiz",
            "reason": "该 period 仅为过渡说明，缺少可用于出题的核心概念。",
        }
    ],
    "period_inclusions": [
        {
            "period_id": "period_fake_example",
            "strategy_name": "faq",
            "reason": "该 period 包含常见误区，适合用问答形式补充澄清。",
        }
    ],
}

GLOBAL_STRATEGY_PLAN_EXAMPLE: JSONPayload = {
    "global_strategy_names": ["overview"],
}

COMPOSED_SECTION_EXAMPLE: JSONPayload = {
    "sections": [
        {
            "content": "### 示例小节\n这里是融合后的 Markdown 正文，并在段落末尾保留引用。[cite:F0001]",
            "fused": True,
            "source_strategy": "statement",
            "source_tag": "statement",
            "content_type": "主线说明",
        }
    ]
}

RAW_MATERIAL_RESTATEMENT_EXAMPLE: JSONPayload = {
    "subtitle_coverages": [
        {
            "subtitle_id": "sub_fake_example",
            "explanation": "这条字幕在引入示例概念，并说明它为什么重要。",
            "omission_reason": "",
        }
    ],
    "slide_coverages": [
        {
            "slide_id": "slide_fake_example",
            "explanation": "",
            "omission_reason": "示例页仅作格式说明，真实输出需依据当前 PPT 判断。",
        }
    ],
}

RAW_MATERIAL_EXPLANATION_EXAMPLE: JSONPayload = {
    "subtitle_coverages": [
        {
            "subtitle_id": "sub_fake_example",
            "explanation": "这条字幕在解释示例概念的直观含义。",
            "omission_reason": "",
        }
    ]
}

PERIOD_SEGMENTATION_EXAMPLE: JSONPayload = {
    "periods": [
        {
            "start_subtitle_id": "sub_fake_0001",
            "end_subtitle_id": "sub_fake_0003",
            "title": "示例主题",
            "teaching_goal": "理解示例主题的核心目标。",
            "topic_tags": ["示例标签"],
            "boundary_reason": "从这里开始进入新的示例主题。",
            "confidence": 0.82,
        }
    ]
}

CHUNK_SEGMENTATION_EXAMPLE: JSONPayload = {
    "chunks": [
        {
            "start_subtitle_id": "sub_fake_0001",
            "end_subtitle_id": "sub_fake_0002",
            "chunk_type": "concept_intro",
            "micro_topic": "示例概念引入",
            "speaker_intent": "引入示例概念并说明学习目标。",
            "summary": "本 chunk 简要引入示例概念。",
        }
    ]
}

SLIDE_UNDERSTANDING_EXAMPLE: JSONPayload = {
    "vlm_summary": "本页示例 slide 介绍一个核心概念，并用项目符号列出关键关系。",
    "visual_entities": ["示例概念", "关键关系"],
    "formula_notes": ["x + y = z"],
    "slide_type": "content",
    "visual_content_type": "text_only",
    "confidence": 0.86,
}

SLIDE_ALIGNMENT_EXAMPLE: JSONPayload = {
    "alignments": [
        {
            "period_id": "period_fake_example",
            "score": 0.88,
            "evidence": "示例 slide 的标题与该 period 的教学目标一致。",
        }
    ]
}

QUESTION_ANALYSIS_EXAMPLE: JSONPayload = {
    "involved_knowledge_points": ["示例知识点"],
    "possible_blockers": ["可能混淆示例概念和相近概念"],
    "missing_knowledge": ["示例前置知识"],
    "suggested_direction": "先用当前材料中的例子解释概念，再补充必要定义。",
    "summary": "用户的问题可能反映其对示例知识点的适用条件还不够清楚。",
}

PROFILE_SUMMARY_EXAMPLE: JSONPayload = {
    "summary": "用户在 question_fake_example 中表现出对示例知识点适用条件的疑问，后续解释宜先澄清概念边界。",
    "evidence_question_ids": ["question_fake_example"],
}


def render_structured_output_example(
    *,
    title: str,
    payload: JSONPayload,
    empty_payload: JSONPayload | None = None,
    empty_result_note: str | None = None,
    extra_notes: Sequence[str] = (),
) -> str:
    """渲染结构化输出示例块。

    作用：
        输出统一标题、免责声明、可选补充约束、空结果形态和最小 JSON 示例。

    关键输入输出：
        输入为示例标题、最小 JSON payload、可选空结果 payload 与补充说明；
        输出为不包含 fenced code block 的 prompt 文本块。

    调用场景：
        各结构化 prompt 在“输出要求”附近追加该块，以降低裸文本和字段漂移风险。
    """

    lines = [f"## {title}", STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER]
    lines.extend(note.strip() for note in extra_notes if note.strip())
    if empty_payload is not None:
        if empty_result_note:
            lines.append(empty_result_note.strip())
        # 空结果形态保持单行，便于模型直接看到顶层字段应如何保留。
        lines.append("空结果形态：" f"{json.dumps(empty_payload, ensure_ascii=False)}")
    lines.append(json.dumps(payload, ensure_ascii=False, indent=2))
    return "\n\n".join(lines)

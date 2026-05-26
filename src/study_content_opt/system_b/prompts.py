"""System B 提示词构造模块。

作用：
    集中定义问题解答、单次问题分析和学习者画像汇总使用的自然语言 prompt。

调用场景：
    `LearnerProfileService` 在没有注入测试生成器时调用这些函数构造 LLM 输入。
"""

from __future__ import annotations

from study_content_opt.prompts.structured_output_examples import (
    PROFILE_SUMMARY_EXAMPLE,
    QUESTION_ANALYSIS_EXAMPLE,
    render_structured_output_example,
)
from study_content_opt.system_b.models import (
    ConversationDetail,
    QuestionAnalysis,
    QuestionContextSnapshot,
    QuestionRecord,
)


def format_snapshot_context(snapshot: QuestionContextSnapshot) -> str:
    """把冻结上下文快照格式化为 LLM 可读文本。"""

    section_lines = [
        f"- {section.section_id}: {section.content}"
        for section in snapshot.period_sections
    ]
    citation_text = ""
    if snapshot.citation_source is not None:
        citation_text = (
            "\n\n## 提问引用来源\n"
            f"cite_id: {snapshot.citation_source.cite_id}\n"
            f"strategy_name: {snapshot.citation_source.strategy_name}\n"
            f"source_tag: {snapshot.citation_source.source_tag or 'none'}\n"
            f"preview: {snapshot.citation_source.preview_text}\n"
            f"full_text: {snapshot.citation_source.full_text}"
        )
    selected_text = f"\n\n## 用户选中文本\n{snapshot.selected_text}" if snapshot.selected_text else ""
    excerpt = f"\n\n## 用户上下文摘录\n{snapshot.context_excerpt}" if snapshot.context_excerpt else ""
    return (
        f"## 课程标题\n{snapshot.title}\n\n"
        f"## 课程梗概\n{snapshot.course_overview or '历史材料未提供课程梗概。'}\n\n"
        f"## 当前 Period\n"
        f"period_id: {snapshot.period_id or 'none'}\n"
        f"title: {snapshot.period_title or 'none'}\n"
        f"teaching_goal: {snapshot.period_teaching_goal or 'none'}\n"
        f"topic_tags: {', '.join(snapshot.period_topic_tags) or 'none'}\n\n"
        f"## 当前 Period 全部 Sections\n{chr(10).join(section_lines) or '无'}\n\n"
        f"## 直接提问 Section\n"
        f"{snapshot.question_section.content if snapshot.question_section else '未定位到 section。'}"
        f"{citation_text}{selected_text}{excerpt}"
    )


def format_conversation_history(conversation_detail: ConversationDetail) -> str:
    """把完整会话历史格式化为 LLM 可读文本。"""

    if not conversation_detail.messages:
        return "无历史消息。"
    lines = []
    for message in conversation_detail.messages:
        lines.append(
            f"{message.message_order}. {message.role}: {message.content}"
        )
    return "\n".join(lines)


def build_question_answer_prompt(record: QuestionRecord, conversation_detail: ConversationDetail) -> str:
    """构造同步问题解答 prompt。

    作用：
        要求模型把课程材料当作对话背景，像通用答疑助手一样回答用户当前问题。

    关键输入输出：
        输入为已经包含 `context_snapshot` 的问题记录；输出为字符串 prompt。

    调用场景：
        `LearnerProfileService` 默认问题解答生成器调用。
    """

    return (
        "你是课程学习中的通用答疑助手。课程材料只是背景信息，用来帮助你理解用户"
        "正在学习什么、当前问题可能指向哪里，而不是限制回答范围。\n"
        "请直接回答用户问题；必要时可以使用通用学科知识、直观类比、推导、例子或反例"
        "来帮助理解。你可以参考下面的课程梗概、材料上下文和会话历史，但不要编造材料中"
        "没有出现的课程细节、例题编号、老师原话或上下文事实。\n\n"
        f"{format_snapshot_context(record.context_snapshot)}\n\n"
        f"## 当前会话完整历史\n{format_conversation_history(conversation_detail)}\n\n"
        f"## 用户问题\n{record.question_text}"
    )


def build_question_analysis_prompt(record: QuestionRecord) -> str:
    """构造单次问题分析 prompt。

    作用：
        要求模型分析用户可能不会的知识点、卡住原因、缺少知识和解释方向。

    调用场景：
        后台画像任务生成 `QuestionAnalysis` 时使用。
    """

    return (
        "你是学习者画像分析助手。请基于提问和冻结上下文，使用谨慎措辞分析：\n"
        "1. 问题涉及的知识点；\n"
        "2. 用户可能卡住的位置或原因；\n"
        "3. 用户可能缺少的前置知识；\n"
        "4. 后续解释更适合采用的方向。\n"
        "不要把单次提问上升为长期能力标签。\n\n"
        f"{render_structured_output_example(
            title='结构化输出格式示例',
            payload=QUESTION_ANALYSIS_EXAMPLE,
            extra_notes=(
                '请返回一个 JSON 对象，字段应包含 `involved_knowledge_points`、`possible_blockers`、`missing_knowledge`、`suggested_direction` 和 `summary`。',
            ),
        )}\n\n"
        f"{format_snapshot_context(record.context_snapshot)}\n\n"
        f"## 用户问题\n{record.question_text}"
    )


def build_profile_summary_prompt(analyses: list[QuestionAnalysis]) -> str:
    """构造画像汇总 prompt。

    作用：
        要求模型基于已有问题分析生成自然语言画像，并显式引用证据问题 ID。

    调用场景：
        后台任务在生成或更新 `LearnerProfile` 时使用。
    """

    analysis_text = "\n\n".join(
        (
            f"question_id: {analysis.question_id}\n"
            f"知识点: {', '.join(analysis.involved_knowledge_points) or '未结构化'}\n"
            f"可能卡住: {', '.join(analysis.possible_blockers) or '未结构化'}\n"
            f"可能缺少: {', '.join(analysis.missing_knowledge) or '未结构化'}\n"
            f"解释方向: {analysis.suggested_direction or '未结构化'}\n"
            f"摘要: {analysis.summary}"
        )
        for analysis in analyses
    )
    return (
        "请基于以下问题分析，生成当前材料版本范围内的自然语言学习者画像。"
        "画像应描述用户可能不理解的知识点、可能缺少的背景和后续优化建议，"
        "并在文字中保留证据 question_id。不要输出固定能力分数。\n\n"
        f"{render_structured_output_example(
            title='结构化输出格式示例',
            payload=PROFILE_SUMMARY_EXAMPLE,
            extra_notes=(
                '请返回一个 JSON 对象，字段应包含 `summary` 和 `evidence_question_ids`。',
            ),
        )}\n\n"
        f"{analysis_text}"
    )

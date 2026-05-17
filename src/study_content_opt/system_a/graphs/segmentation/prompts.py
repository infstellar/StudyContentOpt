"""字幕分段 prompt 渲染模块。

作用：
    负责把字幕、候选切点和 period 信息渲染成适合 LLM 消费的 prompt 文本。

调用场景：
    `llm_segmentation.py` 在调用模型前会复用这里的格式化函数与模板函数。
"""

from __future__ import annotations

from study_content_opt.domain.models import BoundaryCandidate, Period, SubtitleUnit
from study_content_opt.prompts.structured_output_examples import (
    CHUNK_SEGMENTATION_EXAMPLE,
    PERIOD_SEGMENTATION_EXAMPLE,
    render_structured_output_example,
)
from study_content_opt.system_a.graphs.segmentation.constants import (
    ALLOWED_CHUNK_TYPES,
    CORE_TEACHING_CHUNK_TYPES,
    NON_CORE_CLASSROOM_CHUNK_TYPES,
)


def format_seconds(seconds: float) -> str:
    """把秒数格式化成便于 LLM 阅读的时间字符串。

    作用：
        将浮点秒数稳定转换为 `HH:MM:SS.mmm` 形式。

    关键输入输出：
        输入为字幕时间戳秒数，输出为固定宽度的时间文本。

    调用场景：
        prompt 渲染字幕明细时使用，帮助模型理解时间边界。
    """

    total_milliseconds = int(seconds * 1000)
    hours = total_milliseconds // 3_600_000
    minutes = (total_milliseconds % 3_600_000) // 60_000
    secs = (total_milliseconds % 60_000) // 1000
    milliseconds = total_milliseconds % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{milliseconds:03d}"


def render_subtitles_for_prompt(subtitle_units: list[SubtitleUnit]) -> str:
    """把字幕列表渲染成 LLM 可消费的文本块。

    作用：
        将字幕列表压平成多行字符串，并保留 subtitle_id 与时间范围。

    关键输入输出：
        输入为 `SubtitleUnit` 列表，输出为按行拼接的字幕描述文本。

    调用场景：
        period 和 chunk 两类 LLM prompt 都会复用这个渲染结果。
    """

    return "\n".join(
        (
            f"{item.subtitle_id} | "
            f"{format_seconds(item.start_ts)} -> {format_seconds(item.end_ts)} | "
            f"{item.text}"
        )
        for item in subtitle_units
    )


def render_candidate_hints(candidates: list[BoundaryCandidate]) -> str:
    """把候选切点整理成紧凑提示文本。

    作用：
        将候选切点压缩成一行，避免 prompt 中重复展开冗余字段。

    关键输入输出：
        输入为 `BoundaryCandidate` 列表，输出为紧凑的提示字符串。

    调用场景：
        LLM 进行 period/chunk 切分时会参考这些边界提示。
    """

    if not candidates:
        return "none"
    return ", ".join(f"{item.subtitle_id}({item.reason})" for item in candidates)


def build_period_segmentation_prompt(
    subtitle_units: list[SubtitleUnit],
    candidates: list[BoundaryCandidate],
) -> str:
    """构造全局 period 切分 prompt。

    作用：
        为模型提供完整字幕流、候选切点和输出约束，指导其切出 period。

    关键输入输出：
        输入为全量字幕和边界候选，输出为单个 prompt 字符串。

    调用场景：
        `segment_periods_with_llm()` 在真正调用模型前使用。
    """

    return f"""
你是教学内容分段助手。你的任务是把一整段课堂字幕切成多个 period。

目标：
1. 每个 period 表示一个相对完整的教学主题。
2. 优先让 period 时长落在 5 到 20 分钟之间。你也可以自主决定。
3. 必须按字幕原顺序完整覆盖全部字幕，不能重叠，不能跳过，如果看起来与课堂内容无关，并入最近的period，不要漏掉。
4. 只能使用给定的 subtitle_id 作为边界。
5. 候选切点只是提示，不是硬约束。
6. chunks的start_subtitle_id和end_subtitle_id都必须唯一，不能重复。不允许相同编号的sub_xxxx出现两次。

输出要求：
1. 返回的 periods 必须从第一条字幕开始，到最后一条字幕结束。
2. 每个 period 都要有 title、teaching_goal、boundary_reason、confidence。
3. title 用中文，尽量简洁。
4. 如果遇到过短转场，可以并入前后主题，而不是强行单独成段。

{render_structured_output_example(
    title="结构化输出格式示例",
    payload=PERIOD_SEGMENTATION_EXAMPLE,
)}

候选切点：
{render_candidate_hints(candidates)}

字幕：
{render_subtitles_for_prompt(subtitle_units)}
""".strip()


def build_chunk_segmentation_prompt(
    period: Period,
    period_subtitles: list[SubtitleUnit],
    period_candidates: list[BoundaryCandidate],
) -> str:
    """构造单个 period 的 chunk 切分 prompt。

    作用：
        为模型提供当前 period 的局部上下文和 chunk 分类约束。

    关键输入输出：
        输入为当前 period、其字幕切片和局部边界候选，输出为单个 prompt 字符串。

    调用场景：
        `segment_single_period_chunks_with_llm()` 在调用模型前使用。
    """

    core_chunk_types = ", ".join(sorted(item.value for item in CORE_TEACHING_CHUNK_TYPES))
    non_core_chunk_types = ", ".join(
        sorted(item.value for item in NON_CORE_CLASSROOM_CHUNK_TYPES)
    )
    allowed_chunk_types = ", ".join(sorted(item.value for item in ALLOWED_CHUNK_TYPES))
    return f"""
你是教学内容切块助手。你的任务是把一个 period 内的字幕继续切成多个 chunk。

目标：
1. 每个 chunk 只表达一个局部教学意图。
2. chunk 应适合后续讲义生成，通常控制在 30 秒到 3 分钟左右。
3. 必须按字幕原顺序完整覆盖全部字幕，不能重叠，不能跳过。
4. 只能使用给定的 subtitle_id 作为边界。

chunk_type 的语义分两层：
1. 核心教学内容：
{core_chunk_types}
2. 非核心课堂内容：
{non_core_chunk_types}

分类原则：
1. 如果内容直接服务于知识讲解、推导、例子、纠错或概念澄清，优先标成核心教学内容。
2. 如果内容主要是课堂闲话、寒暄、玩笑、与知识主线弱相关的互动，标成 classroom_chatter。
3. 如果内容主要是作业、考试、出勤、DDL、下次上课安排等教学行政事务，标成 administrative。
4. transition 只用于简短转场，不要把大量非教学内容都塞进 transition。

可选 chunk_type：
{allowed_chunk_types}

输出要求：
1. 从当前 period 的第一条字幕开始，到最后一条字幕结束。
2. 每个 chunk 都要给出 chunk_type、micro_topic、speaker_intent、summary。
3. micro_topic 和 summary 用中文，尽量简洁。
4. 如果一个片段明显不适合进入讲义正文，也要正常切块，但要用非核心课堂内容类型标出来。
5. 你输出的是对当前 period 字幕序列的严格切分，不是语义上的“相关内容归组”；即使相邻片段在主题上有重复，也必须保持时间轴上连续且不重叠。
6. 第一个 chunk 的 `start_subtitle_id` 必须等于当前 period 的第一条字幕 id。
7. 从第二个 chunk 开始，当前 chunk 的 `start_subtitle_id` 必须等于上一个 chunk 的 `end_subtitle_id` 之后紧接着的那条字幕 id。
8. 任何 chunk 都不能回头覆盖前面已经覆盖过的 subtitle，也不能跳过中间任何一条 subtitle。
9. 如果你发现两个相邻片段语义相近，应该把它们切成相邻 chunk 或合并成一个更大的 chunk，而不是输出重叠的时间范围。
10. 例如：如果上一个 chunk 是 `sub_0085 -> sub_0088`，那么下一个 chunk 只能从 `sub_0089` 开始，绝不能从 `sub_0087` 或 `sub_0088` 重新开始。

{render_structured_output_example(
    title="结构化输出格式示例",
    payload=CHUNK_SEGMENTATION_EXAMPLE,
)}

当前 period：
- period_id: {period.period_id}
- title: {period.title}
- teaching_goal: {period.teaching_goal}
- boundary_hints: {render_candidate_hints(period_candidates)}

字幕：
{render_subtitles_for_prompt(period_subtitles)}
""".strip()

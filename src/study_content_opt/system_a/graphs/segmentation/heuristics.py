"""字幕分段规则辅助模块。

作用：
    提供少量规则化判断逻辑，辅助 LLM 输出规范化。

调用场景：
    segmentation 阶段在清洗 LLM 返回的 chunk 类型时会调用这里的函数。
"""

from __future__ import annotations

import re

from study_content_opt.domain.models import ChunkType

ADMINISTRATIVE_HINT_RE = re.compile(
    r"\b("
    r"homework|assignment|exam|midterm|final|quiz|deadline|due|office hour|"
    r"attendance|grading|grade|submit|next class|announcement"
    r")\b"
)
CLASSROOM_CHATTER_HINT_RE = re.compile(
    r"\b(good morning|how are you|thank you|thanks|by the way|joke|laugh|funny)\b"
)
EXAMPLE_HINT_RE = re.compile(r"\bexample\b")
OVERVIEW_HINT_RE = re.compile(r"\b(review|recall)\b")
DEFINITION_HINT_RE = re.compile(r"\b(define|definition)\b")
DERIVATION_HINT_RE = re.compile(r"\b(so|therefore|suppose)\b")
TRANSITION_HINT_RE = re.compile(r"\b(let's turn to|continue)\b")


def detect_chunk_type(text: str) -> ChunkType:
    """基于关键词推断 chunk 类型。

    作用：
        为 LLM 非法输出提供一个低成本的规则化类型判断。

    关键输入输出：
        输入为单段字幕文本，输出为允许集合中的 `ChunkType` 枚举值。

    调用场景：
        `normalize_chunk_type()` 在处理非法类型值时会调用。
    """

    lowered = text.lower()
    if ADMINISTRATIVE_HINT_RE.search(lowered):
        return ChunkType.ADMINISTRATIVE
    if CLASSROOM_CHATTER_HINT_RE.search(lowered):
        return ChunkType.CLASSROOM_CHATTER
    if "mistake" in lowered or "correct" in lowered or "sorry" in lowered:
        return ChunkType.CORRECTION
    if EXAMPLE_HINT_RE.search(lowered):
        return ChunkType.EXAMPLE
    if OVERVIEW_HINT_RE.search(lowered):
        return ChunkType.OVERVIEW
    if DEFINITION_HINT_RE.search(lowered):
        return ChunkType.DEFINITION
    # 这里统一用词边界匹配，避免把 example / finally / also 等词的子串误伤成别的类型。
    if DERIVATION_HINT_RE.search(lowered):
        return ChunkType.DERIVATION_STEP
    if TRANSITION_HINT_RE.search(lowered):
        return ChunkType.TRANSITION
    return ChunkType.SUMMARY


def normalize_chunk_type(value: str, fallback_text: str) -> ChunkType:
    """把 LLM 返回的 chunk 类型归一化到允许集合中。

    作用：
        先接纳合法的 LLM 分类，再为非法值提供稳定的规则化归一。

    关键输入输出：
        输入为模型输出类型和回退文本，输出为允许集合中的 `ChunkType`。

    调用场景：
        `resolve_chunks_from_llm()` 在落地 chunk 前调用。
    """

    try:
        return ChunkType(value.strip().lower())
    except ValueError:
        return detect_chunk_type(fallback_text)

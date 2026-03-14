"""字幕分段常量模块。

作用：
    集中存放 segmentation 阶段会复用的正则和 chunk 类型集合。

调用场景：
    prompt 渲染、启发式分段和图节点都会从这里读取共享常量。
"""

from __future__ import annotations

import re

from study_content_opt.domain.models import ChunkType

BOUNDARY_HINT_RE = re.compile(
    r"\b(let's|another|finally|first|second|third|review|continue|turn to|method|case)\b",
    flags=re.IGNORECASE,
)

ALLOWED_CHUNK_TYPES = frozenset(ChunkType)

# chunk_type 在语义上分成两层：
# 第一层是“核心教学内容”，默认会被后续讲义生成重点消费；
# 第二层是“非核心课堂内容”，会在后续组装阶段被优先过滤或降权。
CORE_TEACHING_CHUNK_TYPES = frozenset(
    {
        ChunkType.OVERVIEW,
        ChunkType.DEFINITION,
        ChunkType.DERIVATION_STEP,
        ChunkType.EXAMPLE,
        ChunkType.CORRECTION,
        ChunkType.QA_OR_CLARIFICATION,
        ChunkType.SUMMARY,
    }
)

NON_CORE_CLASSROOM_CHUNK_TYPES = frozenset(
    {
        ChunkType.TRANSITION,
        ChunkType.CLASSROOM_CHATTER,
        ChunkType.ADMINISTRATIVE,
    }
)

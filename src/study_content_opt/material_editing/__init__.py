"""共享材料编辑基础模块。

作用：
    向上层暴露 line patch 所需的共享模型与服务，供 System A 和 System B 复用。

调用场景：
    任何需要进行行级补丁的适配器或测试代码都可以直接从这里导入。
"""

from study_content_opt.material_editing.models import (
    LinePatchBatch,
    LinePatchMatch,
    LinePatchPayload,
    LinePatchRecord,
    LinePatchRequest,
    LinePatchTarget,
    LineSnapshot,
    MaterialLineProjection,
    ProjectedSection,
)
from study_content_opt.material_editing.service import (
    MaterialLinePatchConflictError,
    MaterialLinePatchError,
    MaterialLinePatchService,
    match_text_is_unique_in_target,
)

__all__ = [
    "LinePatchBatch",
    "LinePatchMatch",
    "LinePatchPayload",
    "LinePatchRecord",
    "LinePatchRequest",
    "LinePatchTarget",
    "LineSnapshot",
    "MaterialLinePatchConflictError",
    "MaterialLinePatchError",
    "MaterialLinePatchService",
    "MaterialLineProjection",
    "ProjectedSection",
    "match_text_is_unique_in_target",
]

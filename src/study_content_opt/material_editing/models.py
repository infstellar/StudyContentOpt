"""共享材料编辑数据模型模块。

作用：
    定义 line snapshot、patch 请求、patch 记录、patch 批次和投影对象，
    供 System A 和 System B 共享行级编辑协议。

调用场景：
    共享 line patch 服务、后续 PPT 插入适配器和文本局部修改适配器都会复用这里的模型。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

PatchOperation = Literal[
    "insert_before",
    "insert_after",
    "replace_line",
    "replace_range",
    "delete_range",
]
PatchPayloadKind = Literal["text", "markdown", "slide", "note", "delete"]


class LineSnapshot(BaseModel):
    """单行快照对象。

    作用：
        表示某个 section 在某个版本下的一行可编辑文本。

    调用场景：
        line snapshot 构建、patch 校验和 projection 重建都会使用该对象。
    """

    period_id: str
    section_id: str
    line_id: str
    line_number: int
    text: str


class LinePatchTarget(BaseModel):
    """line patch 作用范围对象。

    作用：
        表示一个 patch 要定位的 period / section / 行号范围。

    调用场景：
        patch 请求、patch 记录和冲突诊断都会携带该对象。
    """

    period_id: str
    section_id: str
    start_line: int
    end_line: int

    @model_validator(mode="after")
    def validate_range(self) -> LinePatchTarget:
        """校验行号范围必须有效。"""

        if self.start_line < 1:
            raise ValueError("start_line must be >= 1.")
        if self.end_line < 1:
            raise ValueError("end_line must be >= 1.")
        if self.start_line > self.end_line:
            raise ValueError("start_line must be <= end_line.")
        return self


class LinePatchMatch(BaseModel):
    """line patch 上下文匹配对象。

    作用：
        表示 patch 应用前需要校验的原始文本或内容指纹。

    调用场景：
        patch 应用、冲突拒绝和重建 latest projection 时都会使用该对象。
    """

    text: str | None = None
    content_hash: str | None = None

    @model_validator(mode="after")
    def validate_match_contract(self) -> LinePatchMatch:
        """校验至少提供一种匹配约束。"""

        if not self.text and not self.content_hash:
            raise ValueError("match requires text or content_hash.")
        return self


class LinePatchPayload(BaseModel):
    """line patch 载荷对象。

    作用：
        承载插入、替换或删除时需要附带的内容和元信息。

    调用场景：
        System A 的 PPT 插入和 System B 的文本修改都会填充该对象。
    """

    kind: PatchPayloadKind = "text"
    content: str | None = None
    slide_id: str | None = None
    caption: str | None = None
    metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)


class LinePatchRequest(BaseModel):
    """line patch 请求对象。

    作用：
        描述一次最小编辑动作，尚未附带批次和版本元数据。

    调用场景：
        patch planner 或调用方先构造请求，再交给服务包装成批次。
    """

    op: PatchOperation
    target: LinePatchTarget
    match: LinePatchMatch
    payload: LinePatchPayload


class LinePatchRecord(LinePatchRequest):
    """持久化 line patch 记录。

    作用：
        表示已经被批次化、版本化并写入学习材料的 patch 记录。

    调用场景：
        `learning_material.json` 的 `line_patches` 列表和 projection 重建都会使用该对象。
    """

    patch_id: str
    batch_id: str
    batch_sequence: int
    patch_sequence: int
    base_version: str
    result_version: str


class LinePatchBatch(BaseModel):
    """line patch 批次对象。

    作用：
        表示一次编辑轮次，包含统一的基线版本、结果版本和有序 patch 列表。

    调用场景：
        patch 批次应用、latest projection 更新和历史回放都会使用该对象。
    """

    batch_id: str
    base_version: str
    result_version: str
    patches: list[LinePatchRecord] = Field(default_factory=list)
    batch_sequence: int = 0


class ProjectedSection(BaseModel):
    """单个 section 的当前投影视图。

    作用：
        保存 section 的当前文本、line snapshot 和已应用 patch 信息。

    调用场景：
        latest projection 缓存与重建流程会读写该对象。
    """

    period_id: str
    section_id: str
    order: int
    content: str
    line_snapshots: list[LineSnapshot] = Field(default_factory=list)
    applied_patch_ids: list[str] = Field(default_factory=list)


class MaterialLineProjection(BaseModel):
    """整份学习材料的最新投影视图。

    作用：
        记录某个 material 在当前版本下的所有 section 投影和版本标识。

    调用场景：
        line patch 服务的缓存、重建和下游 LLM 输入都会使用该对象。
    """

    material_id: str
    version: str
    sections: list[ProjectedSection] = Field(default_factory=list)
    applied_batch_ids: list[str] = Field(default_factory=list)
    source_fingerprint: str = ""

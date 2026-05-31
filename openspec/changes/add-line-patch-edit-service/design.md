## Context

当前学习材料主要以 section 级 Markdown 组织，正文渲染已经稳定，但没有统一的 line 级编辑层。我们希望把 Codex 式的“带上下文的局部补丁”抽象成共享基础服务，用于未来的 PPT 正文插入和 System B 的局部文本修改。

这一设计需要兼顾三个约束：

- line 级粒度足够轻，能直接表达“插在某一行前后”。
- 校验必须足够强，避免仅凭行号导致错插或误改。
- 源内容必须保持不变，补丁应作为独立记录保存，方便回放和重算。

## Goals / Non-Goals

**Goals:**

- 提供统一的 period-section-line 编辑坐标。
- 允许 line 级插入、替换和删除操作。
- 通过期望文本或内容指纹做上下文校验，防止漂移。
- 保持服务可被 System A 和 System B 复用。
- 让补丁应用结果可回放、可重算、可诊断。

**Non-Goals:**

- 不引入完整的 Markdown AST 编辑器。
- 不做字符级或句子级编辑坐标。
- 不做可视化富编辑器或协同编辑。
- 不在本次变更中实现具体的 PPT 插入业务逻辑。
- 不新增任何 LLM 路由或模型调用入口。

## Decisions

### 1. 使用物理行作为编辑单位

服务以 section 的物理行作为最小编辑单位，行号从 1 开始，空行也保留。LLM 或调用方看到的锚点使用 `period_id + section_id + line_id`，例如 `P03 / P03-S02 / L003`。

备选方案是使用 paragraph AST 或字符 offset。AST 语义更强，但会引入 Markdown 结构解析和重排问题；字符 offset 更脆，和 Codex 式补丁体验也不一致。因此第一版选择物理行。

### 2. 采用“坐标 + 上下文”双重校验

每个 patch target 除了 `period_id`、`section_id`、`line_id` 之外，还应携带 `expected_text` 或内容指纹。应用补丁前，服务必须验证目标行仍然匹配预期上下文。

备选方案是只信任 line number。这个方案实现最简单，但在正文重排、补行或删行后很容易漂移，因此不采用。

### 3. 只暴露 patch 操作，不直接改写源内容

服务返回的结果应包含：

- 新的渲染内容或变更后的 line 视图
- patch record
- 冲突或拒绝原因

源内容保持不变，patch 作为独立记录保存。这样可以让补丁重新应用到同一快照、也可以在正文变化后识别过期 patch。

备选方案是直接就地修改 section 文本。这个方案简单，但会丢失历史、难以回放，也不利于后续 System B 复用，因此不采用。

### 4. 统一服务供多系统复用

服务不绑定 PPT。它只定义通用 line patch 语义，PPT 插入、System B 的局部文本修改、后续其他文本操作都可以复用同一套补丁模型。

备选方案是为 PPT 单独做一个插入器，再为 System B 单独做编辑器。这个方案短期实现快，但会复制一套行定位和冲突校验逻辑，后期维护成本更高。

## Risks / Trade-offs

- [Risk] 物理行对 Markdown 结构不敏感，可能把标题、列表或代码块当作普通行。→ Mitigation: 第一版明确只做 line 级补丁，不承诺结构语义；必要时由上层调用方避免在不适合的区域落 patch。
- [Risk] 行号仍可能因正文重算而漂移。→ Mitigation: 强制使用 expected_text 或内容指纹做校验，拒绝过期补丁。
- [Risk] patch 记录和源内容分离后，调用方需要额外维护渲染逻辑。→ Mitigation: 让服务同时输出可直接渲染的 patched view，并在 viewer/consumer 层统一应用。
- [Risk] 过早支持过多 patch 操作会扩大实现面。→ Mitigation: 保持操作集合清晰，但第一版只让核心操作进入稳定 API。

## Migration Plan

1. 新增共享 line patch 模型与服务接口。
2. 为 section 内容构建 line snapshot 与校验逻辑。
3. 实现 patch 应用和冲突拒绝。
4. 补充单元测试覆盖插入、替换、删除和上下文失配。
5. 后续再让 System A 的 PPT 插入与 System B 的局部文本修改接入该服务。

回滚时，只需让上层消费者回到原有正文渲染路径，源内容无需迁移。

## Open Questions

- 第一版是否需要把空行也作为可编辑行暴露给调用方。
- patch record 是否要直接落入 `learning_material.json`，还是先作为独立中间产物保存。
- 是否需要在第一版就开放 `replace_range` 和 `delete_range`，还是先只保留插入和单行替换。


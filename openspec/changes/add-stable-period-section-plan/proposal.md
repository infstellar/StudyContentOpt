## Why

当前 assembly 链路直接把同一 period 下的多策略 fragment 交给 LLM-B 生成最终 sections，导致 section 边界由润色阶段临场决定。这样虽然灵活，但 section 的语义不稳定：有些长 period 会被压成一个大 section，有些 section 又同时承载主线讲解、反问、FAQ 和多角度解释，后续交互、个性化补充和可追溯重生成都缺少稳定锚点。

本变更希望先生成 period 内稳定的主线 section plan，再让策略按 section 选择性填充，并保留非破坏性的 adaptive block 扩展层。目标是在不牺牲个性化灵活性的前提下，让 section 成为可复用的学习目标锚点。

## What Changes

- 新增 period section planning 阶段：为每个 period 生成稳定的 base section plan，包含 section 标识、标题、学习目标、结构角色、顺序、来源范围和划分依据。
- 将 section 定义为 period 内的“默认主线学习目标锚点”，而不是所有可展示内容的唯一容器。
- 调整普通 single-period 策略执行方式：策略读取 section plan，按需为一个或多个 section 产出 section-scoped contribution，也可以选择不填充某些 section。
- 调整 within-period composition：最终润色器以单个 section 为单位组合该 section 的 base plan 与策略 contributions，不再负责重新划分整个 period 的 section 边界。
- 新增 adaptive block 扩展语义：后续个性化、澄清、练习、跨 section 总结等内容可以挂载到 section 内、section 之间或 period 级补充区，而不必修改 base section plan。
- 保留少量结构修订出口：策略或个性化层可以提出新增 derived section 的建议，但默认不改写 base section plan；derived section 必须显式标记来源和作用范围。
- 对历史产物保持兼容：缺失 section plan 或 adaptive block 的旧 `learning_material.json` 仍按现有 sections 渲染。

## Capabilities

### New Capabilities
- `period-section-plan`: 定义 period 内稳定 base section plan 的生成、字段契约、策略填充关系、最终组合边界和历史兼容规则。
- `adaptive-period-blocks`: 定义个性化与补充内容如何以非破坏性 block 挂载到 section 或 period，而不是强制新增/删除 base section。

### Modified Capabilities
- `fragment-source-provenance`: 扩展 provenance 语义，使 section-scoped contributions、base sections、derived sections 和 adaptive blocks 都能保留可追溯来源。

## Impact

- 受影响代码：
  - `src/study_content_opt/system_a/graphs/assembly/models.py`
  - `src/study_content_opt/system_a/graphs/assembly/schemas.py`
  - `src/study_content_opt/system_a/graphs/assembly/prompts.py`
  - `src/study_content_opt/system_a/graphs/assembly/nodes.py`
  - `src/study_content_opt/system_a/graphs/assembly/composition.py`
  - `src/study_content_opt/system_a/graphs/assembly/strategies/*`
  - `src/study_content_opt/webapp/models.py`
  - `src/study_content_opt/webapp/service.py`
  - `frontend/render-basic/src/types.ts`
  - `frontend/render-basic/src/App.vue`
  - 相关测试
- 受影响数据：
  - `learning_material.json` 新增 period section plan、section-scoped contributions 和 adaptive block 相关字段。
  - 现有 `sections[]` 继续作为 viewer 主阅读流输出，但其来源从“period 级自由融合结果”变为“section plan 驱动的组合结果”。
- 受影响系统：
  - assembly 策略编排与执行
  - within-period composition
  - citation/provenance 聚合
  - viewer 阅读流和未来个性化内容挂载

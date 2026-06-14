## Context

`add-line-patch-edit-service` 已经建立了共享 line patch 服务，当前实现把一个 batch 内的 patch 按 `patch_sequence` 顺序应用到 working projection。这个语义适合脚本式编辑，但不适合 LLM 一次性输出的一组 edits：LLM 看到的是同一个 `base_version` 的 line snapshot，它输出的每条 `target.start_line/end_line` 都自然指向同一份 base 文本。

`add-ppt-line-insertion-agent` 暴露了这个问题：同一 period 内多张 PPT 插入到同一个 section 时，第一条插入会推移后续行号，导致后续 patch 的 `match.text` 在顺序应用时不再匹配。临时倒序应用可以缓解纯插入场景，但它不是 System A 和 System B 共享编辑底座应依赖的语义。

本变更不新增 LLM operation_name，不需要更新 `config/llm_route_chains.yaml` 或 `config/llm_route_chains.example.yaml`。它只修改共享编辑服务的 batch 应用语义和相关 adapter/test。

## Goals / Non-Goals

**Goals:**

- 让同一 batch 内所有 patch 都基于同一个 `base_version` line snapshot 解释坐标。
- 使用 `match.text` 或内容指纹作为主要锚点，`line_number` 只作为快速定位 hint。
- 在 base snapshot 上先统一校验整批 patch，任一冲突则整批拒绝。
- 校验通过后一次性生成 result projection，并由服务内部处理行号位移。
- 为 PPT 插入和未来 System B 局部编辑提供一致、可回放、可诊断的 patch harness。
- 保持 `LearningMaterial.line_patches` 结构兼容，继续以 batch 作为版本推进单位。

**Non-Goals:**

- 不引入 Markdown AST 编辑器。
- 不支持字符级 patch 或跨 section range patch。
- 不新增 System B 具体编辑功能。
- 不改 viewer 前端渲染协议。
- 不新增或重命名任何 LLM operation。

## Decisions

### 1. batch 内坐标固定解释为 base snapshot 坐标

每个 batch 的 `base_version` 对应一个 base projection。batch 内所有 patch 的 `target` 都必须在这个 base projection 上定位和校验，不受同 batch 中其他 patch 的插入、替换或删除影响。

备选方案是保留顺序应用语义并要求调用方倒序输出。这个方案把服务内部应该承担的 offset 处理外包给 LLM/adapter，难以被 System B 可靠复用，因此不采用。

### 2. `target` 是 hint，`match` 是锚点

服务优先使用 `period_id + section_id + start_line/end_line` 找到 base snapshot 中的候选范围，然后使用 `match.text` 或 `match.content_hash` 做精确校验。若行号候选不匹配，第一版不做全文 fuzzy search，直接报冲突；后续如需要可增加“同 section 内精确文本唯一匹配”的修复模式，但不进入本次 scope。

备选方案是完全忽略行号，只靠文本搜索。它会在重复段落或公式行中产生歧义，不适合作为第一版默认行为。

### 3. 先全量校验，再一次性 materialize

应用 batch 分两步：

1. 在 base section lines 上校验所有 patch：
   - section 必须存在且 period 匹配。
   - target 范围必须在 base lines 内。
   - `match` 必须匹配 base target range。
   - patch 之间的冲突关系必须合法。
2. 校验通过后，为每个 section 根据 base lines 一次性生成新 lines。

这意味着 patch record 的持久化仍然保留原始 base 坐标，而不是写入 offset 后的新坐标。projection 重建也必须用相同算法回放 batch。

### 4. 插入操作允许同锚点多次存在

同一 base 行可以有多个 `insert_before` 或 `insert_after`。排序规则：

- `insert_before` 按 `patch_sequence` 出现在目标 base 行之前。
- `insert_after` 按 `patch_sequence` 出现在目标 base 行之后。
- 同一行同时有 before 和 after 时，base 行保持在二者之间。

这个规则保留 LLM 输出顺序的可解释性，也避免为了规避行号漂移而倒序重排请求。

### 5. replace/delete 与重叠区间默认互斥

第一版采用保守冲突规则：

- 多个 `replace_line` / `replace_range` / `delete_range` 目标区间重叠时拒绝。
- 插入到被 `replace` 或 `delete` 覆盖的 base 行时拒绝。
- 同一 batch 中对同一区间同时 replace 和 delete 时拒绝。
- 跨 section range 继续拒绝。

这些规则比 Git patch 更保守，但能让第一版行为清晰。未来如确实需要“删除某行同时在删除位置后插入总结”的复杂组合，可以新增明确的 operation，而不是隐式解释冲突编辑。

### 6. PPT adapter 移除倒序 workaround

`convert_ppt_insertions_to_patch_requests()` 应保留 LLM 输出顺序，不再按 section 和行号倒序排序。是否能安全应用同一 section 多次插入，由 `MaterialLinePatchService` 的 base snapshot atomic apply 负责。

### 7. latest projection 与重建必须使用同一语义

`build_latest_projection()`、`rebuild_latest_projection()` 和 `apply_patch_batch()` 必须使用同一 batch materialization 逻辑。否则在线运行和重启后重建可能得到不同正文。

## Risks / Trade-offs

- [Risk] 保守冲突规则会拒绝一些理论上可合并的复杂编辑。→ Mitigation: 第一版优先保证行为可解释；后续用新增 operation 明确表达复杂组合。
- [Risk] 不做全文搜索会让行号轻微漂移的 patch 被拒绝。→ Mitigation: 当前 LLM 输入来自 latest projection，正常情况下行号应匹配；`match` 负责防误改而不是自动修复。
- [Risk] materialize 算法比顺序应用复杂。→ Mitigation: 把校验、冲突分析、section materialization 拆成小函数，并用插入、替换、删除、重建一致性测试覆盖。
- [Risk] 旧测试和临时 adapter workaround 与新语义冲突。→ Mitigation: 同步更新测试，并移除 PPT adapter 倒序排序。

## Migration Plan

1. 在 `MaterialLinePatchService` 中新增或替换 batch 应用流程，使其基于 base snapshot 统一校验。
2. 实现 section 级 materialization：从 base lines 生成 patched lines，而不是顺序修改同一数组。
3. 实现 batch 内冲突检测，覆盖同锚点插入允许、replace/delete 重叠拒绝。
4. 更新 projection 重建逻辑，确保回放历史 patch batch 使用新语义。
5. 更新 PPT 插入 adapter，移除同 section 倒序排序。
6. 更新单元测试，覆盖同 section 多插入不再 text mismatch、旧顺序应用断言变更、重建一致性。
7. 运行相关 Python 测试和 ruff 检查。

回滚时可恢复顺序应用逻辑，但需要重新引入 PPT adapter 的倒序 workaround；已有 patch record 结构无需迁移。

## Open Questions

当前没有阻塞实现的开放问题。第一版保守拒绝 replace/delete 与插入的重叠组合，后续如 System B 需要更复杂编辑，再单独扩展 operation 语义。

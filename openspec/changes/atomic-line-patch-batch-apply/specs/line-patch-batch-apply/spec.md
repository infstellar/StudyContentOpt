## ADDED Requirements

### Requirement: Batch patches use base snapshot coordinates
系统 SHALL 将同一 line patch batch 内所有 patch 的 `target.start_line` 和 `target.end_line` 解释为该 batch `base_version` 对应的 line snapshot 坐标。

#### Scenario: Insert before earlier line does not move later target
- **WHEN** 一个 batch 同时包含在同一 section 的第 2 行后插入和第 4 行后插入两个 patch
- **THEN** 第 4 行 patch MUST 仍然以 base snapshot 的原第 4 行为目标
- **THEN** 服务 MUST 成功生成包含两处插入的新 projection

#### Scenario: Batch replay uses the same base coordinate semantics
- **WHEN** 系统从 `LearningMaterial.line_patches` 重建 latest projection
- **THEN** 每个 batch MUST 按其 `base_version` 的 line snapshot 坐标解释全部 patch
- **THEN** 重建结果 MUST 与在线应用同一批 patch 后的 projection 一致

### Requirement: Batch validation is atomic
系统 SHALL 在写入任何 patch record 前校验同一 batch 内的全部 patch。若任一 patch 校验失败或存在 batch 内冲突，系统 MUST 拒绝整个 batch。

#### Scenario: One mismatched patch rejects entire batch
- **WHEN** 一个 batch 包含一条 `match.text` 匹配的 patch 和一条 `match.text` 不匹配的 patch
- **THEN** 服务 MUST 抛出可诊断冲突错误
- **THEN** 服务 MUST NOT 写入该 batch 的任何 patch record
- **THEN** latest projection MUST 保持为 batch 应用前的版本

#### Scenario: Base version mismatch rejects batch before validation
- **WHEN** patch batch 的 `base_version` 不等于当前 latest projection version
- **THEN** 服务 MUST 拒绝该 batch
- **THEN** 服务 MUST NOT 应用 batch 内任何 patch

### Requirement: Match data is the authoritative anchor
系统 SHALL 使用 `match.text` 或 `match.content_hash` 校验目标 base line range。行号只作为定位 hint；若 hint 指向的 base range 与 match 不一致，系统 MUST 拒绝该 patch。

#### Scenario: Target line number with wrong match text is rejected
- **WHEN** patch 的 `target.start_line/end_line` 指向一个存在的 base range
- **WHEN** 该 base range 的文本与 `match.text` 不一致
- **THEN** 服务 MUST 拒绝整个 batch

#### Scenario: Range match uses base physical lines
- **WHEN** patch operation 为 `replace_range` 或 `delete_range`
- **THEN** `match.text` MUST 与 base target range 中所有物理行按 `\n` 拼接后的文本匹配

### Requirement: Insert ordering is stable within a base line
系统 SHALL 允许同一 batch 对同一 base line 设置多个 `insert_before` 或 `insert_after` patch，并 MUST 使用 `patch_sequence` 生成稳定顺序。

#### Scenario: Multiple insert_after patches preserve patch sequence
- **WHEN** 同一 batch 对同一个 base line 提供多个 `insert_after` patch
- **THEN** projection 中这些插入内容 MUST 按 `patch_sequence` 顺序出现在该 base line 之后

#### Scenario: Insert before and after keep base line between them
- **WHEN** 同一 batch 对同一个 base line 同时提供 `insert_before` 和 `insert_after`
- **THEN** projection 中 `insert_before` 内容 MUST 出现在该 base line 之前
- **THEN** projection 中 `insert_after` 内容 MUST 出现在该 base line 之后

### Requirement: Overlapping destructive edits are rejected
系统 SHALL 拒绝同一 batch 内重叠的替换或删除操作，并 SHALL 拒绝对被替换或删除的 base range 同时执行插入。

#### Scenario: Overlapping replace and delete are rejected
- **WHEN** 同一 batch 包含两个目标 base range 重叠的 `replace_range`、`replace_line` 或 `delete_range` patch
- **THEN** 服务 MUST 拒绝整个 batch

#### Scenario: Insert into deleted range is rejected
- **WHEN** 同一 batch 删除一个 base range
- **WHEN** 另一个 patch 尝试在该 base range 内某一行前后插入内容
- **THEN** 服务 MUST 拒绝整个 batch

### Requirement: PPT insertion adapter preserves LLM order
System A 的 PPT 插入 adapter SHALL 保留 LLM 输出的 patch 顺序，并 SHALL NOT 为规避同 section 行号漂移而按行号倒序重排请求。

#### Scenario: PPT insertions in one section are handled by shared service
- **WHEN** `ppt_line_insertion` 对同一个 section 输出多条不同 base line 的插入计划
- **THEN** adapter MUST 按 LLM 输出顺序转换为 `LinePatchRequest`
- **THEN** `MaterialLinePatchService` MUST 负责基于 base snapshot 原子应用这些请求

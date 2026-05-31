## ADDED Requirements

### Requirement: 行快照生成
系统 MUST 将每个可编辑 section 解析为按物理行排序的 line snapshot。每个 line snapshot MUST 至少包含 `period_id`、`section_id`、`line_id`、`line_number` 和行文本。空行 MUST 保留在快照中，且行号 MUST 从 1 开始连续编号。

#### Scenario: 生成 section 行快照
- **WHEN** 系统读取一个包含多行 Markdown 的 section
- **THEN** 系统 SHALL 输出按顺序排列的 line snapshot 列表
- **AND** 每一行都 SHALL 具有稳定的 `line_id` 与 `line_number`

### Requirement: 行级补丁定位
系统 MUST 接受 line 级补丁请求，并使用 `period_id + section_id + line_id` 作为基础定位坐标。补丁请求 MUST 支持至少以下操作类型：`insert_before`、`insert_after`、`replace_line`、`replace_range`、`delete_range`。

#### Scenario: 目标行前插入内容
- **WHEN** 调用方请求在某一行之后插入 PPT 或文本块
- **THEN** 系统 SHALL 根据目标 `period_id`、`section_id` 和 `line_id` 定位插入点
- **AND** 系统 SHALL 生成对应的 patch record

### Requirement: 上下文校验与冲突拒绝
系统 MUST 在应用补丁前校验目标行上下文。补丁请求 MUST 提供 `expected_text` 或内容指纹之一；若当前行内容与预期不一致，或目标不属于当前 period/section，系统 MUST 拒绝该补丁并返回可诊断原因。

#### Scenario: 行内容已漂移
- **WHEN** 调用方提交一个基于旧正文的补丁
- **AND** 当前目标行文本已发生变化
- **THEN** 系统 SHALL 拒绝应用该补丁
- **AND** 系统 SHALL 返回冲突原因

### Requirement: 源内容与补丁结果分离
系统 MUST 保持源 section 内容不变，并将补丁作为独立记录保存。系统 MUST 能够基于同一份 line snapshot 重放同一批补丁，并输出确定性的渲染结果。

#### Scenario: 重放补丁得到一致结果
- **WHEN** 系统对同一份 section snapshot 重复应用同一批有效补丁
- **THEN** 系统 SHALL 生成一致的 patched view
- **AND** 系统 SHALL 不修改原始 section 内容


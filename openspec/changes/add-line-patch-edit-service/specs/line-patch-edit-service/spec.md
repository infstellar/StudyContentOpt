## ADDED Requirements

### Requirement: 行快照生成
系统 MUST 将每个可编辑 section 的最新投影解析为按物理行排序的 line snapshot。每个 line snapshot MUST 至少包含 `period_id`、`section_id`、`line_id`、`line_number` 和行文本。空行 MUST 保留在快照中，且行号 MUST 从 1 开始连续编号。系统 MUST 仅对当前最新投影生成后续编辑所需的 line snapshot。`line_id` MUST 只在同一个 `base_version` 或 latest projection 内稳定，系统 MUST NOT 将旧版本的 `line_id` 解释为新版本坐标。

#### Scenario: 生成 section 行快照
- **WHEN** 系统读取一个包含多行 Markdown 的 section
- **THEN** 系统 SHALL 输出按顺序排列的 line snapshot 列表
- **AND** 每一行都 SHALL 具有稳定的 `line_id` 与 `line_number`

### Requirement: 行级补丁定位
系统 MUST 接受 line 级补丁请求，并使用统一的 `target + match + payload` 结构表达补丁。`target` MUST 包含 `period_id`、`section_id`、`start_line` 和 `end_line`；`match` MUST 提供匹配文本或内容指纹；`payload` MUST 承载插入或替换内容。补丁请求 MUST 支持至少以下操作类型：`insert_before`、`insert_after`、`replace_line`、`replace_range`、`delete_range`。补丁范围 MUST 位于单个 section 内。补丁请求 MUST 携带 `base_version`，且系统 MUST 仅接受基于当前 latest projection 的请求。对于 range 操作，`match.text` MUST 等于目标范围内所有物理行按 `\n` 拼接后的原始文本；对于单行操作，`match.text` MUST 等于目标行原文。

#### Scenario: 目标行前插入内容
- **WHEN** 调用方请求在某一行之后插入 PPT 或文本块
- **THEN** 系统 SHALL 根据 `target.period_id`、`target.section_id`、`target.start_line` 和 `target.end_line` 定位插入点
- **AND** 系统 SHALL 生成对应的 patch record

#### Scenario: 基于最新版本继续编辑
- **WHEN** 调用方基于当前最新版本提交一批 patch
- **THEN** 系统 SHALL 使用该最新版本对应的 line snapshot 计算定位
- **AND** 系统 SHALL 拒绝基于过期版本的 patch 请求

### Requirement: 上下文校验与冲突拒绝
系统 MUST 在应用补丁前校验目标行上下文。补丁请求的 `match` MUST 提供匹配文本或内容指纹之一；若当前目标范围内容与 `match` 不一致，或目标不属于当前 period/section，系统 MUST 拒绝该补丁并返回可诊断原因。

#### Scenario: 行内容已漂移
- **WHEN** 调用方提交一个基于旧正文的补丁
- **AND** 当前目标行文本已发生变化
- **THEN** 系统 SHALL 拒绝应用该补丁
- **AND** 系统 SHALL 返回冲突原因

### Requirement: 源内容与补丁结果分离
系统 MUST 保持源 section 内容不变，并将补丁作为 `learning_material.json` 中的独立 `line_patches` 列表保存。系统 MUST 维护当前最新投影，并且每次成功应用 patch batch 后更新 latest projection。系统 MUST 能够基于同一份 line snapshot 重放同一批补丁，并输出确定性的渲染结果。

#### Scenario: 重放补丁得到一致结果
- **WHEN** 系统对同一份 section snapshot 重复应用同一批有效补丁
- **THEN** 系统 SHALL 生成一致的 patched view
- **AND** 系统 SHALL 不修改原始 section 内容

#### Scenario: 补丁不写入正文
- **WHEN** 系统保存已经生成的 line patch
- **THEN** 系统 SHALL 将 patch record 写入 `line_patches`
- **AND** 系统 SHALL 保持对应 section 的 `content` 字段不变

#### Scenario: 只缓存最新投影
- **WHEN** 系统成功应用一批 patch
- **THEN** 系统 SHALL 更新当前 latest projection
- **AND** 系统 SHALL 不要求缓存旧版本的 line snapshot 作为默认工作区

#### Scenario: 从持久化补丁重建最新投影
- **WHEN** 系统重新加载包含 `line_patches` 的 `learning_material.json`
- **THEN** 系统 SHALL 从源 section 内容和已保存的 patch batch 重建 latest projection
- **AND** 系统 SHALL 在重建失败时返回可诊断错误

### Requirement: Patch batch 原子版本推进
系统 MUST 将一次编辑轮次表示为 patch batch。每个 patch batch MUST 包含 `base_version`、`result_version` 和按顺序排列的 patch 列表。系统 MUST 仅在 batch 内所有 patch 都成功应用后生成 `result_version` 并持久化该 batch；若任一 patch 失败，系统 MUST 拒绝整个 batch，且 MUST NOT 写入部分 patch。
batch 内后一个 patch 的 `target` MUST 基于前一个 patch 已应用后的 working projection 解释，而不是基于原始 `base_version` 静态解释。

#### Scenario: 批次成功后推进版本
- **WHEN** 调用方提交一批全部合法的 patch
- **THEN** 系统 SHALL 按顺序应用这些 patch
- **AND** 系统 SHALL 生成新的 `result_version`

#### Scenario: 批次中单个 patch 失败
- **WHEN** 调用方提交的 batch 中存在一个冲突 patch
- **THEN** 系统 SHALL 拒绝整个 batch
- **AND** 系统 SHALL 不持久化该 batch 中的任何 patch

### Requirement: 共享服务模块边界
系统 MUST 将 line patch 基础能力放在共享模块中，且该共享模块 MUST NOT 依赖 System A 或 System B 的内部模块。System A 和 System B MUST 通过 adapter 将各自数据转换为共享 patch 服务的输入。

#### Scenario: System A 和 System B 复用同一服务
- **WHEN** System A 或 System B 需要应用 line patch
- **THEN** 它们 SHALL 调用同一个共享 line patch 服务
- **AND** 共享服务 SHALL 不依赖 System A 或 System B 的内部类型

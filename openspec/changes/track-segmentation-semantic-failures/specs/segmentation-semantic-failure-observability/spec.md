## ADDED Requirements

### Requirement: Segmentation SHALL record every semantic validation failure occurrence
系统 MUST 在 segmentation 阶段记录每一次语义校验失败事件。这里的“每一次”包括重试过程中出现但最终被恢复的失败，不得只记录最终终止的失败。

#### Scenario: Period segmentation fails on an early retry but later succeeds
- **WHEN** `period_segmentation` 在第 1 次或第 N 次尝试中触发“字幕未完整覆盖”“范围不连续”或其它已定义的语义校验失败，且后续重试最终成功
- **THEN** 系统必须为这次失败落一条独立事件记录
- **THEN** 该事件记录必须标明发生时的尝试序号与最终结果为 `recovered`

#### Scenario: Chunk segmentation fails on every retry
- **WHEN** `chunk_segmentation` 在全部重试中都持续触发语义校验失败并最终抛错
- **THEN** 系统必须记录每一次失败事件
- **THEN** 每条事件都必须能区分当前尝试号与最终结果为 `terminal_failure`

### Requirement: Failure events SHALL contain analysis-ready segmentation context
每条语义失败事件 MUST 包含足以支撑后续按天分析的轻量上下文，至少包括操作名、错误分类、模型信息、时间戳和输入上下文摘要。

#### Scenario: Failure event is written for a chunk segmentation retry
- **WHEN** 系统为一次 `chunk_segmentation` 语义失败写入事件
- **THEN** 事件中必须包含 `operation_name`、`attempt`、`total_attempts`、`error_type`、`error_code`、`error_message`
- **THEN** 事件中必须包含 `provider`、`model`、`credential_source`
- **THEN** 事件中必须包含 `course_cache_key` 或 `transcript_path`，以及 `period_id`、`subtitle_count`、`candidate_count` 这类 segmentation 上下文摘要

#### Scenario: Failure event avoids duplicating heavy raw payload
- **WHEN** 系统写入语义失败事件
- **THEN** 事件记录必须以轻量上下文为主，不得要求完整复制 prompt、原始响应正文或图片二进制
- **THEN** 若系统可获得对应 debug trace 标识，可以记录关联标识，但不得因此阻塞事件落盘

### Requirement: System SHALL provide offline summaries for collected failure events
系统 MUST 提供离线汇总能力，支持开发者在收集几天后快速查看 segmentation 语义失败的数量、分布和恢复情况。

#### Scenario: Developer summarizes several days of failure events
- **WHEN** 开发者指定一个日期范围运行汇总入口
- **THEN** 系统必须输出该范围内的总失败事件数、调用级恢复率以及按 `operation_name` 和 `error_code` 的聚合结果
- **THEN** 系统必须至少支持按 `model` 或 `course_cache_key` 输出 Top N 聚合结果，帮助识别集中模式

#### Scenario: No failure events exist in the requested range
- **WHEN** 开发者对一个没有事件数据的日期范围运行汇总入口
- **THEN** 系统必须返回明确的“无数据”结果
- **THEN** 系统不得把“目录不存在”或“空目录”解释为脚本错误

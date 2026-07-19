## ADDED Requirements

### Requirement: 总 change 只能在所有必需子 change 完成后完成

多用户总 change MUST 只根据必需子 change 的完成状态判断是否完成。必需子 change MUST 包括 `add-request-user-context`、`add-user-data-path-resolver`、`scope-course-content-by-user`、`scope-viewer-artifacts-by-user`、`scope-viewer-assets-by-user`、`scope-system-b-storage-by-user`、`scope-generation-output-by-user`、`scope-user-cache-by-user` 和 `migrate-default-user-data`。

一个必需子 change 只有在实现任务完成、实现与规范一致性验证通过并且已经归档后，MUST 被视为完成。总 change MUST NOT 因子 change 只完成 proposal、design、spec 或 tasks 而把它视为完成。

#### Scenario: 任一必需子 change 未完成

- **WHEN** 任一必需子 change 尚未完成实现、验证或归档
- **THEN** 总 change MUST 保持未完成状态
- **AND** 总 change MUST NOT 被归档

#### Scenario: 所有必需子 change 已完成

- **WHEN** 所有必需子 change 均已完成实现、通过一致性验证并归档
- **THEN** 总 change MAY 进入最终完成检查
- **AND** 维护者 MAY 在最终检查通过后归档总 change

### Requirement: 总 change 不得成为子领域的第二套规范

总 change MUST 只定义子 change 清单、依赖顺序、完成门槛和归档顺序。用户身份、用户路径、课程内容、材料读取、资源访问、System B 存储、生成产物、缓存和迁移的具体行为 MUST 由负责该领域的子 change 独立定义。

#### Scenario: 总 change 与子 change 描述冲突

- **WHEN** 总 change 的指导文字与负责该领域的子 change 正式 spec 冲突
- **THEN** 实现和验证 MUST 以负责该领域的子 change spec 为准
- **AND** 总 change 的指导文字 MUST 被修正

### Requirement: 可选子 change 不得阻塞当前总 change

`add-current-user-state-api` 和 `add-user-auth-management` MUST 作为当前阶段的可选子 change。它们未创建或未完成时，MUST NOT 单独阻塞当前总 change 完成。

#### Scenario: 可选子 change 尚未创建

- **WHEN** 所有必需子 change 均已完成，但一个或两个可选子 change 尚未创建
- **THEN** 总 change MAY 进入最终完成检查

### Requirement: 总 change 必须最后归档

总 change MUST 在所有必需子 change 归档之后归档，不得先于任一必需子 change 归档。

#### Scenario: 尝试提前归档总 change

- **WHEN** 任一必需子 change 仍处于未归档状态
- **THEN** 维护者 MUST NOT 归档总 change

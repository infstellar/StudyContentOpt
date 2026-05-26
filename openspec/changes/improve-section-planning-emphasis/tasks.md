## 1. Prompt 约束

- [x] 1.1 更新 `build_period_section_planning_prompt()`，加入“讲授时长是辅助证据，不是硬规则”的 section 分配原则。
- [x] 1.2 在 prompt 中明确高信息长时间内容和低信息长时间内容的区别，要求 planner 不因重复、互动、行政事务、等待或闲聊机械增加 section。
- [x] 1.3 在 prompt 中要求 `boundary_rationale` 解释 section 拆分依据，以及长时间内容未拆分时的原因。

## 2. 轻量校验

- [x] 2.1 扩展 `_normalize_period_section_plan()` 的输入或局部上下文，使其能基于 period 时长、字幕覆盖和必要 chunk 信息生成非阻断 validation issue。
- [x] 2.2 增加 period 较长或字幕较多但只有一个 section 的提醒，提示可能忽略老师重点分配。
- [x] 2.3 增加单个 section 覆盖字幕比例过大的提醒，提示可能把多个学习重点压在一起。
- [x] 2.4 增加 section 缺少合法字幕和 PPT 来源的提醒，提示规划依据不足。
- [x] 2.5 在可稳定映射 chunk 覆盖关系时，增加低信息 chunk 类型独立成 base section 的提醒。

## 3. 测试

- [x] 3.1 增加 section planning prompt 单元测试，确认 prompt 包含时长弱信号、低信息内容不机械拆分和 rationale 解释要求。
- [x] 3.2 增加 section plan validation 单元测试，覆盖单 section 过粗、section 覆盖范围过大、来源为空和低信息 section 提醒。
- [x] 3.3 运行 assembly 相关测试，确认新增 issue 不阻断现有 section plan、策略执行和 composition 流程。

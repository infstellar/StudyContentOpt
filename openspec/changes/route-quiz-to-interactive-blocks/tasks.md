## 1. Assembly 通道调整

- [x] 1.1 修改 `_build_adaptive_blocks_from_fragments()`，让结构化 quiz fragment 不再生成普通 `AdaptivePeriodBlock`。
- [x] 1.2 更新 assembly 单元测试，断言 quiz fragment 保留在 fragments 但不进入 `adaptive_period_blocks`。

## 2. Viewer 行为确认

- [x] 2.1 保持 viewer 从 quiz fragment 构造 `interactive_blocks` 的行为不变，并确认现有测试覆盖该路径。
- [x] 2.2 运行相关后端测试，覆盖 assembly quiz routing 与 viewer quiz interactive block。

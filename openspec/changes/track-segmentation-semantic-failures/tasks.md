## 1. 事件记录基础能力

- [ ] 1.1 在 `src/study_content_opt/config.py` 增加 segmentation 语义失败记录开关与输出目录配置
- [ ] 1.2 设计并实现带通用扩展字段的轻量事件 schema 与原子落盘 helper，按命名空间和日期目录写入单事件 JSON 文件
- [ ] 1.3 在 `src/study_content_opt/system_a/graphs/segmentation/nodes.py` 到 `llm_segmentation.py` 之间补充课程/period 级上下文传递对象

## 2. segmentation 失败接入

- [ ] 2.1 在 `period_segmentation` 语义校验失败路径中接入事件记录，确保重试中的失败也会被写入
- [ ] 2.2 在 `chunk_segmentation` 语义校验失败路径中接入事件记录，并记录 period 级上下文
- [ ] 2.3 明确事件中的 `error_code`、`attempt`、`final_outcome` 口径，并补充最终恢复/最终失败两类收尾逻辑

## 3. 汇总与验证

- [ ] 3.1 新增离线汇总脚本，支持按日期范围统计失败事件数、恢复率和 Top N 分布，并预留按 `failure_scope` 过滤的接口
- [ ] 3.2 在 `tests/test_segmentation_nodes.py` 与相关脚本测试中覆盖“重试中失败也被记录”“最终失败完整记录”“无数据范围汇总”场景
- [ ] 3.3 运行相关测试与一次端到端样例，确认记录结果足以支持后续几天的数据分析

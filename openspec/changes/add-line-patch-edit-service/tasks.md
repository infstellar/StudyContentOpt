## 1. 设计与模型

- [ ] 1.1 定义共享 line snapshot、patch target 和 patch record 数据模型
- [ ] 1.2 明确 period-section-line 坐标、expected_text 校验和冲突返回结构
- [ ] 1.3 确认本变更不引入新的 LLM operation_name，并记录无需更新 `config/llm_route_chains.yaml` 的原因

## 2. 基础服务实现

- [ ] 2.1 实现 section 到 line snapshot 的解析逻辑，保留空行并生成连续行号
- [ ] 2.2 实现 `insert_before`、`insert_after`、`replace_line`、`replace_range`、`delete_range` 的补丁应用流程
- [ ] 2.3 实现上下文校验、冲突拒绝和 patch record 输出
- [ ] 2.4 实现源内容不变、patched view 可重放的服务契约

## 3. 测试

- [ ] 3.1 添加 line snapshot 单元测试，覆盖空行、标题行和普通段落
- [ ] 3.2 添加补丁应用测试，覆盖插入、替换、删除和多次重放一致性
- [ ] 3.3 添加冲突测试，覆盖行号漂移、expected_text 不匹配和跨 period/section 误用

## 4. 后续接入准备

- [ ] 4.1 预留 System A PPT 插入接入点，确保后续可以用同一服务生成正文内插入计划
- [ ] 4.2 预留 System B 局部文本修改接入点，确保未来可以复用同一 patch 协议


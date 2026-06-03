## 1. 设计与模型

- [x] 1.1 定义共享 line snapshot、patch target 和 patch record 数据模型
- [x] 1.2 明确 period-section-line 坐标、`target + match + payload` 补丁结构和冲突返回结构
- [x] 1.3 确认本变更不引入新的 LLM operation_name，并记录无需更新 `config/llm_route_chains.yaml` 的原因
- [x] 1.4 在 `LearningMaterial` 中增加向后兼容的 `line_patches` 列表字段
- [x] 1.5 定义 patch batch 与版本元数据，明确 `base_version`、`result_version` 和 batch 内 patch 顺序
- [x] 1.6 定义 latest projection 缓存策略，明确只保留当前版本 line 视图
- [x] 1.7 新增共享模块边界设计，确保 line patch 服务位于 `src/study_content_opt/material_editing/` 且不依赖 System A/System B

## 2. 基础服务实现

- [x] 2.1 实现 section 到 line snapshot 的解析逻辑，保留空行并生成连续行号
- [x] 2.2 实现 `insert_before`、`insert_after`、`replace_line`、`replace_range`、`delete_range` 的补丁应用流程
- [x] 2.3 实现上下文校验、冲突拒绝和 patch record 输出
- [x] 2.4 实现源内容不变、patched view 可重放的服务契约
- [x] 2.5 拒绝跨 section 的 range patch，确保每个 patch 只作用于单个 section
- [x] 2.6 实现 patch batch 顺序执行、版本推进和批次冲突回滚
- [x] 2.7 实现 latest projection 缓存，只保留当前版本的 line 视图
- [x] 2.8 校验 patch 请求携带的 `base_version` 必须等于当前 latest projection 版本
- [x] 2.9 实现从源 section 内容和持久化 patch batch 重建 latest projection 的流程
- [x] 2.10 规范 range 操作的 `match.text` 为目标物理行按 `\n` 拼接后的原文

## 3. 测试

- [x] 3.1 添加 line snapshot 单元测试，覆盖空行、标题行和普通段落
- [x] 3.2 添加补丁应用测试，覆盖插入、替换、删除和多次重放一致性
- [x] 3.3 添加冲突测试，覆盖行号漂移、`match.text` 不匹配和跨 period/section 误用
- [x] 3.4 添加 `line_patches` 序列化兼容测试，确认历史产物缺少该字段时仍可加载
- [x] 3.5 添加 batch 版本测试，覆盖多个 patch 共用一个版本推进结果的行为
- [x] 3.6 添加 latest projection 测试，覆盖仅缓存最新版本且拒绝过期 `base_version` 的行为
- [x] 3.7 添加 projection 重建测试，覆盖重新加载 `learning_material.json` 后从 patch log 恢复 latest projection
- [x] 3.8 添加共享模块边界测试或静态检查，确保 `material_editing` 不 import `system_a` 或 `system_b`

## 4. 后续接入准备

- [x] 4.1 预留 System A PPT 插入接入点，确保后续可以用同一服务生成正文内插入计划
- [x] 4.2 预留 System B 局部文本修改接入点，确保未来可以复用同一 patch 协议

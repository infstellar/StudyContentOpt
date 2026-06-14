## Why

当前共享 line patch 服务按顺序应用同一 batch 内的 patch，导致前一条插入或删除会改变后一条 patch 的行号含义。PPT 插入和未来 System B 局部编辑都更像 Codex/Claude/opencode 的补丁机制：LLM 基于同一个正文版本输出一组 edits，这组 edits 应共同作用于同一个 base snapshot。

## What Changes

- 将 line patch batch 的语义从“顺序行号应用”升级为“同 base snapshot 原子应用”。
- 同一 batch 内所有 patch 的 `target.start_line/end_line` 都解释为 `base_version` 对应的 line snapshot 坐标，而不是前序 patch 应用后的 working projection 坐标。
- `line_number` 保留为快速定位 hint；`match.text` 或内容指纹作为主要锚点和冲突校验依据。
- batch 应先在 base snapshot 上统一校验全部 patch；任一 patch 冲突则整批拒绝，不写入任何 patch record。
- batch 应在校验通过后一次性生成 result projection，并由服务内部处理插入、替换、删除带来的行号位移。
- 明确同一行多个 `insert_before` / `insert_after` 允许存在，并按 `patch_sequence` 稳定排序。
- 明确重叠 `replace_range` / `delete_range`、多个替换同一区间、以及对被替换或删除范围的冲突编辑应拒绝。
- 移除 PPT 插入适配层为了避免行号漂移而做的倒序应用 workaround，改为依赖共享服务的 base snapshot batch 语义。
- 保持 `LearningMaterial.line_patches` 的持久化结构和版本链路兼容，不新增 LLM operation_name。

## Capabilities

### New Capabilities
- `line-patch-batch-apply`: 定义共享 line patch batch 基于同一 base snapshot 原子校验与应用的行为，供 System A 和 System B 复用。

### Modified Capabilities
- 无。

## Impact

- 影响 `src/study_content_opt/material_editing/` 中 patch batch 应用、projection 重建、冲突检测和版本推进逻辑。
- 影响 System A PPT 插入适配器：不再需要对同一 section 的插入请求倒序排序。
- 影响已有 line patch 单元测试：需要把“batch 内后续 patch 基于前序 patch 后文本”的旧断言改为“batch 内所有 patch 基于 base snapshot”。
- 影响 viewer 和 artifact 输出的间接行为：它们应继续通过 latest projection 读取最终 patched content，但重建逻辑必须遵循新 batch 语义。
- 不影响 LLM 路由配置，不需要修改 `config/llm_route_chains.yaml` 或示例配置。

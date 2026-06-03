## Why

当前系统已经能生成按 period 和 section 组织的学习材料，但还没有一套统一的 line 级编辑协议。若后续要在正文中插入 PPT，或让 System B 对局部文本做精细修改，各自单独实现行号定位都会很脆，也不利于复用和校验。

## What Changes

- 新增一个共享的 line patch 编辑基础服务，提供 period-section-line 级别的定位、校验和补丁应用能力。
- 将正文切分为可编辑的行快照，允许以 `period_id + section_id + line_id` 作为编辑坐标。
- 支持常见的 line 级操作，包括在某行前后插入、替换单行、替换区间和删除区间。
- 引入统一的 `target + match + payload` 补丁协议，使用匹配文本或内容指纹防止行号漂移导致误改。
- 保持源内容不变，将补丁记录保存到 `learning_material.json` 的独立 `line_patches` 列表，便于回放、重算和冲突诊断。
- 引入批次级版本模型，每次编辑以一个 `patch_batch` 为单位推进 `base_version -> result_version`，方便后续补丁基于最新投影继续编辑。
- 行号与 line snapshot 始终基于最新投影生成，缓存只保留最新版本，下一次 LLM 只能基于当前最新版本继续编辑。
- 为后续 System A 的 PPT 插入和 System B 的局部文本修改提供统一基础设施。

## Capabilities

### New Capabilities
- `line-patch-edit-service`: 提供 line 级编辑坐标、补丁模型、校验与应用能力，供 System A 和 System B 复用。

### Modified Capabilities
- 无。

## Impact

- 影响共享服务层、学习材料内容表示、后续 PPT 插入流程和 System B 的局部文本修改能力。
- 可能新增 line 快照、line patch 记录和 `LearningMaterial.line_patches` 字段，以及相应的测试。
- 可能新增 patch batch 与版本元数据，用于记录一次编辑轮次的输入版本、输出版本和批次内补丁顺序。
- 可能新增 latest projection 缓存字段或辅助结构，用于只保留当前版本的 line 视图。
- 不新增 LLM operation_name，因此不需要同步修改 `config/llm_route_chains.yaml` 或 `config/llm_route_chains.example.yaml`。

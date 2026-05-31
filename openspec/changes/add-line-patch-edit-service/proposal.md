## Why

当前系统已经能生成按 period 和 section 组织的学习材料，但还没有一套统一的 line 级编辑协议。若后续要在正文中插入 PPT，或让 System B 对局部文本做精细修改，各自单独实现行号定位都会很脆，也不利于复用和校验。

## What Changes

- 新增一个共享的 line patch 编辑基础服务，提供 period-section-line 级别的定位、校验和补丁应用能力。
- 将正文切分为可编辑的行快照，允许以 `period_id + section_id + line_id` 作为编辑坐标。
- 支持常见的 line 级操作，包括在某行前后插入、替换单行、替换区间和删除区间。
- 引入上下文校验机制，使用期望文本或内容指纹防止行号漂移导致误改。
- 保持源内容不变，将补丁记录与渲染结果分离保存，便于回放、重算和冲突诊断。
- 为后续 System A 的 PPT 插入和 System B 的局部文本修改提供统一基础设施。

## Capabilities

### New Capabilities
- `line-patch-edit-service`: 提供 line 级编辑坐标、补丁模型、校验与应用能力，供 System A 和 System B 复用。

### Modified Capabilities
- 无。

## Impact

- 影响共享服务层、学习材料内容表示、后续 PPT 插入流程和 System B 的局部文本修改能力。
- 可能新增 line 快照与 patch 记录的数据结构，以及相应的测试。
- 不新增 LLM operation_name，因此不需要同步修改 `config/llm_route_chains.yaml` 或 `config/llm_route_chains.example.yaml`。


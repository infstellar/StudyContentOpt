## Why

当前 `learning_material.json` 和 viewer 的 typed JSON 响应会把大量可选字段序列化为 `null`，导致产物噪声偏高，也让“字段缺失”和“字段显式为空”这两种本项目中语义等价的状态在输出层看起来过于啰嗦。对于 `omission_reason`、`explanation` 这类互斥可选字段，省略空字段会更贴近真实信息密度，也更方便调试与对比产物。

## What Changes

- 在 assembly 落盘 `learning_material.json` 时，对可选 `None` 字段使用 `exclude_none=True`，不再把空字段写成 `null`。
- 在 viewer/BFF 的 typed JSON 响应中，同步省略值为 `None` 的可选字段，保持接口输出风格与最终产物一致。
- 保持读取兼容：历史产物中已经存在的显式 `null` 字段仍然必须可被正常读取和渲染。
- 本次不修改字段语义，不移除模型中的可选字段定义，也不改动与本目标无关的内部缓存或调试输出。

## Capabilities

### New Capabilities
- `optional-field-omission`: 最终学习材料产物和 viewer typed API 在输出 JSON 时省略值为 `None` 的可选字段，同时保持对历史显式 `null` 产物的读取兼容。

### Modified Capabilities

## Impact

- 受影响后端模块：
  - `src/study_content_opt/system_a/graphs/assembly/nodes.py`
  - `src/study_content_opt/webapp/main.py`
  - `src/study_content_opt/webapp/service.py`
  - `src/study_content_opt/webapp/models.py`
- 受影响测试：
  - `tests/test_webapp_api.py`
  - 与 `learning_material.json` 落盘或快照相关的 assembly 测试
- 兼容性影响：
  - 下游消费者需要把“字段缺失”和“字段为 null”都视为可选字段未提供
  - 历史产物无需迁移，继续按现有读取链路兼容

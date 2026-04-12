## Why

当前 viewer 右侧只有课程级 Metadata，无法直接展示“当前 period 的讲解时长、当前输出字数、按字数估算的阅读用时”这类与单个 period 强相关的信息。与此同时，这些指标不仅是界面展示需求，还被明确预期为后续下游调用复用的数据，因此现在需要把它们从临时 UI 计算提升为稳定的 period 级数据契约。

## What Changes

- 为学习材料产物新增 period 级 metadata/metrics 能力，统一承载单个 period 的实际时长、输出字数和预测用时等派生指标。
- 为 viewer DTO 新增 period 级 metadata 字段，使前端不必自行重复计算，也为未来下游接口复用保留统一入口。
- 在前端右侧保留现有课程级 Metadata 卡片，并新增独立的 `Period Metadata` 卡片，展示当前选中 period 的关键指标。
- 明确“输出字数”和“预测用时”的计算口径与方法标识，避免中英混排、Markdown 标记和历史产物兼容导致不同层各算各的。
- 为旧产物和缺失 metadata 的情况保留兼容行为，确保 viewer 在增量上线后仍能读取历史 `learning_material.json`。

## Capabilities

### New Capabilities
- `period-metadata-metrics`: 为每个 period 产出可复用的 metadata/metrics，并在 viewer 中以独立 Period Metadata 卡片展示。

### Modified Capabilities
- 无

## Impact

- 受影响代码：
  - `src/study_content_opt/system_a/graphs/assembly/models.py`
  - `src/study_content_opt/system_a/graphs/assembly/nodes.py`
  - `src/study_content_opt/webapp/models.py`
  - `src/study_content_opt/webapp/service.py`
  - `frontend/render-basic/src/types.ts`
  - `frontend/render-basic/src/App.vue`
  - 相关 API / assembly / viewer 测试
- 受影响数据：
  - `learning_material.json` 新增 period 级 metadata/metrics 结构
- 受影响系统：
  - assembly 产物落盘
  - viewer/BFF DTO 组装
  - 前端右侧 metadata 展示区

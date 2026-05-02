## Why

当前 viewer 里的 period 只有标题、教学目标和若干元信息，用户很难快速理解这一段到底在讲什么、这段的学习目标是什么。更关键的是，现有代码里的 `period_summary` 其实还只是临时占位，不能代表一个真正稳定、每个 period 固定生成一次的内容摘要。

## What Changes

- 为每个 `period` 引入独立的 `period_summary`，作为 period 级固定产物而不是可选策略输出。
- `period_summary` 由专门的 period 摘要生成流程产出，每个 period 固定生成 1 条，不走普通策略注册与编排路径。
- `period_summary` 需要同时概括该 period 的核心内容和教学目标，长度控制在 50~300 字。
- 将该字段透传到 viewer DTO，并在前端当前 period 的信息区展示。
- 对历史产物保留兼容：缺失 `period_summary` 时页面仍可正常打开。

## Capabilities

### New Capabilities
- `period-summary`: 为每个 period 生成并展示固定的 period 级摘要。

### Modified Capabilities
- 无

## Impact

- 受影响代码：
  - `src/study_content_opt/domain/models.py`
  - `src/study_content_opt/system_a/graphs/assembly/*`
  - `src/study_content_opt/webapp/models.py`
  - `src/study_content_opt/webapp/service.py`
  - `frontend/render-basic/src/types.ts`
  - `frontend/render-basic/src/App.vue`
  - 相关测试
- 受影响数据：
  - `learning_material.json` 的 period 级数据结构
  - viewer API 返回的 `periods[]`
- 受影响系统：
  - period 摘要生成
  - viewer 展示
  - 历史产物兼容

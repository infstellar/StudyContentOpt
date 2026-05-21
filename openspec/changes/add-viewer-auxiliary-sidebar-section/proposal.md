## Why

当前左侧栏只承载 `Materials` 和 `Periods`。对于行政安排、作业提醒、考试通知这类非教学主线内容，直接塞进 periods 会污染阅读结构，但完全不展示又会让用户找不到。因此需要在左侧栏增加一个独立的辅助入口区，把这类内容统一收纳到教学主线之外。

## What Changes

- 在左侧栏的 `Periods` 下方新增一个独立的辅助区，界面文案可采用“附加内容”，不混入 period 列表。
- 辅助区首版提供“行政安排”入口，用于集中展示所有被标记出来的非主线字幕条目。
- 点击辅助入口后，主内容区切换到对应的辅助内容视图，展示条目列表或空状态，不影响 period 导航语义。
- 行政安排入口按 period、时间顺序和原始来源展示条目，保留字幕原文、所属 period、时间范围和标记信息。
- 该辅助区为后续扩展预留位置，未来可继续承载课程资料、历史问答或其他非 period 内容入口。
- **BREAKING** 左侧栏不再只以 period 为唯一内容分组；辅助入口将作为独立导航层级出现。

## Capabilities

### New Capabilities
- `viewer-sidebar-auxiliary-section`: 为 viewer 左侧栏增加独立的辅助入口区，并展示首个辅助入口“行政安排”。

### Modified Capabilities
- 无

## Impact

- 前端 `frontend/render-basic/src/App.vue` 需要在左侧栏增加辅助区渲染与入口状态管理。
- 前端 `frontend/render-basic/src/types.ts` 需要补充辅助入口所需的 viewer 数据类型。
- 后端 `src/study_content_opt/webapp/service.py` 需要把可展示的标记字幕整理成 viewer 可消费的数据。
- 相关 API 与测试需要覆盖辅助区展示、条目顺序、空状态和历史材料兼容性。

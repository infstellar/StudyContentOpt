## 1. 产物模型与指标生成

- [x] 1.1 在 `src/study_content_opt/system_a/graphs/assembly/models.py` 中新增 period 级 metadata/metrics 数据结构，并把它接入 `LearningMaterial`
- [x] 1.2 在 `src/study_content_opt/system_a/graphs/assembly/nodes.py` 中实现基于 period 与 `within_period` sections 的指标生成逻辑，产出实际时长、输出文本单位数、预测用时及方法标识
- [x] 1.3 为预测用时所需的固定速率增加配置入口或等价常量承载，并在实现中明确估算语义

## 2. Viewer DTO 与兼容读取

- [x] 2.1 在 `src/study_content_opt/webapp/models.py` 中为 `ViewerPeriod` 新增 period metadata/metrics DTO，并保持新字段可选以兼容历史产物
- [x] 2.2 在 `src/study_content_opt/webapp/service.py` 中按 `period_id` 透传 period metadata/metrics 到 `ViewerPeriod`，缺失时提供安全回退
- [x] 2.3 更新前端 `frontend/render-basic/src/types.ts`，使 viewer API 类型与新的 period metadata/metrics 契约保持一致

## 3. 前端展示

- [x] 3.1 在 `frontend/render-basic/src/App.vue` 中保留现有课程级 Metadata 卡片，并新增独立的 `Period Metadata` 卡片展示当前选中 period 的指标
- [x] 3.2 为 period metadata 的展示补充必要的格式化逻辑，区分真实时长、输出文本单位数与预测用时
- [x] 3.3 调整 `frontend/render-basic/src/style.css`，确保新增卡片在桌面与移动布局下都与现有右侧信息区协调共存

## 4. 测试与验证

- [x] 4.1 在 `tests/test_webapp_api.py` 中补充 viewer API 契约测试，验证 period metadata/metrics 会随 `periods` 一起返回
- [x] 4.2 为 assembly 产物新增测试，验证 period metadata/metrics 的基本生成规则、方法标识和历史产物兼容要求
- [x] 4.3 运行相关后后端与前端验证步骤，确认旧产物可正常打开，且 `Period Metadata` 卡片会随当前 period 切换更新

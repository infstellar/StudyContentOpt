## 1. 数据模型与生成流程

- [x] 1.1 在 period 级数据模型中新增 `period_summary` 字段，并明确默认值与兼容行为
- [x] 1.2 新增独立的 period 摘要生成流程，输入 period 标题、教学目标、chunk 摘要和必要的 section 线索
- [x] 1.3 将摘要生成接入 assembly 流程，确保每个 period 固定产出一条摘要

## 2. 产物与接口透传

- [x] 2.1 将 `period_summary` 写入最终学习材料产物
- [x] 2.2 在 viewer DTO 中透传 `period_summary`
- [x] 2.3 补充历史产物缺失摘要时的兼容处理

## 3. 前端展示

- [x] 3.1 在 viewer 当前 period 信息区展示 `period_summary`
- [x] 3.2 保证切换 period 时摘要内容同步更新
- [x] 3.3 处理摘要缺失时的空态展示

## 4. 测试与验证

- [x] 4.1 为摘要生成补充后端测试，覆盖长度约束和必生成行为
- [x] 4.2 为 viewer DTO 和前端展示补充兼容与渲染测试
- [x] 4.3 运行相关测试并确认新旧产物均可打开

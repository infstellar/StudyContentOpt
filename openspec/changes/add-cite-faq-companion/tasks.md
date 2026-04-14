## 1. FAQ 结构化输出

- [x] 1.1 为 FAQ 策略新增专用结构化返回 schema，约束单条问答的 `question`、`answer` 与载荷类型字段。
- [x] 1.2 扩展通用 `StrategyFragment` 模型以支持结构化载荷，并为 FAQ 载荷定义带 `kind` 的类型。
- [x] 1.3 调整 FAQ 策略执行逻辑，使其按“一个 fragment 对应一个问答”产出结果，并由代码合成兼容用的 Markdown `content`。

## 2. Viewer 数据透传

- [x] 2.1 扩展 viewer/BFF DTO，使 `ViewerCitationSource` 能携带 FAQ 结构化载荷。
- [x] 2.2 更新材料适配服务，把 FAQ fragment 的结构化载荷透传到 cite source，同时保持非 FAQ 来源行为不变。
- [x] 2.3 为 FAQ `content` 合成与 cite source 透传补充后端测试，覆盖 FAQ 与非 FAQ 两类来源。

## 3. Cite Companion 渲染

- [x] 3.1 在前端 cite 面板中增加 FAQ 结构化载荷分发逻辑，FAQ 来源优先走交互式组件，其他来源继续走 Markdown 详情。
- [x] 3.2 实现 FAQ companion 组件，至少支持“显示问题”“展开/收起答案”两种状态。
- [x] 3.3 为 cite FAQ 渲染补充前端测试，覆盖 FAQ 交互视图与 Markdown 回退视图。

## 4. 回归与体验校验

- [x] 4.1 使用现有 FAQ 产物验证一个 cite token 对应一个 FAQ companion 的端到端阅读路径。
- [x] 4.2 使用非 FAQ 产物验证 cite 预览、固定弹层和来源详情 Markdown 未发生回归。
- [x] 4.3 记录默认展开策略与原文是否并列展示的实现决定，并在必要时同步更新设计文档。

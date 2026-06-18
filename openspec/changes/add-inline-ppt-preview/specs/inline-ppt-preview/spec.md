## ADDED Requirements

### Requirement: 正文 PPT 图片必须可打开大图预览

viewer SHALL 允许用户从正文流中打开由 PPT line patch 插入的 Markdown 图片大图预览。该交互 MUST 支持鼠标点击和键盘操作，并 MUST 使用与右侧 slide 侧栏相近的预览层体验。

#### Scenario: 点击正文 PPT 图片打开预览

- **WHEN** 用户在材料详情页点击正文 section 内由 PPT line patch 插入的图片
- **THEN** viewer SHALL 打开大图预览层
- **AND** 预览层 SHALL 显示被点击图片的放大版本

#### Scenario: 键盘打开正文 PPT 图片预览

- **WHEN** 用户通过键盘聚焦正文内可预览的 PPT 图片并按下 Enter 或 Space
- **THEN** viewer SHALL 打开该图片的大图预览层
- **AND** 焦点操作 SHALL NOT 触发 cite hover 或其他正文交互

### Requirement: 正文 PPT 图片预览必须提供稳定关闭机制

viewer SHALL 为正文 PPT 图片预览提供与 slide 侧栏预览一致的关闭入口。预览打开后，用户 MUST 能通过关闭按钮、点击遮罩和 Escape 关闭预览。

#### Scenario: 关闭按钮关闭预览

- **WHEN** 正文 PPT 图片预览层已打开且用户点击关闭按钮
- **THEN** viewer SHALL 关闭预览层
- **AND** 正文阅读位置 SHALL 保持稳定

#### Scenario: Escape 关闭预览

- **WHEN** 正文 PPT 图片预览层已打开且用户按下 Escape
- **THEN** viewer SHALL 关闭预览层

#### Scenario: 点击遮罩关闭预览

- **WHEN** 正文 PPT 图片预览层已打开且用户点击图片内容外的遮罩区域
- **THEN** viewer SHALL 关闭预览层

### Requirement: 预览层必须复用可用 slide 元数据并支持降级

viewer SHALL 在正文图片 URL 能匹配当前材料 slide 数据时复用对应 slide 元数据。若无法匹配，viewer MUST 仍能基于图片 URL、alt 文本和邻近 caption 打开轻量预览，而不得阻断放大查看。

#### Scenario: 匹配到当前 period slide

- **WHEN** 正文 PPT 图片 URL 与当前 period 的某个 `ViewerSlide.image_url` 匹配
- **THEN** 预览层 SHALL 展示该 slide 的页码或 slide id
- **AND** 预览层 MAY 展示该 slide 的摘要、抽取文字或公式说明

#### Scenario: 未匹配到 slide 元数据

- **WHEN** 正文 PPT 图片 URL 无法匹配任何已知 slide 或 cite slide 来源
- **THEN** viewer SHALL 仍然打开大图预览层
- **AND** 预览层 SHALL 使用图片 alt 文本或邻近 caption 作为说明信息

### Requirement: 正文 PPT 图片必须具备可识别的可交互样式

viewer SHALL 让正文内可预览的 PPT 图片呈现为可交互元素。图片 MUST 在桌面和移动宽度下保持响应式显示，不得横向撑破正文容器。

#### Scenario: 可交互样式

- **WHEN** 正文 section 渲染出可预览 PPT 图片
- **THEN** 图片 SHALL 显示 `zoom-in` 指针反馈或等价视觉提示
- **AND** 图片 SHALL 具备可见的键盘 focus 样式

#### Scenario: 移动宽度不溢出

- **WHEN** viewer 在移动宽度下显示包含正文 PPT 图片的 section
- **THEN** 图片 SHALL 不横向溢出正文容器
- **AND** 图片预览层 SHALL 在视口内保持可用

### Requirement: 正文 PPT 图片预览不得破坏既有阅读交互

viewer SHALL 保持右侧 slide 侧栏预览、cite hover、pinned cite 面板、提问入口和文本润色入口的既有行为。正文图片事件处理 MUST NOT 捕获或改变这些交互的目标事件。

#### Scenario: 右侧 slide 侧栏预览仍可用

- **WHEN** 用户点击右侧 slide 侧栏中的 slide 缩略图
- **THEN** viewer SHALL 继续打开该 slide 的预览层
- **AND** 该行为 SHALL NOT 依赖正文 PPT 图片是否存在

#### Scenario: cite 交互仍可用

- **WHEN** 用户在包含正文 PPT 图片的 section 中 hover 或点击 cite token
- **THEN** viewer SHALL 按原有规则展示 cite 预览或 pinned cite 面板
- **AND** 正文图片预览逻辑 SHALL NOT 把 cite token 事件识别为图片预览事件

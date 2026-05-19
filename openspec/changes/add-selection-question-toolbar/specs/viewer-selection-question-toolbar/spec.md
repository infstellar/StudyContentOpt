## ADDED Requirements

### Requirement: Viewer SHALL show a selection toolbar for valid reading text selections

viewer 在支持提问能力的材料中，用户在单个 section 的阅读正文内选中非空文本后，系统 SHALL 在选区附近显示轻量浮动工具栏。工具栏 MUST 至少包含“提问”动作，并 MUST 不修改正文 DOM 或 MathJax 渲染节点。

#### Scenario: 显示正文选区工具栏
- **WHEN** 用户在一个可提问材料的单个 section 正文内选中非空文本
- **THEN** viewer 在选区附近显示选区工具栏
- **AND** 工具栏包含“提问”动作

#### Scenario: 空选区不显示工具栏
- **WHEN** 用户点击正文但没有选中非空文本
- **THEN** viewer 不显示选区工具栏

#### Scenario: 跨 section 选区不显示工具栏
- **WHEN** 用户选区跨出当前 section 阅读正文
- **THEN** viewer 不显示选区工具栏

#### Scenario: 公式选区不破坏 MathJax
- **WHEN** 用户选中 MathJax 渲染后的公式文本
- **THEN** viewer 可以基于浏览器 Selection 读取选中文本
- **AND** viewer MUST NOT 向公式或正文内容中插入高亮包装节点
- **AND** 已渲染公式仍保持可见且不触发正文重新渲染异常

### Requirement: Selection question action SHALL reuse the existing question flow

用户从选区工具栏点击“提问”后，viewer SHALL 复用现有提问 composer、现有提交接口和 section 会话流程。提交 payload MUST 使用当前 section anchor 和原始 section context excerpt，并把冻结的选区文本作为 `selected_text`。

#### Scenario: 从选区工具栏打开提问面板
- **WHEN** 用户在 section 正文中选中文本并点击选区工具栏的“提问”
- **THEN** viewer 打开按需浮动提问面板
- **AND** 提问面板目标绑定到该 section
- **AND** 提问面板保存本次选区文本
- **AND** 提问面板显示当前 period 和 section 信息，便于用户确认上下文

#### Scenario: 选区提问面板显示上下文
- **WHEN** 选区工具栏触发的浮动提问面板已经打开
- **THEN** viewer 显示当前 period 标题或 period_id
- **AND** viewer 显示当前 section 的 content_type 或 section_id

#### Scenario: 选区提问提交 section payload
- **WHEN** 用户通过选区工具栏打开提问面板并提交问题
- **THEN** viewer 调用现有提问提交接口
- **AND** payload 包含该 section 的 `anchor_type`、`period_id` 和 `section_id`
- **AND** payload 的 `selected_text` 等于用户点击“提问”时冻结的选区文本
- **AND** payload 的 `context_excerpt` 来自原始 section 文本

#### Scenario: 继续追问保留会话上下文
- **WHEN** 用户在已有 section 会话面板中继续提交问题
- **THEN** viewer 继续携带当前 `conversation_id`
- **AND** 不因提问面板改为浮动层而丢失历史消息展示

### Requirement: Question composer SHALL be displayed on demand as a floating panel

viewer SHALL 移除右侧常驻提问框占位，改为仅在 section 提问、cite 详情提问、历史会话或选区工具栏触发后显示浮动提问面板。所有入口 MUST 复用同一个 composer 状态、输入框、提交状态、历史消息和回答展示逻辑。

#### Scenario: 默认不显示提问面板
- **WHEN** viewer 初次加载材料且用户尚未触发提问或历史会话
- **THEN** 右侧面板不显示常驻提问框
- **AND** 页面中不显示提问输入框

#### Scenario: section 提问入口打开浮动面板
- **WHEN** 用户点击 section 工具条中的“提问”
- **THEN** viewer 打开同一个浮动提问面板
- **AND** 提交行为仍复用现有 section 提问 payload

#### Scenario: cite 详情提问入口打开浮动面板
- **WHEN** 用户在 cite 详情中点击“提问”
- **THEN** viewer 打开同一个浮动提问面板
- **AND** 提交行为仍复用现有 fragment/cite 提问 payload

#### Scenario: 历史会话入口打开浮动面板
- **WHEN** 用户点击 section 历史会话入口
- **THEN** viewer 在浮动提问面板中展示历史消息流
- **AND** 用户可以在同一会话中继续追问

### Requirement: Floating toolbar and question panel SHALL dismiss predictably

viewer SHALL 在用户清除选区、点击工具栏和提问面板外部、按下 Esc、切换材料或切换 period 时收起选区工具栏。提问面板关闭时 SHALL 只清理当前前端输入状态，不删除或修改已持久化会话。

#### Scenario: 点击外部收起选区工具栏
- **WHEN** 选区工具栏正在显示且用户点击工具栏外部区域
- **THEN** viewer 收起选区工具栏

#### Scenario: Esc 收起浮动交互
- **WHEN** 选区工具栏或浮动提问面板正在显示且用户按下 Esc
- **THEN** viewer 收起当前浮动交互

#### Scenario: 关闭提问面板不删除会话
- **WHEN** 用户关闭浮动提问面板
- **THEN** viewer 清理当前输入与提交状态
- **AND** 已保存的后端会话和消息不被删除

## ADDED Requirements

### Requirement: Viewer MUST present a course question workspace with a history sidebar
Vue 阅读器 MUST 在提问浮窗中提供一个课程级工作区。工作区 MUST 包含左侧历史会话栏、右侧当前线程消息区和新会话入口，并且 MUST 让用户在当前课程范围内浏览、切换和继续历史 conversation。

#### Scenario: 用户打开课程工作区
- **WHEN** 用户在阅读器中打开提问入口
- **THEN** 系统显示课程工作区
- **AND** 左侧栏展示当前课程的历史 conversation 列表
- **AND** 右侧区域展示当前 active conversation 的消息流与输入区

#### Scenario: 左侧栏能区分历史线程
- **WHEN** 左侧栏展示多个 conversation
- **THEN** 每个条目 MUST 让用户区分其来源、最近更新时间或消息预览
- **AND** 用户能够从中选择任意一条线程作为当前会话

### Requirement: Viewer MUST support explicit new conversation creation
工作区 MUST 提供“新会话”入口。用户点击后 MUST 创建一个新的 conversation 草稿，并把当前 section、cite/fragment 或选区作为 origin anchor 带入，但不得自动继承其他历史线程的 `conversation_id`。

#### Scenario: 从 section 发起新会话
- **WHEN** 用户在某个 section 点击“提问”并选择新会话
- **THEN** 系统创建新的 conversation 草稿
- **AND** 该草稿保留当前 section 的上下文锚点
- **AND** 该草稿不带入任何旧 conversation_id

#### Scenario: 从 cite 或选区发起新会话
- **WHEN** 用户从 cite/fragment 详情或正文选区进入提问
- **THEN** 系统仍然创建新的 conversation 草稿
- **AND** 左侧栏不会因为锚点相同而自动切回某个旧线程

### Requirement: Viewer MUST keep the workspace open until an explicit close action
工作区 MUST 作为持久在线浮窗存在。背景点击、普通阅读操作或切换正文内容 MUST NOT 自动关闭工作区；只有显式关闭按钮、Esc 键或切换课程/材料时才可以收起。

#### Scenario: 背景点击不会关闭工作区
- **WHEN** 用户在工作区外部点击正文或侧栏背景
- **THEN** 工作区保持打开
- **AND** 当前 active conversation 状态不丢失

#### Scenario: 显式关闭可收起工作区
- **WHEN** 用户点击关闭按钮或按下 Esc
- **THEN** 工作区收起
- **AND** 重新打开后仍能通过历史会话列表恢复线程

### Requirement: Viewer MUST keep current thread and sidebar state synchronized
当用户在左侧栏切换历史 conversation，右侧线程区 MUST 立即切换到对应消息流；当用户在当前线程中继续追问时，当前 conversation MUST 保持选中状态，并在会话列表中体现最新活跃状态。

#### Scenario: 切换历史线程
- **WHEN** 用户从左侧栏选择另一条 conversation
- **THEN** 右侧区域切换到该 conversation 的完整消息流
- **AND** 该 conversation 成为当前 active thread

#### Scenario: 当前线程继续追问后更新时间更新
- **WHEN** 用户在当前 active conversation 中发送新问题
- **THEN** 该 conversation 的最近活跃时间或预览状态更新
- **AND** 左侧栏能够反映出这条线程刚刚发生过交互

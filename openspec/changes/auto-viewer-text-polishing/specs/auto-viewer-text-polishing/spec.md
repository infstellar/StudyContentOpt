## ADDED Requirements

### Requirement: 自动润色默认启动

系统 SHALL 在 viewer 文本润色能力可用时默认开启自动润色，并在用户看到符合条件的正文时自动发起润色请求。

#### Scenario: section 进入视口自动润色

- **WHEN** 文本润色能力可用，自动润色处于开启状态，且某个达到最小长度阈值的 section 进入视口
- **THEN** 前端 SHALL 自动向后端发起该 section 的润色请求

#### Scenario: 不润色不可见 section

- **WHEN** 文本润色能力可用，自动润色处于开启状态，但某个 section 尚未进入视口
- **THEN** 前端 MUST NOT 为该 section 发起润色请求

#### Scenario: 能力不可用时不自动润色

- **WHEN** 后端 capabilities 表明 viewer 文本润色不可用
- **THEN** 前端 MUST NOT 自动发起 section 或 fragment/source 润色请求

### Requirement: 打开来源详情自动润色

系统 SHALL 在用户点开 citation source / fragment 详情时，对符合条件的来源正文自动发起润色请求。

#### Scenario: 来源详情打开后自动润色

- **WHEN** 文本润色能力可用，自动润色处于开启状态，且用户固定打开一个达到最小长度阈值的 citation source / fragment 详情
- **THEN** 前端 SHALL 自动向后端发起该来源正文的润色请求

#### Scenario: 未打开来源不自动润色

- **WHEN** 某个 citation source / fragment 仅存在于 section 的引用列表中，但用户尚未打开其详情
- **THEN** 前端 MUST NOT 为该来源正文发起润色请求

### Requirement: 全局自动润色开关

系统 SHALL 提供会话级全局自动润色开关，默认开启，并允许用户停止后续自动润色请求。

#### Scenario: 用户关闭自动润色

- **WHEN** 用户关闭全局自动润色开关
- **THEN** 前端 MUST NOT 为后续进入视口的 section 和后续打开的 citation source / fragment 自动发起润色请求

#### Scenario: 用户重新开启自动润色

- **WHEN** 用户重新开启全局自动润色开关
- **THEN** 前端 SHALL 对当前可见且符合条件、尚无成功润色结果的 section 触发润色检查

### Requirement: 顶部开关只控制自动润色

系统 SHALL 使用顶部全局按钮控制是否自动发起润色请求，且该按钮 MUST NOT 承担单个目标的原文 / 润色版显示切换职责。

#### Scenario: 顶部按钮关闭自动请求

- **WHEN** 用户通过顶部按钮关闭自动润色
- **THEN** 前端 MUST NOT 为后续进入视口或后续打开详情的目标自动发起润色请求

#### Scenario: 顶部按钮不覆盖局部显示

- **WHEN** 某个目标已有成功润色结果，且用户切换顶部自动润色开关
- **THEN** 前端 MUST NOT 因顶部开关变化而强制切换该目标当前显示的原文或润色版

### Requirement: 局部按钮切换原文与润色版

系统 SHALL 为已有成功润色结果的 section 和 citation source / fragment 提供局部显示切换按钮，并且该切换 MUST NOT 修改原始学习材料数据。

#### Scenario: 成功润色后默认显示润色版

- **WHEN** section 或 citation source / fragment 的自动润色请求成功返回润色文本
- **THEN** 前端 SHALL 默认展示润色版文本

#### Scenario: 用户切回原文

- **WHEN** 某个目标已有成功润色结果，且用户选择查看原文
- **THEN** 前端 SHALL 展示该目标的原始文本，并保留已缓存的润色结果以便再次切换

#### Scenario: 局部按钮不主动启动润色

- **WHEN** 某个目标尚无成功润色结果
- **THEN** 前端 MUST NOT 将该目标的局部显示按钮作为主动发起润色请求的入口

#### Scenario: 提问上下文保持原文

- **WHEN** 用户在展示润色版时对 section 或 citation source / fragment 发起提问
- **THEN** 系统 MUST 使用原始文本作为提问上下文

### Requirement: 自动触发不得误切换展示状态

系统 MUST 区分自动确保润色与用户切换展示版本，避免自动触发改变已有成功结果的显示选择。

#### Scenario: 重复进入视口不切回原文

- **WHEN** 某个 section 已成功润色并正在显示润色版，随后该 section 离开视口又重新进入视口
- **THEN** 前端 MUST NOT 因自动触发而把该 section 切换回原文

#### Scenario: 已有成功结果不重复请求

- **WHEN** 某个目标已有与当前 `target_type + target_id + source_hash` 匹配的成功润色结果
- **THEN** 自动润色路径 MUST NOT 再次发起同一目标的润色请求

### Requirement: 失败回退

系统 SHALL 在自动润色失败时保留原文展示，并避免将失败目标反复自动请求。

#### Scenario: 自动润色失败回退原文

- **WHEN** 自动润色请求失败或后端返回错误状态
- **THEN** 前端 SHALL 保留原文展示，并记录该目标的失败状态

#### Scenario: 失败状态不无限自动重试

- **WHEN** 某个目标已经处于润色失败状态
- **THEN** 前端 MUST NOT 因重新进入视口或重新打开详情而无限重复请求同一目标

#### Scenario: 失败目标局部按钮不承担重试职责

- **WHEN** 某个目标处于润色失败状态
- **THEN** 前端 MUST NOT 将原文 / 润色版局部显示按钮作为该目标的重试入口

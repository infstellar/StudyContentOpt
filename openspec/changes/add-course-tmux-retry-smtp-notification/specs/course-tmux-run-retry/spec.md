## ADDED Requirements

### Requirement: 课程 tmux 任务失败后可自动重试

课程 tmux 启动器 SHALL 在课程处理命令以非 0 状态退出后，按配置等待并重新执行同一课程命令。

#### Scenario: 默认重试策略

- **WHEN** 用户通过 `run_course_in_tmux.sh` 启动课程任务且未覆盖重试配置，课程命令失败
- **THEN** tmux pane 中的任务 SHALL 在每次失败后等待 60 秒再重试，最多重试 6 次

#### Scenario: 重试次数耗尽

- **WHEN** 课程命令初始执行和所有配置允许的重试均失败
- **THEN** tmux pane SHALL 打印最终失败提示，并以最后一次课程命令的退出码结束 wrapper

#### Scenario: 关闭重试

- **WHEN** `.env` 或真实环境变量将课程 tmux 重试开关关闭，课程命令失败
- **THEN** tmux pane SHALL 只打印单次任务结束状态，不再等待或重新执行课程命令

### Requirement: 重试参数可通过环境配置

课程 tmux 启动器 SHALL 从 `.env` 和真实环境变量读取课程重试配置，并允许真实环境变量覆盖 `.env`。

#### Scenario: 自定义等待与次数

- **WHEN** `.env` 设置课程 tmux 重试等待秒数和最大重试次数
- **THEN** 新启动的 tmux 课程任务 SHALL 使用这些值生成重试循环

#### Scenario: 非法配置降级

- **WHEN** `.env` 中的重试秒数或最大重试次数不是非负整数
- **THEN** 启动器 SHALL 拒绝启动并在当前终端打印可理解的配置错误

### Requirement: 每次重试前尝试 SMTP 邮件通知

课程 tmux 启动器 SHALL 在每次失败后、等待重试前，尝试通过配置的 SMTP 服务发送邮件通知。

#### Scenario: SMTP 配置完整且发送成功

- **WHEN** 课程命令失败且 SMTP host、port、from、to 等必要配置完整
- **THEN** wrapper SHALL 在等待重试前发送包含课程 ID、课次 ID、退出码、重试序号和 tmux 位置的邮件

#### Scenario: SMTP 未配置

- **WHEN** 课程命令失败但 SMTP 必要配置缺失
- **THEN** wrapper SHALL 在 tmux pane 中提示 SMTP 通知已跳过，并继续按重试策略等待和重试

#### Scenario: SMTP 发送失败

- **WHEN** SMTP 配置存在但认证、网络或服务端错误导致发送失败
- **THEN** wrapper SHALL 在 tmux pane 中提示 SMTP 发送失败，并继续按重试策略等待和重试

### Requirement: 保持既有课程启动行为

课程 tmux 启动器 SHALL 保持现有参数解析、课程身份规范化、registry 补齐、tmux 会话/窗口创建和 attach/switch 行为。

#### Scenario: 课程命令成功

- **WHEN** 课程命令首次执行成功
- **THEN** wrapper SHALL 打印成功结束状态，不发送重试通知，也不再次运行课程命令

#### Scenario: registry 补齐仍在启动前执行

- **WHEN** 用户使用 `--register-missing` 启动缺失 registry 条目的课程
- **THEN** 启动器 SHALL 先补齐 registry，再创建 tmux 窗口并注入带重试策略的课程命令

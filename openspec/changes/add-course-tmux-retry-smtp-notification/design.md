## Context

`run_course_in_tmux.sh` 当前负责交互读取课程身份、补齐 registry、创建 tmux 窗口，并向交互 shell 注入一条 `uv run study-content-opt run --course-id ... --lesson-id ...` 命令。命令失败后只打印退出码，不会自动恢复，也不会通知开发者。

课程处理链路依赖模型服务、网络、文件系统和外部 API，失败可能是短暂抖动。用户希望失败后 1 分钟自动重试，最多 6 次，并在每次重试前通过 SMTP 发邮件；如果 SMTP 不可用，则跳过通知并在 tmux 中提示。

本变更只影响本地启动脚本，不新增 LLM operation，不需要同步 `config/llm_route_chains.yaml` 或 `config/llm_route_chains.example.yaml`。

## Goals / Non-Goals

**Goals:**

- 让课程任务在 tmux 内部完成失败检测、等待和重试，即使启动终端断开也能继续执行。
- 通过 `.env` 配置重试开关、重试次数、等待秒数和 SMTP 邮件参数。
- SMTP 未配置、命令环境缺少 Python SMTP 能力或邮件发送失败时，不阻断重试；必须在 tmux 输出中给出清晰提示。
- 保持现有命令行使用方式、registry 补齐行为和窗口命名行为不变。
- 为脚本新增黑盒测试，验证注入命令包含重试 wrapper，并覆盖 `.env` 配置读取和通知降级。

**Non-Goals:**

- 不为 Python 主流程增加业务级 checkpoint 或断点续跑。
- 不引入第三方邮件依赖，不要求安装 `mailx`、`msmtp` 或本机 MTA。
- 不保证 SMTP 通知一定送达；该能力是重试前的 best-effort 通知。
- 不改变 `study-content-opt run` 的参数、输出目录或 artifact 格式。

## Decisions

### 决策 1：在 tmux 注入命令中执行重试循环

脚本外层只负责配置解析和生成注入命令；真正的循环放在 tmux pane 中执行。这样用户启动后即使关闭当前终端，tmux 里的任务仍能继续重试，并且所有失败、等待和最终退出码都保留在同一个窗口里。

备选方案是在 `run_course_in_tmux.sh` 外层循环创建任务。该方案无法覆盖已经交给 tmux 的长期进程，也会让外层脚本必须保持运行，不符合当前启动器的使用方式。

### 决策 2：通过 `.env` 读取脚本级配置

新增配置使用 `SCO_COURSE_TMUX_` 前缀，避免和 Python 应用配置混淆。建议字段：

- `SCO_COURSE_TMUX_RETRY_ENABLED=true`
- `SCO_COURSE_TMUX_RETRY_DELAY_SECONDS=60`
- `SCO_COURSE_TMUX_MAX_RETRIES=6`
- `SCO_COURSE_TMUX_SMTP_HOST=`
- `SCO_COURSE_TMUX_SMTP_PORT=587`
- `SCO_COURSE_TMUX_SMTP_USERNAME=`
- `SCO_COURSE_TMUX_SMTP_PASSWORD=`
- `SCO_COURSE_TMUX_SMTP_USE_TLS=true`
- `SCO_COURSE_TMUX_SMTP_FROM=`
- `SCO_COURSE_TMUX_SMTP_TO=`

读取方式应复用 shell 能安全处理的 dotenv 子集：忽略空行与注释，支持 `KEY=value` 和 `export KEY=value`，不执行任意 shell 代码。真实环境变量优先于 `.env`，便于临时覆盖。

### 决策 3：SMTP 使用 Python 标准库 helper

发送邮件采用脚本内生成的 Python 标准库调用，使用 `smtplib` 与 `email.message.EmailMessage`。这样不需要额外依赖，也不依赖本机 MTA 是否安装。邮件主题包含课程 ID、课次 ID、失败退出码和下一次重试序号；正文包含项目路径、tmux 会话/窗口、失败时间、等待秒数和当前 attempt。

备选方案是调用外部 `mailx` 或 `msmtp`。这会把可用性绑定到用户机器的软件安装和配置，且 `.env` 中需要维护更复杂的命令字符串，转义和安全边界更差。

### 决策 4：通知失败不改变重试结果

SMTP 配置不完整、认证失败、网络错误或 Python helper 返回非 0 时，脚本只打印 `[study-content-opt] SMTP 通知已跳过/发送失败` 之类的提示，然后继续等待和重试。重试是否继续仅由课程命令退出码、最大重试次数和重试开关决定。

### 决策 5：参数语义采用“最多重试次数”

`SCO_COURSE_TMUX_MAX_RETRIES=6` 表示初始运行失败后最多再运行 6 次，总执行次数最多为 7 次。设置为 0 时只运行一次。`SCO_COURSE_TMUX_RETRY_ENABLED=false` 时也只运行一次。

## Risks / Trade-offs

- [Risk] `.env` 中 SMTP 密码包含特殊字符，shell 注入命令转义复杂。→ Mitigation：外层脚本读取配置后用 `%q` 或等价方式注入为普通环境变量，Python helper 从环境读取，不把密码拼入命令正文。
- [Risk] 失败原因是确定性业务错误，自动重试会浪费时间。→ Mitigation：默认次数和延迟可配置，用户可在 `.env` 中关闭重试或把重试次数设为 0。
- [Risk] SMTP 通知失败被误认为任务失败。→ Mitigation：通知输出使用独立前缀，最终退出码只反映课程命令结果。
- [Risk] 长命令注入到 tmux 后可读性下降。→ Mitigation：把 wrapper 生成逻辑封装为 shell 函数，并在测试中验证关键片段；tmux 窗口输出仍保持简洁。

## Migration Plan

1. 更新 `.env.example`，新增课程 tmux 重试与 SMTP 通知配置块。
2. 更新 `run_course_in_tmux.sh`，在启动前读取 `.env` 的脚本配置，并生成带 retry wrapper 的 tmux 命令。
3. 新增/更新测试，使用 fake tmux 捕获 `send-keys` 内容，验证配置和降级行为。
4. 如需回滚，删除 `.env` 中新增配置即可恢复近似单次运行；代码层回滚只影响脚本，不涉及数据迁移。

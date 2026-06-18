## Why

`run_course_in_tmux.sh` 当前只启动一次课程处理任务；遇到临时网络、模型服务或外部依赖抖动时，需要人工回到 tmux 窗口重新执行。课程处理通常耗时较长，失败后如果无人值守，既浪费等待时间，也容易错过故障现场。

## What Changes

- 为 `run_course_in_tmux.sh` 增加可配置的失败自动重试能力。
- 默认在任务失败后等待 60 秒再重试，最多重试 6 次；这些参数可通过 `.env` 调整。
- 每次重试前尝试通过 SMTP 发送邮件通知；SMTP 未配置或发送失败时，脚本在 tmux 窗口中提示并继续执行重试策略。
- 更新 `.env.example`，说明课程 tmux 重试与 SMTP 通知相关配置项。
- 增加脚本级测试，覆盖默认重试命令生成、`.env` 配置读取、SMTP 缺失跳过提示和最大重试次数。

## Capabilities

### New Capabilities

- `course-tmux-run-retry`: 约束课程 tmux 启动器在任务失败时的重试、等待、SMTP 通知和配置读取行为。

### Modified Capabilities

- 无。

## Impact

- 影响 `run_course_in_tmux.sh` 的 tmux 注入命令构造、`.env` 读取与帮助信息。
- 影响 `.env.example` 的脚本运行配置示例。
- 影响 `tests/test_run_course_in_tmux_script.py`，新增针对重试 wrapper 和通知降级行为的黑盒测试。
- 不引入 Python 主流程的 LLM operation，不改变 `study-content-opt run` CLI 参数与业务产物格式。

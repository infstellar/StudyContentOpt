## 1. 配置与命令生成

- [x] 1.1 在 `run_course_in_tmux.sh` 中新增安全读取 `.env` 子集的 helper，支持真实环境变量覆盖 `.env`，并避免执行任意 shell 代码。
- [x] 1.2 新增课程 tmux 重试配置变量，默认启用、等待 60 秒、最多重试 6 次，并校验次数与等待秒数为非负整数。
- [x] 1.3 更新 `build_run_command`，生成在 tmux pane 内执行的 retry wrapper，保持成功、失败和最终退出码输出清晰。
- [x] 1.4 更新 `usage`，说明自动重试、最大重试次数语义和 `.env` 配置入口。

## 2. SMTP 通知

- [x] 2.1 在 retry wrapper 中新增 SMTP 通知步骤，使用 Python 标准库 `smtplib` 从环境变量读取 SMTP 配置并发送邮件。
- [x] 2.2 邮件主题和正文包含 course_id、lesson_id、退出码、下一次重试序号、等待秒数、项目路径和 tmux 会话/窗口。
- [x] 2.3 SMTP 配置缺失或发送失败时，在 tmux pane 中打印跳过/失败提示，并继续等待和重试。
- [x] 2.4 确认本变更不新增 LLM operation，也不需要更新 `config/llm_route_chains.yaml` 或 `config/llm_route_chains.example.yaml`。

## 3. 示例配置与文档

- [x] 3.1 更新 `.env.example`，新增 `SCO_COURSE_TMUX_*` 重试和 SMTP 配置块，不写入真实凭据。
- [x] 3.2 确认新增脚本注释和函数 docstring 使用中文，并准确说明模块位置、函数作用、输入输出和调用场景。

## 4. 测试与验证

- [x] 4.1 扩展 `tests/test_run_course_in_tmux_script.py` 的 fake tmux 捕获，断言默认注入命令包含 60 秒等待和 6 次最大重试。
- [x] 4.2 新增 `.env` 覆盖测试，验证等待秒数、最大重试次数、重试开关和 SMTP 配置会进入 tmux wrapper。
- [x] 4.3 新增非法配置测试，验证非负整数校验失败时脚本拒绝启动并输出配置错误。
- [x] 4.4 新增 SMTP 未配置/失败的 wrapper 片段测试，验证通知失败不会改变课程命令重试逻辑。
- [x] 4.5 运行 `uv run pytest tests/test_run_course_in_tmux_script.py`，确认课程 tmux 启动器测试通过。

## 1. 共享课程输入解析

- [x] 1.1 新增共享课程输入解析模块，封装 `courses/<course_id>/<lesson_id>` 路径解析、纯数字校验、唯一 `.txt` 与唯一 `.pdf` 校验。
- [x] 1.2 将 `study-content-opt run --course-dir` 改为复用共享解析模块，保持现有错误语义和行为不变。
- [x] 1.3 为共享解析模块补充单元测试，覆盖正常解析、课程目录缺失、字幕数量异常、课件数量异常和非数字 ID。

## 2. Studio 课程 run helper

- [x] 2.1 新增 `scripts/start_studio_course_run.py`，接收 `course_id`、`lesson_id`、可选 `--server-url` 和可选 `--output-dir`。
- [x] 2.2 在 helper 中构造与 CLI 一致的初始 state：`transcript_path`、`slide_path`、`output_dir`、`course_cache_key`。
- [x] 2.3 使用 `langgraph_sdk.get_sync_client()` 连接本地 Agent Server，并创建 thread 后向 `system_a` 提交 run。
- [x] 2.4 成功提交后输出 Studio URL、server URL、thread 标识、run 标识和输出目录。
- [x] 2.5 连接失败时输出明确错误，提示先运行 `./run_langgraph_studio_in_tmux.sh`。
- [x] 2.6 为 helper 补充测试，使用 fake LangGraph client 验证 state 构造、SDK 调用参数、成功输出和连接失败错误。

## 3. 项目根启动脚本

- [x] 3.1 新增项目根 shell 脚本，支持 `./run_course_in_studio.sh [course_id] [lesson_id]` 和无参数交互输入。
- [x] 3.2 脚本检查 `uv` 可用，并调用 `uv run python scripts/start_studio_course_run.py ...`。
- [x] 3.3 脚本帮助信息说明必须先启动 `run_langgraph_studio_in_tmux.sh`、默认 server 地址和 Studio URL。
- [x] 3.4 为脚本帮助信息补充测试，验证脚本名、server 地址、Studio URL 和示例命令。

## 4. 文档与手工验证

- [x] 4.1 更新 README 的 LangSmith Studio 章节，说明“两步走”：先启动 Studio server，再按课程身份提交 Studio run。
- [x] 4.2 增加一段 Studio 手动观察说明，提醒用户在 Studio 中选择 `system_a` 并查看 thread/run。
- [ ] 4.3 手工验证前先运行 `./run_langgraph_studio_in_tmux.sh --no-attach`，再使用当前最新一次有效课程输入发起 Studio run。
- [ ] 4.4 在 Studio 中确认本次 run 可见，并能看到 `segmentation`、`slide_processing`、`assembly` 节点流转。

## 5. 验证

- [x] 5.1 运行新增 helper 与 launcher 相关测试。
- [x] 5.2 运行 `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run pytest tests/test_cli.py tests/test_dev_launcher.py tests/test_langgraph_app.py`。
- [ ] 5.3 运行 `uv run ruff check .`。
- [x] 5.4 执行 `openspec status --change add-studio-course-launcher`，确认 change apply-ready。

## Why

当前 `run_course_in_tmux.sh` 可以按 `course_id lesson_id` 自动解析课程输入并运行系统 A，但它是本地 CLI 直跑，LangGraph Studio 无法看到这次 run。当前 `run_langgraph_studio_in_tmux.sh` 只能启动 Studio 所需的本地 Agent Server，不能自动把某个课程作为 LangGraph run 发起，因此开发者仍需要手动拼 `transcript_path`、`slide_path`、`output_dir` 和 `course_cache_key`。

## What Changes

- 新增一个面向 Studio 的课程启动入口，允许开发者输入 `course_id lesson_id` 后自动解析课程目录。
- 启动入口复用 CLI 现有课程输入解析规则：课程目录直属文件中必须且只能有 1 个字幕 `.txt` 和 1 个课件 `.pdf`。
- 启动入口自动计算与 CLI 一致的 `course_cache_key`，并生成与 `run_course_in_tmux.sh` 一致的 `artifacts/courses_<course_id>_<lesson_id>` 输出目录。
- 启动入口通过 LangGraph 本地 Agent Server 发起 `system_a` 图运行，而不是直接调用 `study-content-opt run`，确保 Studio 能看到节点流转和 LLM 调用 trace。
- 保留 `run_langgraph_studio_in_tmux.sh` 的职责边界：它只负责启动本地 Agent Server；新的课程启动入口负责向该 server 提交具体课程 run。
- 新增脚本帮助、错误提示和测试，覆盖课程目录缺失、输入文件数量异常、server 未启动和成功发起 run 的关键路径。

## Capabilities

### New Capabilities

- `studio-course-launcher`: 定义按课程 ID/课次编号自动解析输入、计算课程缓存键，并通过 LangGraph Studio 本地 server 发起系统 A 图运行的开发调试能力。

### Modified Capabilities

- 无

## Impact

- 受影响代码：
  - 新增项目根目录 shell 脚本，例如 `run_studio_course_in_tmux.sh` 或 `run_course_in_studio.sh`。
  - 新增轻量 Python helper，例如 `scripts/start_studio_course_run.py`，负责复用项目路径解析、缓存键计算和 LangGraph SDK 调用。
  - 可能抽取 `src/study_content_opt/cli.py` 中的课程目录解析逻辑，供 CLI 与 Studio launcher 共用。
  - 更新 README 中 LangSmith Studio 使用说明。
  - 增加脚本与 helper 测试。
- 受影响运行方式：
  - 开发者先运行 `./run_langgraph_studio_in_tmux.sh` 启动 server。
  - 再运行新的课程启动脚本并传入 `course_id lesson_id`，或在无参数时交互输入。
  - Studio 中应能看到由本地 Agent Server 发起的 `system_a` run。
- 受影响数据：
  - 输出目录仍为 `artifacts/courses_<course_id>_<lesson_id>`。
  - LLM cache、debug trace 和 slide 课程级缓存继续复用现有目录与 key 规则。
  - 不修改学习材料 schema、System A 图结构或 LLM provider 行为。

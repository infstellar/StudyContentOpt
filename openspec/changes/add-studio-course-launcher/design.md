## Context

当前有两条相邻但分离的工作流：

- `run_course_in_tmux.sh`：按 `course_id lesson_id` 解析 `courses/<course_id>/<lesson_id>`，自动生成输出目录和 `course_cache_key`，然后通过 CLI 直跑 `study-content-opt run`。
- `run_langgraph_studio_in_tmux.sh`：启动 `langgraph dev` 本地 Agent Server，让 LangSmith Studio 可以连接 `system_a` 图。

问题在于前者的 run 不经过 Agent Server，Studio 无法看到；后者只启动 server，不知道要跑哪门课。新能力需要把“课程解析和缓存 key 计算”复用到 Studio 调试链路里，并通过 LangGraph 本地 server 发起 run。

这属于开发调试入口，不改变系统 A 图本身、学习材料 schema、LLM provider 或缓存 key 算法。

## Goals / Non-Goals

**Goals:**

- 提供一个项目根目录命令，输入 `course_id lesson_id` 后自动发起 Studio 可见的 `system_a` run。
- 复用与 CLI 一致的课程目录解析、输出目录命名和 `course_cache_key` 计算。
- 通过 `langgraph dev` 本地 server 发起 run，而不是在脚本里直接 `graph.invoke()`。
- 在命令输出中打印 Studio 地址、thread/run 标识和输出目录，方便开发者快速定位。
- 对 server 未启动、课程目录不存在、输入文件数量异常等情况给出明确错误。
- 覆盖脚本帮助、输入解析、state 构造和 LangGraph SDK 调用的测试。

**Non-Goals:**

- 不让 `run_course_in_tmux.sh` 改为默认走 Studio；离线稳定运行入口继续保留。
- 不自动启动完整前端 viewer。
- 不修改 LangGraph 图结构、节点行为或 checkpoint schema。
- 不把 Studio 调试 run 的状态写回某个自定义任务队列。
- 不保证云端 LangSmith trace 开关；该行为仍由 `.env` 中的 LangSmith 变量控制。

## Decisions

### 决策一：新增课程 run 脚本，不改变 Studio server 脚本职责

保留 `run_langgraph_studio_in_tmux.sh` 只负责启动 Agent Server。新增 `run_studio_course_in_tmux.sh` 或同类脚本负责读取 `course_id lesson_id` 并提交 run。

备选方案是把两个动作合并到一个脚本里：输入课程后先启动 server 再提交 run。合并脚本对首次使用更方便，但会让“server 长期运行”和“课程 run 一次性提交”两个生命周期纠缠在一起，也更难处理 server 已存在、正在热重载或已有调试会话的情况。

### 决策二：用 Python helper 调用 LangGraph SDK，shell 只做交互和 tmux 包装

Shell 脚本负责参数解析、交互输入、依赖检查和 tmux 会话管理；真正的课程目录解析、`course_cache_key` 计算、LangGraph SDK 调用放到 `scripts/start_studio_course_run.py`。

这样做可以复用 Python 里的 `build_course_cache_key()`，也方便测试。纯 shell 调 curl 虽然可行，但会重复实现文件枚举、JSON 拼接和错误处理，维护成本更高。

### 决策三：抽取课程目录解析函数供 CLI 与 Studio helper 共用

当前 `_resolve_course_dir_inputs()` 位于 `cli.py` 私有函数中。实现时应抽到共享模块，例如 `src/study_content_opt/course_inputs.py`，由 CLI 和 Studio helper 共同调用。

这样可以保证 Studio run 与 CLI run 对课程目录的判断完全一致，避免一个入口接受多个 txt/pdf 而另一个入口拒绝。

### 决策四：通过 `threads.create()` + `runs.create()` 发起 run

Helper 使用 `langgraph_sdk.get_sync_client(url=...)` 连接本地 server，创建 thread 后对 assistant/graph `system_a` 发起 run，输入 state 包含：

```json
{
  "transcript_path": "...",
  "slide_path": "...",
  "output_dir": "...",
  "course_cache_key": "..."
}
```

运行提交后默认不在 helper 中同步等待整条课程完成，而是打印 thread/run 信息，让 Studio 成为主要观察界面。后续可以增加 `--wait`，但首版保持提交即返回或只等待 run 被 server 接受。

### 决策五：输出目录和缓存行为与 CLI 对齐

默认输出目录仍为 `artifacts/courses_<course_id>_<lesson_id>`。`course_cache_key` 使用 `build_course_cache_key(transcript_path, slide_path)` 计算并传入图 state。LLM cache 仍由 `.env` 中 `SCO_CACHE_DIR`、`SCO_LLM_CACHE_ENABLED` 等配置控制。

如果用户传入自定义 `--output-dir`，只改变 artifact 写入位置，不改变 course cache key。

### 决策六：测试不依赖真实 Agent Server

核心测试覆盖 state 构造和 SDK 调用参数，使用 monkeypatch/fake client 替代真实 `langgraph dev`。脚本测试只验证 `--help` 和错误提示。真实 server 端到端验证作为手工检查记录在任务中。

## Risks / Trade-offs

- [本地 Agent Server 未启动] → helper 在连接失败时提示先运行 `./run_langgraph_studio_in_tmux.sh`，并显示默认 server URL。
- [Studio 打开后看不到 run] → 命令输出 thread/run 标识和 Studio URL，便于用户确认是否连接同一个 `baseUrl`。
- [LangGraph SDK API 版本变化] → 封装到单个 helper 函数中，并通过测试约束调用形状；必要时只改 helper。
- [run 提交后 helper 立即退出，用户误以为任务完成] → 输出文案必须明确“已提交到 Agent Server，请在 Studio 中观察运行状态”。
- [课程 run 产物覆盖既有输出目录] → 行为与现有 CLI 保持一致；后续如需要可再加 `--output-dir` 或确认提示。
- [Studio server 与脚本工作目录不一致] → 两个脚本都从项目根目录启动，并使用绝对路径传入 state。

## Migration Plan

1. 抽取共享课程目录解析函数，并让 CLI 继续使用它。
2. 新增 Studio course run Python helper。
3. 新增项目根 shell 脚本，封装交互输入和 helper 调用。
4. 更新 README 的 Studio 使用流程。
5. 补充单元测试、脚本帮助测试和手工验证说明。

回滚时删除新增脚本/helper，并把 CLI 恢复为原私有解析函数即可；不会影响已有产物、cache 或图定义。

## Open Questions

- 脚本最终命名建议为 `run_studio_course_in_tmux.sh`，还是更直白的 `run_course_in_studio.sh`。我倾向后者，因为它强调“通过 Studio 发起课程 run”，不暗示一定创建新的长期 tmux 任务。
- 首版是否需要 `--wait`。建议先不做，避免把长时间课程运行重新变成 CLI 观察体验。

## ADDED Requirements

### Requirement: 开发者可以按课程身份发起 Studio 可见的系统 A 运行

系统 SHALL 提供一个项目根目录启动入口，允许开发者输入 `course_id` 和 `lesson_id` 后，通过 LangGraph 本地 Agent Server 发起 `system_a` 图运行，使该运行可以在 LangGraph Studio 中被观察。

#### Scenario: 通过位置参数发起课程运行

- **WHEN** 开发者在项目根目录执行 Studio 课程启动脚本并传入 `course_id` 与 `lesson_id`
- **THEN** 系统必须向 LangGraph 本地 Agent Server 提交一次 `system_a` run

#### Scenario: 通过交互输入发起课程运行

- **WHEN** 开发者执行 Studio 课程启动脚本且未传入完整课程参数
- **THEN** 系统必须交互式提示输入缺失的 `course_id` 或 `lesson_id`

### Requirement: Studio 课程启动入口必须复用课程目录输入规则

系统 MUST 使用与 CLI 课程运行入口一致的规则解析 `courses/<course_id>/<lesson_id>`，并要求课程目录直属文件中必须且只能有 1 个字幕 `.txt` 和 1 个课件 `.pdf`。

#### Scenario: 课程目录中存在唯一字幕和课件

- **WHEN** 课程目录中恰好包含 1 个 `.txt` 字幕文件和 1 个 `.pdf` 课件文件
- **THEN** 系统必须把这两个文件解析为 `transcript_path` 和 `slide_path`

#### Scenario: 课程目录缺失或输入文件数量异常

- **WHEN** 课程目录不存在、字幕文件数量不为 1，或课件文件数量不为 1
- **THEN** 系统必须拒绝发起 Studio run，并输出可读错误说明

### Requirement: Studio 课程运行必须传入与 CLI 对齐的图初始状态

系统 MUST 为 Studio run 构造与 CLI 课程运行一致的初始 state，包括 `transcript_path`、`slide_path`、`output_dir` 和 `course_cache_key`。

#### Scenario: 自动生成课程输出目录和缓存键

- **WHEN** 开发者发起 Studio 课程运行且未传入自定义输出目录
- **THEN** 系统必须使用 `artifacts/courses_<course_id>_<lesson_id>` 作为 `output_dir`
- **AND** 系统必须使用与 CLI 一致的算法计算 `course_cache_key`

#### Scenario: 使用自定义输出目录

- **WHEN** 开发者发起 Studio 课程运行并传入自定义 `output_dir`
- **THEN** 系统必须把该目录作为图初始 state 的 `output_dir`
- **AND** 系统不得因此改变 `course_cache_key` 的计算规则

### Requirement: Studio 课程启动入口必须清楚处理本地 server 连接状态

系统 MUST 在无法连接 LangGraph 本地 Agent Server 时给出明确错误，并提示开发者先启动 Studio server。

#### Scenario: 本地 Agent Server 未启动

- **WHEN** 开发者发起 Studio 课程运行但默认 server 地址不可连接
- **THEN** 系统必须退出并提示先运行 `run_langgraph_studio_in_tmux.sh`

#### Scenario: 成功提交运行

- **WHEN** 系统成功向 LangGraph 本地 Agent Server 提交 `system_a` run
- **THEN** 系统必须输出 Studio URL、thread 标识、run 标识和输出目录

### Requirement: Studio 课程启动入口不得改变离线课程运行语义

系统 MUST 保留 `run_course_in_tmux.sh` 的现有本地 CLI 直跑行为，新增 Studio 课程启动入口不得改变离线课程运行命令、默认输出目录或缓存行为。

#### Scenario: 继续使用离线课程脚本

- **WHEN** 开发者执行 `run_course_in_tmux.sh`
- **THEN** 系统必须继续通过 `study-content-opt run` 本地直跑课程，而不是改为通过 LangGraph Agent Server 提交运行

## ADDED Requirements

### Requirement: 总 change 只能在所有必需子 change 完成后完成

多用户总 change MUST 只根据必需子 change 的完成状态判断是否完成。必需子 change MUST 包括 `add-request-user-context`、`add-user-data-path-resolver`、`scope-course-content-by-user`、`scope-runtime-data-by-user`、`scope-generation-output-by-user` 和 `migrate-default-user-data`。

一个必需子 change 只有在实现任务完成、实现与规范一致性验证通过并且已经归档后，MUST 被视为完成。总 change MUST NOT 因子 change 只完成 proposal、design、spec 或 tasks 而把它视为完成。

#### Scenario: 任一必需子 change 未完成

- **WHEN** 任一必需子 change 尚未完成实现、验证或归档
- **THEN** 总 change MUST 保持未完成状态
- **AND** 总 change MUST NOT 被归档

#### Scenario: 所有必需子 change 已完成

- **WHEN** 所有必需子 change 均已完成实现、通过一致性验证并归档
- **THEN** 总 change MAY 进入最终完成检查
- **AND** 维护者 MAY 在最终检查通过后归档总 change

### Requirement: 总 change 不得成为子领域的第二套规范

总 change MUST 只定义子 change 清单、依赖顺序、跨领域完成门槛、整体完成门槛和归档顺序。用户身份、用户路径、课程内容、材料读取、资源访问、System B 存储、生成产物、缓存和迁移的具体 endpoint、DTO、数据结构和领域行为 MUST 由负责该领域的子 change 独立定义。

#### Scenario: 总 change 与子 change 描述冲突

- **WHEN** 总 change 的指导文字与负责该领域的子 change 正式 spec 冲突
- **THEN** 实现和验证 MUST 以负责该领域的子 change spec 为准
- **AND** 总 change 的指导文字 MUST 被修正

### Requirement: 运行时数据隔离必须由单一子 change 统一交付

`scope-runtime-data-by-user` MUST 统一负责按请求用户读取 viewer 材料、通过逻辑资源标识访问文件、隔离用户输入或用户材料派生缓存、隔离 System B 问题、会话、画像、分析、enrichment 及相关产物，并让响应返回后的 System B 后台任务继续使用发起请求的用户作用域。

该子 change MAY 为 viewer 材料、逻辑资源、缓存和 System B 分别定义 capability spec 与任务分组，但 MUST 作为一个整体实施、验证和归档。上述任一运行时数据链路尚未按用户隔离时，`scope-runtime-data-by-user` MUST NOT 被视为完成。

#### Scenario: 运行时数据只完成部分隔离

- **WHEN** viewer、逻辑资源、用户派生缓存或 System B 中任一链路仍使用全局用户数据目录或丢失请求用户作用域
- **THEN** `scope-runtime-data-by-user` MUST 保持未完成状态
- **AND** 总 change MUST NOT 把原先拆分的单项完成状态计作独立必需子 change

#### Scenario: 运行时数据完成整体隔离

- **WHEN** viewer、逻辑资源、用户派生缓存和 System B 均已通过用户隔离与交叉链路验证
- **THEN** `scope-runtime-data-by-user` MAY 进入一致性验证和归档
- **AND** 总 change MUST 只把归档后的 `scope-runtime-data-by-user` 计作一个已完成必需子 change

### Requirement: FastAPI API 必须是唯一正常业务入口

StudyContentOpt FastAPI 的 `/api` router MUST 是用户数据读取、写入和生成的唯一正常业务入口。浏览器、CLI、tmux wrapper 和其他业务客户端 MUST 通过该入口提交请求，MUST NOT 直接解析用户目录、读取课程注册表、执行真实用户的图运行，或读写用户 courses、artifacts、System B 和 cache。

业务 API 在定位服务端用户数据时 MUST 使用 `course_id`、`lesson_id`、`material_key` 等逻辑业务标识，MUST NOT 接受 `transcript_path`、`slide_path`、`output_dir`、`artifacts_dir` 或其他文件系统路径。请求 MAY 包含完成业务操作所需的非路径参数；具体 endpoint、DTO 和执行模型 MUST 由负责相应领域的子 change 定义。

#### Scenario: CLI 发起用户业务操作

- **WHEN** CLI 发起课程同步、材料读取、System B 操作或课程生成
- **THEN** CLI MUST 向 StudyContentOpt `/api` 发送 HTTP 请求
- **AND** CLI MAY 把用户选择转换为允许的 HTTP 凭证
- **AND** CLI MUST NOT 在本地构造用户目录或直接读写用户数据

#### Scenario: 客户端尝试指定服务端文件路径

- **WHEN** 客户端在课程同步、材料读取或生成请求中携带 `transcript_path`、`slide_path`、`output_dir`、`artifacts_dir` 或其他服务端文件系统路径字段
- **THEN** API MUST 返回 4xx 客户端错误，不得静默忽略该路径字段
- **AND** MUST NOT 启动对应业务操作或读写任何用户数据

#### Scenario: 客户端只使用逻辑业务标识定位数据

- **WHEN** 客户端使用 `course_id`、`lesson_id` 或 `material_key` 等逻辑业务标识发起有效请求
- **THEN** API MUST 从请求用户作用域解析服务端数据位置
- **AND** MUST NOT 要求客户端知道任何服务端文件系统路径

### Requirement: 用户作用域必须传播到后台任务和图运行

HTTP handler 从请求身份解析出的用户作用域 MUST 显式传播到后续同步服务调用、后台任务和真实用户图运行。应用级共享服务实例 MUST NOT 保存随请求变化的当前用户、当前用户 ID 或当前用户目录。

#### Scenario: 请求返回后继续执行后台任务

- **WHEN** 用户请求在响应返回后继续执行画像更新或其他后台任务
- **THEN** 后台任务 MUST 使用发起请求对应的用户作用域
- **AND** MUST NOT 在后台重新猜测用户身份或使用共享服务上的可变当前用户

#### Scenario: HTTP 请求发起图运行

- **WHEN** 课程生成 API 发起真实用户的图运行
- **THEN** 图运行 MUST 携带同一 HTTP 请求解析出的用户作用域
- **AND** 真实用户数据 MUST NOT 通过独立 LangGraph Agent Server 绕过 StudyContentOpt `/api`

#### Scenario: 独立 LangGraph 入口尝试处理真实用户数据

- **WHEN** 调用方绕过 StudyContentOpt `/api`，通过独立 LangGraph 或 Studio 入口提交真实课程业务标识或用户数据路径
- **THEN** 该入口 MUST NOT 解析、读取或写入任何用户目录
- **AND** MUST NOT 启动真实用户的图运行
- **AND** 只处理仓库固定 fixture 的图调试入口 MAY 保留，但 MUST NOT 接受真实用户数据路径

### Requirement: 用户缓存隔离必须先于 System B 接入并先于生成流程完成

`scope-runtime-data-by-user` MUST 在内部先完成用户缓存边界，再完成 System B 存储与 enrichment 接入；该运行时数据子 change MUST 在 `scope-generation-output-by-user` 之前完成。System B 和生成流程只有在其 LLM cache、图片 cache、slide cache、调试 trace 及其他用户材料派生缓存均使用请求或运行对应的用户作用域时，MUST 被视为满足总 change 的依赖顺序。

#### Scenario: System B 或生成流程仍使用全局缓存

- **WHEN** System B 或生成流程的主存储已切换到用户目录，但任一用户内容派生缓存仍使用全局目录
- **THEN** 对应流程 MUST NOT 被视为满足总 change 的完成依赖
- **AND** 总 change MUST 保持未完成状态

### Requirement: default 用户迁移必须是受控运维例外

服务启动、健康检查和 `migrate-default-user-data` MAY 作为 `/api` 唯一正常业务入口之外的控制面操作。`migrate-default-user-data` MUST 只把旧单用户全局数据迁移到 default 用户 `u_0`，MUST NOT 接受任意目标用户 ID，也 MUST NOT 暴露为普通业务 API。

#### Scenario: 执行 default 用户迁移

- **WHEN** 维护者迁移旧单用户数据
- **THEN** 迁移 MUST 作为本地控制面操作执行，并且目标固定为 `u_0`
- **AND** 迁移 MUST NOT 通过普通业务 API 发起
- **AND** dry-run、显式执行、冲突处理、恢复和幂等行为 MUST 由 `migrate-default-user-data` 的正式 spec 定义

### Requirement: 可选子 change 不得阻塞当前总 change

`add-current-user-state-api` 和 `add-user-auth-management` MUST 作为当前阶段的可选子 change。它们未创建或未完成时，MUST NOT 单独阻塞当前总 change 完成。

#### Scenario: 可选子 change 尚未创建

- **WHEN** 所有必需子 change 均已完成，但一个或两个可选子 change 尚未创建
- **THEN** 总 change MAY 进入最终完成检查

### Requirement: 总 change 必须最后归档

总 change MUST 在所有必需子 change 归档之后归档，不得先于任一必需子 change 归档。

#### Scenario: 尝试提前归档总 change

- **WHEN** 任一必需子 change 仍处于未归档状态
- **THEN** 维护者 MUST NOT 归档总 change

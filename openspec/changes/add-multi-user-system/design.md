## Context

当前项目的课程注册表、学习材料、System B 问题与会话、学习者画像、缓存和生成产物仍主要使用单用户全局目录。课程下载、课程运行、System B enrichment 和 LangGraph 调试入口还可以绕过 FastAPI 直接访问这些目录。多用户改造需要逐步建立请求身份、用户路径、唯一业务入口、课程归属、后端读取边界和旧数据迁移能力。

这些工作无法在一个可独立实施的 change 中安全完成。本总 change 因此只负责拆分和协调子 change，并定义所有子 change 共同满足的跨领域完成门槛，不作为各领域 endpoint、DTO、存储或迁移细节的第二套规范来源。

## Goals / Non-Goals

**Goals:**

- 明确必需和可选子 change。
- 明确子 change 的依赖顺序和职责边界。
- 定义总 change 唯一的完成条件和归档顺序。
- 定义跨子 change 的唯一业务入口和用户作用域传播门槛。
- 保证每项详细行为只有一个对应子 change 负责定义和验收。

**Non-Goals:**

- 不直接实现任何业务代码。
- 不在总 change 中重复定义请求身份、用户目录、课程存储、材料读取、问答存储或缓存的详细行为。
- 不在总 change 中提前规定课程同步、生成运行或 System B 操作的具体 endpoint、请求 DTO 或同步/异步执行模型。
- 当前阶段不实现生产登录、session、token、可信代理接入或用户管理。
- 当前阶段不要求前端展示或切换当前用户。

## Decisions

### 1. 总 change 只拥有整体和跨领域交付门槛

总 change 的唯一正式 capability 是 `multi-user-system-rollout`。该 capability 判断必需子 change 是否全部完成，并规定唯一业务入口、用户作用域传播和依赖顺序等跨领域完成门槛；它不定义任何子领域的具体 endpoint、DTO、数据结构、存储或迁移行为。

如果总 change 的指导文字与某个子 change 的正式 spec 冲突，以负责该领域的子 change 为准。总 change 必须随后修正文档，不能要求子 change 同时满足两套互相矛盾的规范。

### 2. 必需子 change

以下子 change 全部完成后，总 change 才能完成：

| 顺序 | 子 change | 唯一职责 |
| --- | --- | --- |
| 1 | `add-request-user-context` | 在开发环境解析并提供请求级用户身份 |
| 2 | `add-user-data-path-resolver` | 定义用户目录布局、逻辑路径解析和路径安全 |
| 3 | `scope-course-content-by-user` | 通过 `/api` 按用户同步和读取课程内容、源文件及课程注册表 |
| 4 | `scope-runtime-data-by-user` | 统一按用户隔离 viewer 材料、逻辑资源访问、用户派生缓存、System B 存储及后台任务 |
| 5 | `scope-generation-output-by-user` | 通过 `/api` 发起课程运行并按用户写入生成产物 |
| 6 | `migrate-default-user-data` | 把旧单用户数据迁移到 default 用户作用域 |

“完成”表示对应子 change 已经完成实现任务、通过实现一致性验证，并已经归档。只创建 proposal、design、spec 或 tasks 不算完成。

`scope-runtime-data-by-user` 可以在同一个 change 内分别为 viewer 材料、逻辑资源、缓存和 System B 定义 capability spec 与任务分组，但必须作为一个整体实施、验证和归档。上述任一运行时数据链路尚未按用户隔离时，该子 change 都不能视为完成。

### 3. 可选子 change

以下工作不阻塞当前总 change 完成：

- `add-current-user-state-api`：当前端需要展示当前用户或登录状态时再创建。
- `add-user-auth-management`：需要生产登录、session、token、可信代理身份或用户管理时再创建。

当前阶段只考虑开发环境，不建设或规定生产认证、生产拒绝和生产部署行为，也不能宣称多用户业务功能已经可以在生产环境使用。

### 4. FastAPI API 是唯一正常业务入口

StudyContentOpt FastAPI 的 `/api` router 是当前阶段唯一允许发起用户数据读取、写入和生成的正常业务入口。浏览器、CLI、tmux wrapper 和其他业务客户端必须通过该入口提交请求，不得直接加载课程注册表、解析用户目录、执行真实用户的 LangGraph run 或读写 artifacts、System B 和 cache。

业务请求在定位服务端用户数据时只能提交 `course_id`、`lesson_id`、`material_key` 等逻辑业务标识，不得提交 `transcript_path`、`slide_path`、`output_dir`、`artifacts_dir` 或其他文件系统路径。请求仍可包含完成业务操作所需的非路径参数；具体 endpoint 和 DTO 由负责相应领域的子 change 定义。

CLI 可以提供 `--user-id` 等客户端参数，但只能把它转换为允许的 HTTP 凭证，例如开发环境 `X-User-Id`；CLI 不得用该值在本地构造 `UserScope` 或用户目录。服务启动、`/healthz` 和第六子 change 提供的 default 用户迁移工具属于控制面，不是业务入口。只处理仓库固定 fixture、且不能接收真实用户数据路径的诊断工具也不计入受支持业务入口。

该规则是总 change 的跨领域完成门槛。课程同步、运行时数据和生成的具体接入分别由对应子 change 定义和验收，总 change 不复制其 API 细节。

### 5. 第一子 change 只负责身份解析

`add-request-user-context` 负责让指定 API 通过统一入口获得当前请求的用户身份。它不修改材料、问答、会话或画像服务的数据目录，不迁移旧数据，也不负责证明两个用户的数据已经隔离。

“两个用户同名课程、材料、会话或问题不能互相读取”只由真正接入相应用户数据范围的后续子 change 验收。

### 6. 后台任务和图运行必须显式传播用户作用域

当前问答 API 会在返回响应后启动学习者画像更新任务。负责运行时数据隔离的 `scope-runtime-data-by-user` 必须让后台任务继续携带发起请求的用户身份，或者保证后台任务的数据访问已经限定到该用户。

该子 change 必须覆盖两个用户同时提交问题、后台画像分别更新且不会互相覆盖的测试。第一子 change 不负责修改这条后台任务链路。

`scope-runtime-data-by-user` 必须先提供按显式用户作用域解析的 LLM cache、图片 cache、slide cache、调试 trace 和其他深层缓存边界。负责 `scope-generation-output-by-user` 的子 change 必须让由 HTTP 请求发起的实际图运行携带同一请求解析出的用户作用域，使用这些用户级缓存边界，并禁止真实用户数据通过独立 LangGraph Agent Server 绕过 FastAPI 入口。

应用级共享服务实例不得保存 `current_user`、`current_user_id`、当前用户目录或其他随请求变化的状态。HTTP handler 应从 `UserContext` 构造不可变用户作用域，并将其作为显式参数或请求级数据访问对象传入后续同步调用、后台任务和图运行。

### 7. 推荐实施顺序

身份解析必须先于路径和存储隔离。用户路径解析必须先于依赖物理目录的课程、运行时数据和生成产物改造。`scope-runtime-data-by-user` 内部必须先建立用户级缓存边界，再接入 viewer、逻辑资源和 System B，并且整个运行时数据子 change 必须先于生成流程完成，避免主存储已经使用用户 artifacts，但深层缓存仍跨用户共享。旧数据迁移必须在新目录和所有必需读写链路稳定后执行。

允许在依赖关系不冲突时并行开发多个业务隔离子 change，但每个子 change 必须独立声明已接入和未接入的数据路径。

### 8. default 用户迁移是受控运维例外

`migrate-default-user-data` 是唯一允许直接操作历史用户数据目录的受控运维入口。它只负责把旧单用户全局数据迁移到 `u_0`，不得接受任意目标用户 ID，也不得暴露为 `/api` 业务接口。

该迁移的 dry-run、显式执行、冲突处理、恢复和幂等行为由 `migrate-default-user-data` 的正式 spec 定义；总 change 只约束它是固定迁移到 `u_0` 的本地控制面操作，不能成为新的业务入口。

### 9. 总 change 最后归档

总 change 在任一必需子 change 尚未完成时必须保持未完成状态。所有必需子 change 完成并归档后，维护者才能完成总 change 的最终检查并归档总 change。

## Risks / Trade-offs

- [总 change 再次复制子规范] -> 总 change 只写职责、顺序和完成门槛；详细行为只写入对应子 change。
- [CLI 或独立 LangGraph 绕过请求身份] -> FastAPI `/api` 作为唯一正常业务入口；各领域子 change 负责把现有直接入口改为 HTTP 客户端或内部执行链路。
- [把任意路径能力搬进 HTTP] -> 业务 API 只接受逻辑业务标识，不接受服务端用户数据路径。
- [合并后的运行时数据子 change 失去内部边界] -> 在同一 change 内按 viewer、逻辑资源、缓存和 System B 分设 capability spec 与任务分组，并以整体对抗测试验收交叉链路。
- [后台任务或图运行丢失用户作用域] -> 运行时数据和生成子 change 分别覆盖作用域的显式传播，禁止把当前用户写入共享 singleton。
- [主存储已隔离但缓存仍跨用户] -> 在 `scope-runtime-data-by-user` 内先完成缓存隔离，再接入 System B，并要求该子 change 先于生成子 change 完成。
- [迁移接口形成远程破坏面] -> default 用户迁移保留为窄化的停机运维工具，不暴露为业务 API。
- [过早宣称生产可用] -> 当前阶段明确只考虑开发环境，不定义生产运行行为。
- [只创建文档就误判完成] -> 必需子 change 必须完成实现、验证和归档，才计入总 change 完成条件。

## Open Questions

无。生产认证和前端当前用户状态的产品形态留给未来可选子 change 决定。

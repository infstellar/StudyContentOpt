## Context

当前项目的课程注册表、学习材料、System B 问题与会话、学习者画像、缓存和生成产物仍主要使用单用户全局目录。多用户改造需要逐步建立请求身份、用户路径、课程归属、后端读取边界和旧数据迁移能力。

这些工作无法在一个可独立实施的 change 中安全完成。本总 change 因此只负责拆分和协调子 change，不作为各领域详细行为的第二套规范来源。

## Goals / Non-Goals

**Goals:**

- 明确必需和可选子 change。
- 明确子 change 的依赖顺序和职责边界。
- 定义总 change 唯一的完成条件和归档顺序。
- 保证每项详细行为只有一个对应子 change 负责定义和验收。

**Non-Goals:**

- 不直接实现任何业务代码。
- 不在总 change 中重复定义请求身份、用户目录、课程存储、材料读取、问答存储或缓存的详细行为。
- 当前阶段不实现生产登录、session、token、可信代理接入或用户管理。
- 当前阶段不要求前端展示或切换当前用户。

## Decisions

### 1. 总 change 只拥有整体交付门槛

总 change 的唯一正式 capability 是 `multi-user-system-rollout`。该 capability 只判断必需子 change 是否全部完成，不定义任何子领域的具体 API、数据结构或存储行为。

如果总 change 的指导文字与某个子 change 的正式 spec 冲突，以负责该领域的子 change 为准。总 change 必须随后修正文档，不能要求子 change 同时满足两套互相矛盾的规范。

### 2. 必需子 change

以下子 change 全部完成后，总 change 才能完成：

| 顺序 | 子 change | 唯一职责 |
| --- | --- | --- |
| 1 | `add-request-user-context` | 在开发环境解析并提供请求级用户身份 |
| 2 | `add-user-data-path-resolver` | 定义用户目录布局、逻辑路径解析和路径安全 |
| 3 | `scope-course-content-by-user` | 按用户隔离课程内容、源文件和课程注册表 |
| 4 | `scope-viewer-artifacts-by-user` | 按用户读取材料列表、材料详情和原始材料 |
| 5 | `scope-viewer-assets-by-user` | 按用户限制资源文件访问 |
| 6 | `scope-system-b-storage-by-user` | 按用户隔离问题、会话、画像、分析和相关产物 |
| 7 | `scope-generation-output-by-user` | 按用户写入课程运行和生成产物 |
| 8 | `scope-user-cache-by-user` | 按用户隔离由用户输入或用户材料产生的缓存 |
| 9 | `migrate-default-user-data` | 把旧单用户数据迁移到 default 用户作用域 |

“完成”表示对应子 change 已经完成实现任务、通过实现一致性验证，并已经归档。只创建 proposal、design、spec 或 tasks 不算完成。

### 3. 可选子 change

以下工作不阻塞当前总 change 完成：

- `add-current-user-state-api`：当前端需要展示当前用户或登录状态时再创建。
- `add-user-auth-management`：需要生产登录、session、token、可信代理身份或用户管理时再创建。

当前阶段只考虑开发环境，不建设或规定生产认证、生产拒绝和生产部署行为，也不能宣称多用户业务功能已经可以在生产环境使用。

### 4. 第一子 change 只负责身份解析

`add-request-user-context` 负责让指定 API 通过统一入口获得当前请求的用户身份。它不修改材料、问答、会话或画像服务的数据目录，不迁移旧数据，也不负责证明两个用户的数据已经隔离。

“两个用户同名课程、材料、会话或问题不能互相读取”只由真正接入相应用户数据范围的后续子 change 验收。

### 5. 后台任务身份传播属于 System B 隔离

当前问答 API 会在返回响应后启动学习者画像更新任务。负责 `scope-system-b-storage-by-user` 的子 change 必须让后台任务继续携带发起请求的用户身份，或者保证后台任务的数据访问已经限定到该用户。

该子 change 必须覆盖两个用户同时提交问题、后台画像分别更新且不会互相覆盖的测试。第一子 change 不负责修改这条后台任务链路。

### 6. 推荐实施顺序

身份解析必须先于路径和存储隔离。用户路径解析必须先于依赖物理目录的材料、资源、System B、生成产物和缓存改造。旧数据迁移必须在新目录和所有必需读写链路稳定后执行。

允许在依赖关系不冲突时并行开发多个业务隔离子 change，但每个子 change 必须独立声明已接入和未接入的数据路径。

### 7. 总 change 最后归档

总 change 在任一必需子 change 尚未完成时必须保持未完成状态。所有必需子 change 完成并归档后，维护者才能完成总 change 的最终检查并归档总 change。

## Risks / Trade-offs

- [总 change 再次复制子规范] -> 总 change 只写职责、顺序和完成门槛；详细行为只写入对应子 change。
- [遗漏非 HTTP 后台入口] -> System B 隔离子 change 明确覆盖后台画像更新任务的用户身份传播。
- [过早宣称生产可用] -> 当前阶段明确只考虑开发环境，不定义生产运行行为。
- [只创建文档就误判完成] -> 必需子 change 必须完成实现、验证和归档，才计入总 change 完成条件。

## Open Questions

无。生产认证和前端当前用户状态的产品形态留给未来可选子 change 决定。

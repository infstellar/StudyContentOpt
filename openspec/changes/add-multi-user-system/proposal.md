## Why

当前项目仍以单用户全局目录保存课程、材料、问答、会话、画像和生成产物，并存在 CLI、tmux 脚本和独立 LangGraph 入口直接读写这些目录。多用户改造横跨身份解析、路径安全、业务存储、执行入口和旧数据迁移，必须拆成多个边界清楚的子 change，避免单个 change 同时修改所有数据链路。

本 change 只管理多用户改造的子 change 清单、实施顺序、跨领域完成门槛和整体完成条件。每项具体 endpoint、DTO、存储和迁移行为由对应子 change 的 spec 独立定义。

## What Changes

- 建立多用户系统的必需子 change 清单和推荐实施顺序。
- 规定总 change 不直接实现业务功能，也不重复定义用户身份、路径解析、材料读取或数据隔离的详细规范。
- 规定 StudyContentOpt FastAPI `/api` 是唯一正常业务入口；浏览器、CLI 和 tmux 等客户端只能通过 HTTP 提交业务标识，不得直接读写用户数据或提交文件系统路径。
- 规定请求解析出的用户作用域必须显式传播到后台任务和图运行，不得通过共享服务实例保存随请求变化的当前用户。
- 将 viewer 材料、逻辑资源访问、用户派生缓存和 System B 存储合并为单一运行时数据子 change，避免四条强耦合链路形成不可安全交付的中间状态。
- 规定合并后的运行时数据子 change 内部先完成用户缓存隔离，再完成 System B 接入，并且整个运行时数据子 change 先于生成流程完成。
- 规定服务启动、健康检查和固定迁移到 default 用户 `u_0` 的工具属于受控控制面例外，其中迁移不得暴露为普通业务 API。
- 规定所有必需子 change 全部实施、验证并归档后，总 change 才能标记完成并归档。
- 规定前端当前用户状态接口和生产认证属于当前阶段的可选增强，不阻塞总 change 完成。
- 规定第一子 change `add-request-user-context` 只负责开发环境的请求用户身份解析；真正的数据隔离由后续子 change 完成。
- 规定问答后台任务的用户身份传播由合并后的运行时数据子 change 完成。

## Capabilities

### New Capabilities

- `multi-user-system-rollout`: 定义多用户总 change 的必需子 change、可选子 change、完成门槛和归档顺序。

### Modified Capabilities

无。

## Impact

- 本 change 不直接修改业务代码、运行配置、数据目录或前端页面。
- 后续实现工作全部在对应子 change 中完成，并由对应子 change 的 spec 和 tasks 验收。
- 现有直接访问用户数据的 CLI、脚本和 LangGraph 真实数据入口将由负责相应领域的子 change 收口为 HTTP 客户端或内部执行链路。
- 总 change 只在所有必需子 change 已实施、验证并归档后完成，且必须最后归档。

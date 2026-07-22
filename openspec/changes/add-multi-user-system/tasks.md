## 1. 总 change 边界

- [x] 1.1 确认本 change 只管理子 change 清单、实施顺序、跨领域与整体完成门槛和归档顺序，不直接实现业务功能。
- [x] 1.2 确认每项详细系统行为只由对应子 change 的 spec 定义，总 change 不复制用户身份、路径或数据隔离规范。
- [x] 1.3 确认总 change 的唯一 capability 为 `multi-user-system-rollout`。
- [x] 1.4 确认 StudyContentOpt `/api` 是唯一正常业务入口，业务 CLI 和脚本只能作为 HTTP 客户端。
- [x] 1.5 确认服务启动、健康检查和固定迁移到 `u_0` 的工具属于窄化的控制面例外。

## 2. 必需子 change

- [ ] 2.1 创建并完成 `add-request-user-context`，只交付开发环境请求级用户身份解析。
- [ ] 2.2 创建并完成 `add-user-data-path-resolver`，覆盖用户目录布局、逻辑路径解析和路径安全。
- [ ] 2.3 创建并完成 `scope-course-content-by-user`，覆盖通过 `/api` 按用户同步和读取课程内容、源文件及课程注册表，并把相关 CLI 和脚本收口为 HTTP 客户端。
- [ ] 2.4 创建并完成 `scope-viewer-artifacts-by-user`，覆盖按请求用户读取材料列表、详情和原始材料，且共享服务不保存当前用户。
- [ ] 2.5 创建并完成 `scope-viewer-assets-by-user`，覆盖逻辑资源标识的用户范围和跨用户拒绝，不接受客户端文件系统路径。
- [ ] 2.6 创建并完成 `scope-user-cache-by-user`，覆盖用户输入和用户材料派生缓存，并让后台任务和图运行使用请求 `UserScope` 对应的 cache 目录。
- [ ] 2.7 创建并完成 `scope-system-b-storage-by-user`，覆盖问题、会话、画像、分析、enrichment、相关产物和后台任务身份传播，并移除直接读写用户数据的业务 CLI。
- [ ] 2.8 创建并完成 `scope-generation-output-by-user`，覆盖通过 `/api` 发起课程运行、向图运行传播用户作用域和按用户写入生成产物，并禁止真实用户数据绕过 FastAPI 入口。
- [ ] 2.9 创建并完成 `migrate-default-user-data`，覆盖旧单用户数据到 default 用户的迁移。

## 3. 子 change 验收责任

- [ ] 3.1 每个子 change 明确列出自己接入和未接入的用户数据路径。
- [ ] 3.2 涉及用户文件路径的子 change 覆盖绝对路径、`..` 路径穿越和跨用户符号链接拒绝。
- [ ] 3.3 真正接入用户数据范围的子 change 覆盖两个用户使用相同业务 ID 时数据不会互相读取或覆盖。
- [ ] 3.4 `scope-system-b-storage-by-user` 覆盖后台画像任务携带发起用户身份，以及两个用户同时提问时画像互不影响。
- [ ] 3.5 涉及正常用户业务的 CLI、tmux wrapper 和脚本只调用 StudyContentOpt `/api`，不直接构造用户目录或读写用户数据。
- [ ] 3.6 业务 API 只使用逻辑业务标识定位服务端数据；携带服务端输入、输出、产物或缓存路径字段的请求返回 4xx，且不启动操作或读写用户数据。
- [ ] 3.7 后台任务和真实用户图运行显式携带发起请求的用户作用域，且应用级共享服务不保存可变当前用户。
- [ ] 3.8 `scope-user-cache-by-user` 在 System B 和生成子 change 之前完成，深层缓存和调试 trace 不再使用全局用户数据目录。
- [ ] 3.9 `migrate-default-user-data` 只迁移到 `u_0`，作为本地控制面工具且不暴露为业务 API；具体执行安全规则由其正式 spec 定义。
- [ ] 3.10 独立 LangGraph 或 Studio 入口不能处理真实课程业务标识或用户数据路径；保留的图调试入口只允许仓库固定 fixture。

## 4. 可选子 change

- [ ] 4.1 当前端需要展示当前用户或登录状态时，再评估 `add-current-user-state-api`。
- [ ] 4.2 需要生产登录、session、token、可信代理身份或用户管理时，再评估 `add-user-auth-management`。

## 5. 总 change 完成与归档

- [ ] 5.1 确认九个必需子 change 均已完成实现任务。
- [ ] 5.2 确认九个必需子 change 均已通过实现与规范一致性验证。
- [ ] 5.3 确认九个必需子 change 均已归档。
- [ ] 5.4 在上述条件全部满足后，最后归档本总 change。

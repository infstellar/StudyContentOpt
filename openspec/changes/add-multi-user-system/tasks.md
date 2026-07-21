## 1. 总 change 边界

- [x] 1.1 确认本 change 只管理子 change 清单、实施顺序、完成门槛和归档顺序，不直接实现业务功能。
- [x] 1.2 确认每项详细系统行为只由对应子 change 的 spec 定义，总 change 不复制用户身份、路径或数据隔离规范。
- [x] 1.3 确认总 change 的唯一 capability 为 `multi-user-system-rollout`。

## 2. 必需子 change

- [ ] 2.1 创建并完成 `add-request-user-context`，只交付开发环境请求级用户身份解析。
- [ ] 2.2 创建并完成 `add-user-data-path-resolver`，覆盖用户目录布局、逻辑路径解析和路径安全。
- [ ] 2.3 创建并完成 `scope-course-content-by-user`，覆盖用户课程内容、源文件和课程注册表。
- [ ] 2.4 创建并完成 `scope-viewer-artifacts-by-user`，覆盖材料列表、详情和原始材料读取。
- [ ] 2.5 创建并完成 `scope-viewer-assets-by-user`，覆盖资源访问的用户范围和跨用户拒绝。
- [ ] 2.6 创建并完成 `scope-system-b-storage-by-user`，覆盖问题、会话、画像、分析和后台任务身份传播。
- [ ] 2.7 创建并完成 `scope-generation-output-by-user`，覆盖课程运行和生成产物写入。
- [ ] 2.8 创建并完成 `scope-user-cache-by-user`，覆盖用户输入和用户材料派生缓存。
- [ ] 2.9 创建并完成 `migrate-default-user-data`，覆盖旧单用户数据到 default 用户的迁移。

## 3. 子 change 验收责任

- [ ] 3.1 每个子 change 明确列出自己接入和未接入的用户数据路径。
- [ ] 3.2 涉及用户文件路径的子 change 覆盖绝对路径、`..` 路径穿越和跨用户符号链接拒绝。
- [ ] 3.3 真正接入用户数据范围的子 change 覆盖两个用户使用相同业务 ID 时数据不会互相读取或覆盖。
- [ ] 3.4 `scope-system-b-storage-by-user` 覆盖后台画像任务携带发起用户身份，以及两个用户同时提问时画像互不影响。

## 4. 可选子 change

- [ ] 4.1 当前端需要展示当前用户或登录状态时，再评估 `add-current-user-state-api`。
- [ ] 4.2 需要生产登录、session、token、可信代理身份或用户管理时，再评估 `add-user-auth-management`。

## 5. 总 change 完成与归档

- [ ] 5.1 确认九个必需子 change 均已完成实现任务。
- [ ] 5.2 确认九个必需子 change 均已通过实现与规范一致性验证。
- [ ] 5.3 确认九个必需子 change 均已归档。
- [ ] 5.4 在上述条件全部满足后，最后归档本总 change。

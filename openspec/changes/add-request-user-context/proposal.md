## Why

多用户系统需要先让相关后端请求得到统一、类型明确的当前用户身份。没有这层入口，后续用户路径、材料读取和 System B 存储只能在各自代码中重复解析凭证，容易形成不一致的用户边界。

本 change 只交付开发环境的请求用户身份解析基础设施，不交付用户数据隔离，也不定义测试或生产环境的认证和拒绝行为。

## What Changes

- 新增请求级 `UserContext`，至少包含 `user_id: UserId`。
- 新增 signed 64-bit 范围内的非负数字用户 ID：`0` 表示 default 用户，未来注册用户使用 `1` 以上的值。
- 开发环境无凭证请求解析为 default 用户。
- 新增仅供开发环境使用的 `X-User-Id` 凭证入口，并通过默认关闭的显式开关保护。
- 开发凭证开关关闭时拒绝 `X-User-Id`，不得静默忽略后回落到 default 用户。
- 拒绝重复、带空白、Unicode 数字、前导零、超出范围或包含路径语义的用户 ID。
- 统一错误响应：HTTP 状态和 `detail.error_code` 是稳定程序契约；`detail.error_message` 必须存在且可读，但不保证逐字不变。
- 将用户数据 API 注册到默认执行统一用户上下文 dependency 的 `/api` router；`/healthz` 等公开接口显式保留在该 router 之外。
- 增加路由依赖清单测试，遍历 FastAPI 路由并拒绝任何漏接统一 dependency 的 `/api` 路由。
- 明确本阶段允许路由获得 `UserContext` 后继续调用现有单用户服务，不要求服务立即按用户选择数据。
- 明确本阶段不修改问答后台任务的用户身份传播；该工作由后续 System B 数据隔离子 change 完成。

## Capabilities

### New Capabilities

- `request-user-context`: 定义开发环境请求如何解析用户身份、用户 ID 约束、开发凭证开关和统一错误契约。

### Modified Capabilities

无。

## Impact

- 后端新增统一用户上下文 dependency 和用户身份类型。
- viewer、assets、System B、手动策略调用和文本润色路由接入默认受保护的 `/api` router，并由测试持续检查覆盖完整性。
- 本 change 不修改用户数据目录、现有服务的数据访问范围或旧数据位置，因此完成后仍未实现用户数据隔离。
- 本 change 不定义测试或生产环境的登录、session、token、可信代理接入或拒绝行为，不能作为生产多用户方案发布。

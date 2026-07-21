## 1. 开发凭证配置和错误契约测试

- [x] 1.1 新增配置测试，确认 `dev_user_header_enabled` / `SCO_DEV_USER_HEADER_ENABLED` 默认关闭并能显式开启。
- [x] 1.2 新增开发凭证错误测试，断言数字 HTTP 状态和 `detail.error_code`。
- [x] 1.3 确认开发凭证错误包含非空、可读的 `detail.error_message`，但测试不逐字锁定提示文字。

## 2. 用户 ID 和开发凭证解析测试

- [x] 2.1 新增 `UserId` 构造测试，覆盖 `0`、正整数、signed 64-bit 上限和超出上限。
- [x] 2.2 新增开发凭证解析测试，覆盖重复 header、前后空白、Unicode 数字、正负号、小数、空字符串、非数字字符串、前导零和路径语义输入。
- [x] 2.3 新增无凭证开发请求测试，确认请求解析为 `UserId(value=0)`。
- [x] 2.4 新增开发凭证开关开启的请求测试，确认合法 `X-User-Id` 解析为对应 `UserContext`。
- [x] 2.5 新增开发凭证开关关闭时携带 `X-User-Id` 的测试，确认返回 `400 development_credential_not_allowed` 且不回落到 default 用户。
- [x] 2.6 新增健康检查测试，确认 `/healthz` 不强制解析用户上下文。
- [x] 2.7 确认语法合法但未注册的用户 ID 不因缺少用户注册表而被拒绝。
- [x] 2.8 新增路由依赖清单测试，遍历所有 `/api` 路由并断言 dependency 图包含统一用户上下文入口；当前公开 `/api` 例外清单为空。

## 3. 用户上下文实现

- [x] 3.1 新增后端用户上下文模块，定义 `UserId`、`UserContext` 和开发凭证来源结构，并补充必要中文 docstring。
- [x] 3.2 新增默认关闭的 `dev_user_header_enabled` / `SCO_DEV_USER_HEADER_ENABLED` 配置，不修改现有 `app_env` 行为。
- [x] 3.3 实现开发凭证开关门禁，只有开关开启时解析 `X-User-Id`。
- [x] 3.4 实现规范数字用户 ID 解析并返回 `UserId(value=...)`。
- [x] 3.5 实现开发环境无凭证 default fallback 和开关关闭时拒绝开发 header。
- [x] 3.6 实现统一 FastAPI dependency，供路由获得当前请求的 `UserContext`。
- [x] 3.7 确保路由和服务不自行解析 header、cookie、token、query `user_id` 或 request body `user_id`。
- [x] 3.8 确保新增身份边界不使用裸 `int` 表达当前用户。

## 4. 路由接入和阶段边界

- [x] 4.1 创建默认执行统一用户上下文 dependency 的 `/api` router，并将材料、资源、System B、手动策略调用和文本润色相关路由注册到该 router。
- [x] 4.2 让当前用户数据路由显式声明同一个 dependency 参数并获得 `UserContext`，确认 FastAPI 在同一请求内复用 dependency cache 的解析结果。
- [x] 4.3 保持 `/healthz` 和非用户数据接口在默认受保护的 `/api` router 之外，不强制解析用户上下文。
- [x] 4.4 允许路由解析 `UserContext` 后继续调用现有单用户服务，不修改服务的数据目录或数据访问范围。
- [x] 4.5 不创建用户路径 resolver，不迁移旧数据，不改变用户文件落盘位置。
- [x] 4.6 不给共享服务实例增加 `current_user`、`current_user_id`、请求级当前用户目录或 `request.state` 身份字段。
- [x] 4.7 不修改现有问答后台画像任务的参数；把用户身份传播留给 `scope-system-b-storage-by-user`。
- [x] 4.8 在 change 说明和测试名称中明确：本阶段完成后仍未实现用户数据隔离，且只定义开发环境行为。

## 5. 验证

- [x] 5.1 运行新增用户 ID、开发凭证解析、路由 dependency 和路由覆盖清单测试。
- [x] 5.2 运行受影响的 webapp API 测试，确认现有开发调用保持可用。
- [x] 5.3 运行 `openspec validate add-request-user-context --strict`。
- [x] 5.4 确认本 change 未新增或重命名 LLM operation_name。

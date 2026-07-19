## ADDED Requirements

### Requirement: 开发环境用户数据请求必须通过统一入口解析用户上下文

任何可能读取或写入用户相关数据的开发环境后端请求 MUST 通过统一入口解析出请求级 `UserContext`。`UserContext` MUST 至少包含 `user_id: UserId`，并且同一次请求内依赖该上下文的路由处理 MUST 使用同一个解析结果。

`UserId` MUST 承载 signed 64-bit 范围内的非负整数 `value`，合法范围 MUST 是 `0 <= value <= 9223372036854775807`。`UserId(value=0)` MUST 表示 default 用户。

#### Scenario: 无凭证请求解析为 default 用户

- **WHEN** 开发环境用户数据 API 请求没有提供用户凭证
- **THEN** 后端 MUST 将该请求解析为 `UserId(value=0)` 的 `UserContext`
- **AND** 请求 MUST 保持现有无凭证本地调用行为可用

#### Scenario: 带开发凭证请求解析为指定用户

- **WHEN** 显式开发凭证开关已开启
- **AND** 开发环境用户数据 API 请求携带 `X-User-Id: 3`
- **THEN** 后端 MUST 将该请求解析为 `user_id=UserId(value=3)` 的 `UserContext`

#### Scenario: 用户数据路由必须经过统一入口

- **WHEN** 请求访问材料、资源、学习者画像、问题、问题聊天、问题会话、手动策略调用或文本润色路由
- **THEN** 后端 MUST 通过统一用户上下文入口解析 `UserContext`
- **AND** 路由 MUST NOT 自行读取 `X-User-Id`、cookie、bearer token 或其他具体凭证来源

#### Scenario: 新增用户数据路由默认解析用户上下文

- **WHEN** 开发者新增 `/api` 用户数据路由
- **THEN** 该路由 MUST 注册到默认执行统一用户上下文 dependency 的 router，或显式声明同一 dependency
- **AND** 未声明为公开例外的 `/api` 路由 MUST NOT 绕过用户上下文解析

#### Scenario: 路由和处理函数复用同一解析结果

- **WHEN** router 级 dependency 和路由函数参数引用同一个统一用户上下文 dependency
- **THEN** 后端 MUST 在同一次请求内复用 dependency cache 中的同一解析结果
- **AND** 后端 MUST NOT 为同一请求独立解析出多个当前用户上下文

#### Scenario: 路由覆盖测试发现漏接

- **WHEN** 任一未列入公开例外的 `/api` 路由的 dependency 图不包含统一用户上下文 dependency
- **THEN** 路由覆盖测试 MUST 失败
- **AND** 当前公开 `/api` 例外清单 MUST 为空

#### Scenario: 第一阶段不要求现有服务使用用户上下文

- **WHEN** 用户数据路由已经通过统一入口获得 `UserContext`
- **THEN** 本 change MAY 继续调用尚未接入用户范围的现有单用户服务
- **AND** 本 change MUST NOT 因路由已获得 `UserContext` 而宣称用户数据已经隔离

#### Scenario: 非用户数据接口不强制解析用户上下文

- **WHEN** 请求访问 `/healthz`
- **THEN** 后端 MUST NOT 要求该请求经过用户上下文解析
- **AND** 非法 `X-User-Id` MUST NOT 影响健康检查响应
- **AND** `/healthz` MUST 保留在默认受保护的 `/api` router 之外

### Requirement: 开发用户 ID 必须是规范数字

启用开发凭证解析时，后端 MUST 要求 `X-User-Id` header 恰好出现一次，并且只接受无前后空白的 ASCII 规范十进制用户 ID。合法输入 MUST 是 `0` 或不带前导零的正整数，解析值 MUST 满足 `0 <= value <= 9223372036854775807`。

重复 header、前后空白、Unicode 数字、正负号、小数、空字符串、非数字字符串、前导零、超出 signed 64-bit 上限或包含路径语义的值 MUST 返回 `400 Bad Request` 和 `invalid_user_id`。本阶段 MUST NOT 要求该用户 ID 已存在、启用或已授权。

#### Scenario: 接受规范用户 ID

- **WHEN** 开发凭证分别携带 `X-User-Id: 0`、`X-User-Id: 3` 或 `X-User-Id: 9223372036854775807`
- **THEN** 后端 MUST 构造对应数值的 `UserId`

#### Scenario: 拒绝非规范用户 ID

- **WHEN** `X-User-Id` 为带空白的 `3`、Unicode 数字 `３`、`+3`、`-1`、`1.5`、`abc`、空字符串、`001`、`9223372036854775808` 或包含路径语义的值
- **THEN** 后端 MUST 返回 `400 Bad Request`
- **AND** 响应 `detail.error_code` MUST 为 `invalid_user_id`
- **AND** 后端 MUST NOT 使用该值构造用户身份或用户路径

#### Scenario: 拒绝重复开发用户 ID header

- **WHEN** 请求携带多个 `X-User-Id` header
- **THEN** 后端 MUST 返回 `400 Bad Request`
- **AND** 响应 `detail.error_code` MUST 为 `invalid_user_id`

### Requirement: 外部 API 不得从业务参数接受当前用户身份

用户数据 API MUST NOT 通过 query 参数或 request body 字段接收 `user_id` 作为当前请求的身份来源。当前用户身份 MUST 由统一用户上下文入口从允许的凭证来源解析。

#### Scenario: query user_id 不能成为当前用户

- **WHEN** 用户数据 API 请求在 query string 中携带 `user_id=3`
- **THEN** 后端 MUST NOT 将该参数作为当前用户身份
- **AND** 当前用户身份 MUST 继续由统一入口解析

#### Scenario: 业务请求体不新增身份字段

- **WHEN** 用户数据 API 接收业务 request body
- **THEN** 业务 DTO MUST NOT 通过新增 `user_id` 字段表达当前请求身份

### Requirement: 用户身份不得用裸整数传递

当前用户身份 MUST 使用 `UserContext`、`UserId`、`UserScope`、`UserDataAccess` 或等价名义类型表达，MUST NOT 使用裸 `int`、普通数字变量或无身份语义的字典字段。

本 change 不要求现有单用户服务立即新增用户参数。后续数据隔离子 change 一旦让服务、路径解析器或存储访问需要当前用户，MUST 使用上述名义类型。

#### Scenario: 普通计算结果不能成为用户身份

- **WHEN** 业务流程产生 period 数量、token 数量或列表索引等普通整数
- **THEN** 该整数 MUST NOT 被直接用作当前用户身份

#### Scenario: 后续用户数据服务使用名义身份类型

- **WHEN** 后续数据隔离子 change 让服务或路径解析器需要当前用户身份
- **THEN** 调用边界 MUST 接收 `UserContext`、`UserId`、`UserScope`、`UserDataAccess` 或等价类型
- **AND** 调用边界 MUST NOT 以裸 `int` 表达当前用户身份

### Requirement: 共享服务不得保存请求级用户状态

应用级共享服务实例 MUST NOT 保存 `current_user`、`current_user_id`、当前用户目录或其他随请求变化的用户状态。本阶段路由获得用户上下文后 MAY 继续调用现有单用户服务，但 MUST NOT 通过修改共享实例字段传递当前用户。

#### Scenario: 共享服务实例保持稳定状态

- **WHEN** FastAPI 应用启动并创建应用级服务实例
- **THEN** 这些实例 MUST 只保存稳定配置、客户端对象和现有单用户路径状态
- **AND** 这些实例 MUST NOT 按请求写入当前用户身份

### Requirement: 开发凭证必须由显式开关启用

`X-User-Id` MUST 只在 `dev_user_header_enabled=true` 时启用。该开关 MUST 默认关闭。`X-User-Id` MUST NOT 被记录为正式登录状态、session、权限证明或生产可信身份。

开发凭证开关关闭时，用户数据请求携带 `X-User-Id` MUST 返回 `400 Bad Request` 和 `development_credential_not_allowed`。后端 MUST NOT 静默忽略该 header 后把请求解析为 default 用户。

#### Scenario: 开发凭证只产生请求用户上下文

- **WHEN** 开发凭证开关开启
- **AND** 请求携带合法 `X-User-Id`
- **THEN** 后端 MUST 只将其解析为请求级 `UserContext`
- **AND** 后端 MUST NOT 将该 header 视为认证或授权证明

#### Scenario: 开发凭证开关关闭时拒绝 header

- **WHEN** 开发凭证开关关闭
- **AND** 用户数据请求携带 `X-User-Id`
- **THEN** 后端 MUST 返回 `400 Bad Request`
- **AND** 响应 `detail.error_code` MUST 为 `development_credential_not_allowed`
- **AND** 后端 MUST NOT 把该请求解析为 default 用户

### Requirement: 开发凭证错误必须提供稳定机器契约

开发凭证错误的数字 HTTP 状态和 `detail.error_code` MUST 保持稳定。响应 MUST 携带非空、可读的 `detail.error_message`，但该提示文字 MUST NOT 被定义为逐字稳定的程序契约。客户端和自动化处理 MUST 根据 HTTP 状态和 `error_code` 判断错误类型，MUST NOT 根据 `error_message` 的具体文字判断。

#### Scenario: 客户端根据错误码处理开发凭证错误

- **WHEN** 后端返回开发凭证错误
- **THEN** 响应 MUST 包含规定的 HTTP 状态和 `detail.error_code`
- **AND** 响应 MUST 包含非空 `detail.error_message`
- **AND** 客户端 MUST NOT 要求提示文字与某个固定句子逐字相同

### Requirement: 后台任务身份传播不属于本 change

本 change MUST 只让问题和问题聊天路由经过统一用户上下文入口，MUST NOT 要求现有后台画像更新任务立即接收用户身份。后台任务的数据范围 MUST 由后续 `scope-system-b-storage-by-user` 定义和验证。

#### Scenario: 第一阶段保留现有后台任务参数

- **WHEN** 问题路由已经解析出请求级 `UserContext`
- **THEN** 本 change MAY 继续只把现有问题编号传给后台画像更新任务
- **AND** 本 change MUST NOT 宣称后台画像已经按用户隔离

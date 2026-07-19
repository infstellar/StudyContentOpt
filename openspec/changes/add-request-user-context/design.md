## Context

当前 FastAPI 应用在启动时创建共享的材料、问答和学习者画像服务。这些服务仍然读取单用户全局目录，也没有请求级用户身份参数。

多用户改造的第一步是为开发环境建立统一的请求身份入口。后续子 change 才会让路径解析和业务存储真正使用该身份。本 change 因此必须区分“识别当前用户”和“按照当前用户隔离数据”这两个阶段。

## Goals / Non-Goals

**Goals:**

- 提供统一的请求级 `UserContext` 和 `UserId`。
- 保持开发环境的 default 用户兼容行为。
- 提供由默认关闭开关保护的开发凭证 `X-User-Id`。
- 让用户数据 API 默认经过统一 FastAPI dependency，并让当前路由显式获得当前用户身份。
- 让自动化测试在新增 `/api` 路由漏接 dependency 时失败。
- 提供稳定的 HTTP 状态和错误码契约。

**Non-Goals:**

- 不实现材料、资源、问答、会话、画像、缓存或生成产物的数据隔离。
- 不创建 `user_data/u_{user_id.value}` 路径解析器，也不迁移旧数据。
- 不定义测试或生产环境的登录、注册、session、token、可信代理接入、权限、拒绝行为或用户管理。
- 不修改现有 `app_env` 字段或增加运行环境枚举。
- 不让现有单用户服务方法立即接收 `UserContext`。
- 不修改问答后台画像任务的用户身份传播。
- 不实现 `/api/current-user`、`/api/me` 或前端用户状态展示。

## Decisions

### 1. 使用 `UserId` 表达内部用户身份

`UserContext.user_id` 使用 `UserId` 值对象。`UserId.value` 是 signed 64-bit 范围内的非负整数，即 `0 <= value <= 9223372036854775807`。`0` 表示 default 用户，未来注册用户从 `1` 开始分配。

用户数据链路不得把普通 `int` 当作当前用户身份。后续需要传递身份时使用 `UserContext`、`UserId`、`UserScope`、`UserDataAccess` 或等价名义类型。

### 2. 开发凭证由显式开关保护

第一版开发凭证使用 `X-User-Id`。只有默认关闭的 `dev_user_header_enabled` 显式设为 `true` 时，后端才解析该 header。

`X-User-Id` 只声明开发请求希望使用的内部用户 ID，不是登录状态、权限证明或生产可信身份。

开发凭证开关关闭时，请求携带 `X-User-Id` 必须返回 `400 Bad Request` 和 `development_credential_not_allowed`。后端不得静默忽略该 header 后把请求当作 default 用户，因为调用者会误以为指定用户已经生效。

无 `X-User-Id` 的开发请求始终解析为 default 用户。当前阶段明确接受开发服务的现有网络监听方式和无凭证 default 用户行为，不引入认证或监听地址改造。

### 3. 严格解析开发用户 ID

`X-User-Id` 必须恰好出现一次，只接受无前后空白的 ASCII 规范十进制文本：`0` 或不带前导零的正整数。解析值不得超过 `9223372036854775807`。

重复 header、空白、Unicode 数字、正负号、小数、空字符串、非数字字符串、前导零、超出范围和路径语义输入都返回 `400 Bad Request` 和 `invalid_user_id`。

本阶段只校验数字语法和范围，不检查用户是否已经注册、启用或授权。

### 4. 稳定错误码，不锁定提示文字

开发凭证错误响应包含数字 HTTP 状态、`detail.error_code` 和 `detail.error_message`。

HTTP 状态和 `error_code` 是程序契约，测试和客户端可以依赖。`error_message` 用于人类阅读，必须存在且能够说明问题，但允许以后修改措辞、标点或翻译。客户端不得根据提示文字判断错误类型。

### 5. 路由统一解析，服务暂不使用身份

实现提供类似 `get_current_user_context(request)` 的 FastAPI dependency，以及带 `prefix="/api"` 和 router 级 dependency 的 `APIRouter`。所有用户数据 API 默认注册到该 router，使新增路由即使暂时不消费返回值，也会先完成统一用户上下文解析。

当前需要证明身份入口已经接通的路由同时显式声明同一个 dependency 参数并获得 `UserContext`。FastAPI 的请求级 dependency cache 必须保证 router 和路由函数引用同一 callable 时只解析一次，不得为同一请求构造互相独立的当前用户结果。

以下用户相关 API 必须注册到默认受保护的 router，并显式获得 `UserContext`：

- `GET /api/materials`
- `GET /api/materials/{material_key:path}`
- `GET /api/materials/{material_key:path}/raw`
- `GET /api/assets`
- `GET /api/materials/{material_key:path}/learner-profile`
- `POST /api/questions`
- `POST /api/question-chat/stream`
- section 会话摘要、材料会话列表和会话详情接口
- `POST /api/manual-strategy-invocations`
- `POST /api/text-polish`

路由和服务不得自行解析具体 header、cookie 或 token。外部 API 不通过 query 参数或 request body 接收 `user_id` 作为身份来源，也不得通过 `request.state` 代替显式 dependency 参数传递当前用户。

`/healthz` 保留在默认受保护的 router 之外。未来确实需要公开的 `/api` 接口时，必须在设计和路由覆盖测试的显式 allowlist 中登记；当前 allowlist 为空。

测试必须遍历 FastAPI 的 `/api` 路由及其 dependency 图，断言每条路由都包含统一用户上下文 dependency。任何直接注册到 `app`、其他 router 或错误 router 且漏接 dependency 的 `/api` 路由都必须让测试失败。

本阶段的完成条件是指定路由能够获得正确且一致的 `UserContext`。路由可以在验证 dependency 后继续调用现有单用户服务，不要求把 `UserContext` 传给这些服务。完成本 change 不代表用户数据已经隔离。

### 6. 后台任务身份传播交给 System B 隔离子 change

`POST /api/questions` 和 `POST /api/question-chat/stream` 当前会创建后台画像更新任务。本 change 只要求这两个路由经过统一用户上下文 dependency，不修改后台任务参数。

后续 `scope-system-b-storage-by-user` 必须让后台任务的数据访问限定到发起请求的用户，并覆盖两个用户同时提问时画像互不影响的测试。

### 7. 共享服务不得保存请求级用户状态

本阶段不得通过给共享服务实例增加 `current_user`、`current_user_id` 或当前用户目录字段来传递身份。后续数据隔离子 change 应通过显式参数、不可变 resolver 或请求级数据访问对象接入用户范围。

## Risks / Trade-offs

- [误把身份解析当成数据隔离] -> proposal、spec 和 tasks 明确本阶段只让路由获得用户身份。
- [开发 header 被误认为正式认证] -> 只通过显式开关启用，并明确其不代表登录或授权。
- [开发服务可被同网段访问] -> 当前仅考虑开发环境并接受现有监听方式；需要生产或不可信网络时另行设计认证和部署边界。
- [新增用户数据路由漏接身份入口] -> `/api` router 默认执行 dependency，并由路由依赖清单测试检查所有 `/api` 路由；公开例外必须显式登记。
- [前端依赖提示文字] -> 只承诺 HTTP 状态和 `error_code` 稳定。
- [后台任务将来缺少用户范围] -> 明确分配给 System B 数据隔离子 change。

## Open Questions

无。测试和生产环境行为不属于本 change；生产身份来源和前端用户状态由未来独立子 change 决定。

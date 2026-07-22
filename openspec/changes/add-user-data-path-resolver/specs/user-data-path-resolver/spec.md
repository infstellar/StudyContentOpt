## ADDED Requirements

### Requirement: 用户数据目录必须按用户 ID 隔离

每个用户的数据 MUST 存放在独立的用户根 `user_data/u_{id.value}/` 下。该根下 MUST 包含三个顶层子目录：`courses/`、`artifacts/`、`cache/`。`system_b` 数据目录 MUST 位于 `artifacts/system_b/` 内，不得单独成为用户根下的顶层目录。

`UserId(value=0)` MUST 对应目录名 `u_0`。目录名规则 MUST 为 `u_{id.value}`，不填充零位，不做其他格式变换。

#### Scenario: default 用户映射到 u_0

- **WHEN** 使用 `UserId(value=0)` 构造 `UserScope`
- **THEN** `scope.root()` MUST 为 `user_data_dir / "u_0"`
- **AND** `scope.courses_dir()` MUST 为 `user_data_dir / "u_0" / "courses"`
- **AND** `scope.artifacts_dir()` MUST 为 `user_data_dir / "u_0" / "artifacts"`
- **AND** `scope.cache_dir()` MUST 为 `user_data_dir / "u_0" / "cache"`
- **AND** `scope.system_b_dir()` MUST 为 `user_data_dir / "u_0" / "artifacts" / "system_b"`

#### Scenario: 不同用户的目录根互不相同

- **WHEN** 分别为 `UserId(value=0)` 和 `UserId(value=3)` 构造 `UserScope`
- **THEN** 两个 scope 的 `root()` MUST 互不相同且互不包含对方
- **AND** `u_0` scope 的任何访问器路径 MUST NOT 与 `u_3` scope 的任何访问器路径相同

### Requirement: UserScope 必须使用名义类型，不得接受裸整数

`resolve_user_scope` MUST 接受 `UserContext` 作为用户身份输入，从中取出 `user_id` 构造 `UserScope`，MUST NOT 接受裸 `int`。`resolve_user_scope` MUST 在运行时拒绝非 `UserContext` 输入。`UserScope` 值对象内部 MUST 以 `UserId` 表达身份，MUST NOT 以裸 `int` 表达，并且 MUST 在构造时执行运行时类型校验。`UserScope` MUST 是不可变值对象，构造后其 `root()` 等访问器的返回值 MUST NOT 随时间变化。

后台任务等非请求调用方若将来需要按用户构造 `UserScope`，MUST 由引入该需求的子 change 定义对应入口，本 change MUST NOT 预先为 `resolve_user_scope` 增加 `UserId` 或其他重载。

`resolve_user_scope` 收到的 `user_data_dir` MUST 已经是绝对路径。`resolve_user_scope` 和 `UserScope` 构造器 MUST 在运行时拒绝相对 `user_data_dir`。把配置里的相对默认值 join 到项目根并解析为绝对路径，MUST 由调用方（接入子 change 的 `create_webapp`）在调用前完成；`resolve_user_scope` 与 `UserScope` MUST NOT 自行猜测项目根或相对基准。

#### Scenario: 名义类型拒绝裸整数

- **WHEN** 调用方尝试将裸 `int` 直接传给 `resolve_user_scope` 作为用户参数
- **THEN** `resolve_user_scope` MUST 在运行时抛出类型错误
- **AND** MUST NOT 将该整数解释为用户身份

#### Scenario: UserScope 构造器拒绝错误身份类型

- **WHEN** 调用方尝试使用裸 `int` 代替 `UserId` 直接构造 `UserScope`
- **THEN** `UserScope` MUST 在构造时抛出类型错误
- **AND** MUST NOT 延迟到访问器读取用户 ID 时才失败

#### Scenario: 相对用户数据根被拒绝

- **WHEN** 调用方将 `Path("user_data")` 传给 `resolve_user_scope` 或直接用于构造 `UserScope`
- **THEN** MUST 在构造用户作用域时抛出路径配置错误
- **AND** MUST NOT 返回任何相对的用户目录访问器结果

#### Scenario: UserScope 冻结后访问器稳定

- **WHEN** 构造 `UserScope(user_id=UserId(value=3), user_data_dir=Path("/data"))`
- **THEN** 多次调用 `scope.artifacts_dir()` MUST 返回相同的 `Path("/data/u_3/artifacts")`
- **AND** 外部代码 MUST NOT 能修改 `scope` 的内部状态

### Requirement: resolve_within 必须将路径落点限制在指定基准目录内

`UserScope.resolve_within(target, relative)` 的第一个参数 `target` MUST 是 `ScopeDir` 枚举成员，而非裸 `Path`。`ScopeDir` MUST 只包含 `COURSES`、`ARTIFACTS`、`CACHE`、`SYSTEM_B` 四个成员，分别对应 `courses_dir()`、`artifacts_dir()`、`cache_dir()`、`system_b_dir()`。`resolve_within` MUST 在内部根据 `target` 调用对应访问器得到 base，MUST NOT 接受调用方直接传入任意 `Path` 作为基准。

`ScopeDir` MUST NOT 包含 `ROOT` 成员，`resolve_within` MUST NOT 提供任何以用户根 `root()` 为基准的解析路径。不可信相对路径必须在某个具体子目录内解析；以 `root()` 为基准会放宽边界，使 `cache/` 下的输入得以跨到 `artifacts/`，属于变相绕过子目录隔离。若可信代码需要用户根路径，MUST 直接调用 `root()` 访问器，MUST NOT 通过 `resolve_within` 获取。

确定 base 后，`resolve_within` MUST 执行以下步骤：将 `base / relative` 调用 `.resolve()` 得到落点 realpath，并对 `base` 调用 `.resolve()` 得到 base realpath，然后使用落点 realpath 的 `is_relative_to(base realpath)` 判断落点。落点在 `base` 内则返回该绝对路径；否则 MUST 抛出专用异常，MUST NOT 返回 `base` 外的路径。

边界比较的两端 MUST 同为已解析的 realpath。`resolve_within` MUST NOT 只解析落点一侧而拿未解析的 `base` 做比较；否则当 `user_data_dir` 为相对路径或其祖先目录为符号链接时，合法路径会被误判为越界。

`.resolve()` MUST 以非严格模式执行（`strict=False` 或等价的 `os.path.realpath`）：目标路径的尾部组件不存在时 MUST NOT 抛错（读写尚未创建的文件是正常场景），但已存在的符号链接组件 MUST 被真实跟随。`resolve_within` MUST NOT 使用只做字符串折叠、不跟随符号链接的纯词法归一化（如 `os.path.normpath`、`PurePath` 拼接）替代 `.resolve()`；否则跨子目录或跨用户的路径不会被展开，越权路径会被放行。

本 change 的符号链接保证仅覆盖 `relative` 解析过程中经过的符号链接，不覆盖用户根或 `target` 基准目录自身已被替换为跨用户符号链接的情况；后者 MUST 由后续独立 change 处理。

边界检查 MUST 使用由 `target` 映射出的访问器输出，MUST NOT 使用共享父目录 `user_data/`、用户根 `root()` 或与 `relative` 语义无关的其他根。

#### Scenario: 合法相对路径正常解析

- **WHEN** 调用 `scope_for_u1.resolve_within(ScopeDir.ARTIFACTS, "math/lesson-1")`
- **THEN** MUST 返回 `user_data/u_1/artifacts/math/lesson-1` 的绝对路径
- **AND** 该路径 MUST is_relative_to `user_data/u_1/artifacts/`

#### Scenario: 祖先目录为符号链接时合法路径不被误判

- **WHEN** `user_data_dir` 的某级祖先目录是符号链接（例如 `user_data/` 位于 `/tmp` 下，而 `/tmp` 指向 `/private/tmp`）
- **AND** 调用 `scope_for_u1.resolve_within(ScopeDir.ARTIFACTS, "math/lesson-1")`
- **THEN** 落点 realpath 与 base realpath 同为跟随符号链接后的路径
- **AND** MUST 判定该合法路径在 `base` 内并正常返回
- **AND** MUST NOT 因 `base` 未解析、两端路径形态不一致而误判为越界

#### Scenario: 包含 .. 的路径被拒绝

- **WHEN** 调用 `scope_for_u1.resolve_within(ScopeDir.ARTIFACTS, "../../u_0/artifacts/secret")`
- **THEN** `.resolve()` 后落点在 `user_data/u_0/` 下，逃出了 `base`
- **AND** `resolve_within` MUST 抛出异常
- **AND** MUST NOT 返回任何路径

#### Scenario: 跨用户符号链接被拒绝

- **WHEN** `user_data/u_1/artifacts/evil_link` 是一个指向 `user_data/u_0/artifacts/` 的符号链接
- **AND** 调用 `scope_for_u1.resolve_within(ScopeDir.ARTIFACTS, "evil_link/secret.json")`
- **THEN** `.resolve()` 跟随符号链接后落点在 `user_data/u_0/` 下，逃出了 `base`
- **AND** `resolve_within` MUST 抛出异常，因为落点不在 `artifacts_dir()` 内
- **AND** MUST NOT 因为落点仍在 `user_data/` 下就误判为合法
- **NOTE（TOCTOU 边界）** 此校验在解析时进行，不在 open/write 时进行；若将来引入用户上传或解压功能，接入该功能的子 change MUST 在实际打开文件时以 `O_NOFOLLOW` 或二次校验作为补充

#### Scenario: 绝对路径输入被拒绝

- **WHEN** 调用 `scope_for_u1.resolve_within(ScopeDir.ARTIFACTS, "/etc/passwd")`
- **THEN** `resolve_within` MUST 抛出异常
- **AND** MUST NOT 返回 `base` 外的路径

#### Scenario: 空路径或等价于 base 自身的输入被拒绝

- **WHEN** 调用 `scope_for_u1.resolve_within(ScopeDir.ARTIFACTS, "")` 或 `scope_for_u1.resolve_within(ScopeDir.ARTIFACTS, ".")`
- **THEN** `resolve_within` MUST 抛出异常
- **AND** MUST NOT 返回 `base` 自身
- **AND** MUST NOT 把"落点等于 `base`"当作合法结果放行

#### Scenario: 无法以用户根为基准跨子目录穿越

- **WHEN** 调用方持有 `scope_for_u1`，希望以用户根为基准解析一个会从 `cache/` 跨到 `artifacts/` 的相对路径
- **THEN** `ScopeDir` MUST NOT 提供 `ROOT` 成员，调用方无法把用户根作为 `target` 传入
- **AND** 以 `ScopeDir.CACHE` 为 `target` 传入 `"../artifacts/secret.json"` 时，`.resolve()` 后落点逃出 `cache/`，`resolve_within` MUST 抛出异常
- **AND** MUST NOT 因为落点仍在 `user_data/u_1/` 用户根内就误判为合法

### Requirement: resolver 必须无副作用，不得创建目录

`UserScope` 的访问器和 `resolve_within` MUST 只做路径计算，MUST NOT 创建目录、写入文件或以任何方式修改文件系统。目录的创建 MUST 由后续真正读写用户数据的接入子 change 负责，不属于本 change。

#### Scenario: 计算路径不产生磁盘副作用

- **WHEN** 调用 `scope.artifacts_dir()`、`scope.system_b_dir()` 或 `scope.resolve_within(...)`
- **THEN** MUST 只返回路径结果
- **AND** MUST NOT 在磁盘上创建任何目录或文件
- **AND** 特别地 MUST NOT 在 `user_data/u_0/` 下创建任何内容

### Requirement: 目录访问器返回受信任路径，无需经过 resolve_within

`UserScope` 的访问器（`courses_dir()`、`artifacts_dir()`、`cache_dir()`、`system_b_dir()`、`root()`）MUST 只返回由 resolver 内部从 `UserId` 和 `user_data_dir` 推导的路径，不接受任何来自外部的相对路径输入。这些访问器返回的路径可直接用于构造和读写目录，无需再调用 `resolve_within`。

`resolve_within` 只用于处理来自外部来源的相对路径（注册表字段、URL 参数、文件扫描结果等）。

#### Scenario: 访问器路径无需二次校验

- **WHEN** 下游代码通过 `scope.artifacts_dir()` 获取路径
- **THEN** 该路径 MUST 已经是合法的用户根内绝对路径
- **AND** 下游代码 MUST NOT 需要再对该路径调用 `resolve_within`

### Requirement: user_data_dir 必须可配置

后端 MUST 提供 `user_data_dir: Path` 配置字段，用于指定所有用户数据的共享父目录。该字段 MUST 默认为 `Path("user_data")`，与现有 `output_dir`、`cache_dir` 字段并列。

该字段默认值只是一个目录名；把它解析为项目根下的绝对路径（`项目根 / user_data`）MUST 由后续接入子 change 在 `create_webapp` 中完成，与现有 `artifacts` 目录的处理方式一致。本 change MUST NOT 承诺或实现"相对项目根解析"，也 MUST NOT 修改 `create_webapp`。

#### Scenario: 默认配置为 user_data 目录名

- **WHEN** 未在环境变量或配置文件中指定 `user_data_dir`
- **THEN** 配置字段 MUST 为 `Path("user_data")`
- **AND** 本 change MUST NOT 负责把该相对默认值解析为项目根下的绝对路径

#### Scenario: 可通过环境变量覆盖

- **WHEN** 环境变量 `SCO_USER_DATA_DIR` 设置为一个有效路径
- **THEN** `user_data_dir` 配置字段 MUST 使用该路径

### Requirement: 本 change 不接入业务服务

本 change MUST NOT 修改 `create_webapp`、`ViewerService.__init__`、`LearnerProfileService` 的初始化逻辑，MUST NOT 修改 `load_project_course_registry` 或任何路由 handler。`UserScope` 的任何访问器 MUST NOT 在本 change 内被已有业务服务调用。

#### Scenario: 业务服务仍使用原有路径

- **WHEN** 本 change 完成后运行现有测试
- **THEN** 所有依赖 `output_dir`、`cache_dir`、`artifacts_dir` 等原有字段的业务服务测试 MUST 继续通过
- **AND** MUST NOT 因本 change 修改了服务初始化逻辑而失败

#### Scenario: 完成本 change 不代表数据已隔离

- **WHEN** 本 change 的所有任务完成
- **THEN** change 说明和测试名称 MUST 明确：此阶段仅提供目录布局和路径解析基础设施
- **AND** MUST NOT 宣称任何业务数据已经按用户隔离

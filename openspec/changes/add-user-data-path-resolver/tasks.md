## 1. 目录布局与类型定义测试

- [x] 1.1 新增 `UserScope` 构造测试，覆盖 `UserId(value=0)`（default 用户映射到 `u_0`）、正整数（如 `value=3` 映射到 `u_3`）和 signed 64-bit 上限。
- [x] 1.2 断言 `scope.root()`、`courses_dir()`、`artifacts_dir()`、`cache_dir()`、`system_b_dir()` 与预期绝对路径完全一致。
- [x] 1.3 断言两个不同用户的 scope 的所有访问器路径互不相同，且互不包含对方。
- [x] 1.4 断言 `UserScope` 构造后不可变，多次调用同一访问器返回相同路径。
- [x] 1.5 断言 `resolve_user_scope` 在运行时拒绝裸 `int` 等非 `UserContext` 输入，`UserScope` 构造器在运行时拒绝裸 `int` 等非 `UserId` 输入。
- [x] 1.6 断言 `resolve_user_scope` 和 `UserScope` 构造器拒绝相对 `user_data_dir`，不会返回相对的用户目录路径。
- [x] 1.7 新增配置测试，确认 `user_data_dir` 默认为 `Path("user_data")` 并能通过环境变量 `SCO_USER_DATA_DIR` 覆盖；该配置默认值保持相对路径，由后续接入层负责解析。

## 2. 路径安全测试

- [x] 2.1 新增 `resolve_within` 正常路径测试，覆盖多层合法相对路径，断言返回值在指定用户的具体 target 目录内。
- [x] 2.2 新增 `..` 穿越测试：传入 `../../u_0/artifacts/secret`，断言抛出专用异常，不返回任何路径。
- [x] 2.3 新增绝对路径输入测试：传入 `/etc/passwd` 或 `/home/...`，断言抛出专用异常。
- [x] 2.4 新增跨用户符号链接测试：在 `u_1/artifacts/` 下创建指向 `u_0/artifacts/` 的符号链接，通过 `scope_for_u1.resolve_within(ScopeDir.ARTIFACTS, "evil_link/secret")` 调用，断言抛出异常，不因落点仍在 `user_data/` 下而误判合法。
- [x] 2.5 新增跨子目录穿越测试：以 `ScopeDir.CACHE` 为 target 传入 `../artifacts/secret`，断言落点逃出 `cache/` 并抛出专用异常。
- [x] 2.6 断言 `ScopeDir` 只暴露 `COURSES`、`ARTIFACTS`、`CACHE`、`SYSTEM_B` 四个成员，不含 `ROOT`，`resolve_within` 不提供以用户根为基准的解析入口。
- [x] 2.7 新增祖先目录为符号链接的合法路径测试，断言基准根与落点两端均经 `.resolve()` 后不会误判越界。
- [x] 2.8 新增空路径测试：传入 `""` 和 `"."`，断言 `resolve_within` 抛出专用异常，不返回 target 目录自身。
- [x] 2.9 新增无副作用测试：调用访问器和 `resolve_within` 后，断言磁盘上未创建任何目录或文件，尤其未创建 `user_data/u_0/`。

## 3. 路径解析器实现

- [x] 3.1 新增用户数据路径解析模块，定义冻结的 `UserScope` 值对象，包含 `root()`、`courses_dir()`、`artifacts_dir()`、`cache_dir()`、`system_b_dir()` 和 `resolve_within(target, relative)`，补充必要中文 docstring。
- [x] 3.2 定义 `ScopeDir` 枚举，只含 `COURSES`、`ARTIFACTS`、`CACHE`、`SYSTEM_B` 四个成员，分别映射到对应访问器；MUST NOT 定义 `ROOT`。
- [x] 3.3 实现 `resolve_within`：内部根据 `ScopeDir` 获取 base，对 base 和落点分别执行非严格 `.resolve()`，使用 realpath 的 `is_relative_to` 检查边界；拒绝越界、绝对路径、空路径和等价于 base 的输入，失败时抛出 `UserPathEscapeError`（或等价专用异常）。
- [x] 3.4 实现 `resolve_user_scope(user: UserContext, user_data_dir: Path) -> UserScope`；不提供裸 `int` 或 `UserId` 重载，并在运行时拒绝非 `UserContext` 输入。
- [x] 3.5 在 `UserScope` 构造时校验 `user_id` 为 `UserId`、`user_data_dir` 为绝对路径；错误输入立即抛出明确异常，不猜测项目根或相对路径基准。
- [x] 3.6 确保 `UserScope` 访问器、`resolve_user_scope` 和 `resolve_within` 都只做路径计算，不创建目录、不写文件、不产生磁盘副作用。
- [x] 3.7 新增 `user_data_dir: Path = Path("user_data")` 配置字段和 `SCO_USER_DATA_DIR` 环境变量支持，与现有 `output_dir`、`cache_dir` 字段并列。

## 4. 边界约束

- [x] 4.1 不修改 `create_webapp`、`ViewerService.__init__`、`LearnerProfileService` 的初始化逻辑，不在这些服务中调用任何 `UserScope` 访问器。
- [x] 4.2 不修改 `load_project_course_registry`、`resolve_course_dir_inputs` 或任何路由 handler 的路径逻辑。
- [x] 4.3 不移除或改变 `output_dir`、`cache_dir` 现有配置字段的行为。
- [x] 4.4 不迁移旧单用户数据；不在 `user_data/u_0/` 下创建或写入任何文件。
- [x] 4.5 在 change 说明和测试名称中明确：本阶段只提供目录布局定义和路径解析基础设施，完成后仍未实现用户数据隔离。

## 5. 验证

- [x] 5.1 运行新增目录布局、`UserScope` 构造、错误类型、绝对路径、`resolve_within` 和配置字段测试。
- [x] 5.2 运行现有 webapp API 测试，确认所有依赖原有 `output_dir`、`cache_dir` 的路径逻辑未受影响。
- [x] 5.3 运行 `openspec validate add-user-data-path-resolver --strict`。
- [x] 5.4 确认本 change 未新增或重命名任何 LLM operation_name。

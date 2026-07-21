## 1. 目录布局与类型定义测试

- [ ] 1.1 新增 `UserScope` 构造测试，覆盖 `UserId(value=0)`（default 用户映射到 `u_0`）、正整数（如 `value=3` 映射到 `u_3`）和 signed 64-bit 上限。
- [ ] 1.2 断言 `scope.root()`、`courses_dir()`、`artifacts_dir()`、`cache_dir()`、`system_b_dir()` 与预期路径完全一致。
- [ ] 1.3 断言两个不同用户的 scope 的所有访问器路径互不相同，且互不包含对方。
- [ ] 1.4 断言 `UserScope` 构造后是不可变对象，多次调用同一访问器返回相同路径。
- [ ] 1.5 新增配置测试，确认 `user_data_dir` 默认为 `Path("user_data")` 并能通过环境变量 `SCO_USER_DATA_DIR` 覆盖。

## 2. 路径安全测试

- [ ] 2.1 新增 `resolve_within` 正常路径测试，覆盖多层合法相对路径，断言返回值在用户根内。
- [ ] 2.2 新增 `..` 穿越测试：传入 `../../u_0/artifacts/secret`，断言抛出专用异常，不返回任何路径。
- [ ] 2.3 新增绝对路径输入测试：传入 `/etc/passwd` 或 `/home/...`，断言抛出专用异常。
- [ ] 2.4 新增跨用户符号链接测试：在 `u_1/artifacts/` 下创建指向 `u_0/artifacts/` 的符号链接，通过 `scope_for_u1.resolve_within(ScopeDir.ARTIFACTS, "evil_link/secret")` 调用，断言抛出异常，不因落点仍在 `user_data/` 下而误判合法。
- [ ] 2.9 新增跨子目录穿越测试：以 `ScopeDir.CACHE` 为 target 传入 `../artifacts/secret`，断言 `.resolve()` 后落点逃出 `cache/`、抛出专用异常，验证以具体子目录（而非 `root()`）为基准能拒绝跨子目录跳转。
- [ ] 2.10 断言 `ScopeDir` 只暴露 `COURSES`、`ARTIFACTS`、`CACHE`、`SYSTEM_B` 四个成员，不含 `ROOT`；`resolve_within` 不提供以用户根为基准的解析入口。
- [ ] 2.5 断言所有路径安全测试使用 per-user 根（`user_data/u_1/`）而不是共享父目录（`user_data/`）做 `is_relative_to` 判断。
- [ ] 2.6 新增祖先目录为符号链接的合法路径测试：把 `user_data_dir` 放在祖先为符号链接的路径下（如系统临时目录经 `/tmp -> /private/tmp` 的平台），断言合法相对路径仍解析成功，验证基准根与落点两端都已 `.resolve()`，不会误判越界。
- [ ] 2.7 新增空路径测试：传入 `""` 和 `"."`，断言 `resolve_within` 抛出专用异常，不返回用户根自身。
- [ ] 2.8 新增无副作用测试：调用访问器和 `resolve_within` 后，断言磁盘上未创建任何目录或文件（尤其 `user_data/u_0/`）。
- [ ] 2.9 断言 `ScopeDir` 不含 `ROOT` 成员，`resolve_within` 无法以用户根为基准解析；验证一个从 `cache/` 试图跨到 `artifacts/` 的相对路径（如 `../artifacts/secret`）在以 `ScopeDir.CACHE` 为 target 时被拒绝。

## 3. 路径解析器实现

- [ ] 3.1 新增用户数据路径解析模块，定义 `UserScope` 值对象，包含 `root()`、`courses_dir()`、`artifacts_dir()`、`cache_dir()`、`system_b_dir()` 和 `resolve_within(target, relative)` 方法，补充必要中文 docstring。
- [ ] 3.2 定义 `ScopeDir` 枚举，只含 `COURSES`、`ARTIFACTS`、`CACHE`、`SYSTEM_B` 四个成员，分别映射到对应访问器；MUST NOT 定义 `ROOT` 成员。
- [ ] 3.3 实现 `resolve_within(target, relative)`：`target` 为 `ScopeDir` 枚举成员，方法内部据此调用对应访问器得到 base，`relative` 为外部来源的不可信相对路径。对落点 `base / relative` 和 `base` 分别调用 `.resolve()`（`strict=False`，跟随已存在的符号链接，不得用 `os.path.normpath` 等纯词法方法替代），用两端的 realpath 做 `is_relative_to(base realpath)` 检查；通过时返回落点绝对路径，不通过时抛出 `UserPathEscapeError`（或等价专用异常）。禁止只解析落点一侧而用未解析的 `base` 做比较，也禁止接受调用方直接传入的任意 `Path` 作为 base。`relative` 为空字符串 `""` 或 `"."` 时 MUST 抛异常拒绝。resolver 只做路径计算，MUST NOT 创建目录或写文件。
- [ ] 3.4 实现 `resolve_user_scope(user: UserContext, user_data_dir: Path) -> UserScope`，将 `UserId.value` 映射到 `u_{value}` 目录名；契约要求传入的 `user_data_dir` 为已解析的绝对路径，本 change 不负责把相对默认值 join 到项目根。契约要求传入的 `user_data_dir` 为绝对路径；把默认相对值解析为 `项目根 / user_data` 是接入子 change 在 `create_webapp` 中的职责，不在本 change。
- [ ] 3.5 新增 `user_data_dir: Path = Path("user_data")` 配置字段和对应的 `SCO_USER_DATA_DIR` 环境变量支持，与现有 `output_dir`、`cache_dir` 字段并列。
- [ ] 3.6 确保 `UserScope` 为冻结值对象，不保存任何随请求变化的状态。
- [ ] 3.7 确保 `resolve_user_scope` 和 `UserScope` 不接受裸 `int` 作为用户身份。
- [ ] 3.8 `resolve_within` 对 `relative` 为空串 `""` 或 `"."` 等等价于 base 自身的输入抛出专用异常，不返回 base。
- [ ] 3.9 确保 `UserScope` 访问器与 `resolve_within` 均为纯路径计算，不创建目录、不写文件、不产生任何磁盘副作用。
- [ ] 3.10 `resolve_user_scope` 契约要求传入的 `user_data_dir` 为绝对路径；把相对默认值解析为项目根下绝对路径的工作留给接入子 change 在 `create_webapp` 完成，本 change 不做该解析、不改 `create_webapp`。

## 4. 边界约束

- [ ] 4.1 不修改 `create_webapp`、`ViewerService.__init__`、`LearnerProfileService` 的初始化逻辑，不在这些服务中调用任何 `UserScope` 访问器。
- [ ] 4.2 不修改 `load_project_course_registry`、`resolve_course_dir_inputs` 或任何路由 handler 的路径逻辑。
- [ ] 4.3 不移除或改变 `output_dir`、`cache_dir` 现有配置字段的行为。
- [ ] 4.4 不迁移旧单用户数据；不在 `user_data/u_0/` 下创建或写入任何文件。
- [ ] 4.5 在 change 说明和测试名称中明确：本阶段只提供目录布局定义和路径解析基础设施，完成后仍未实现用户数据隔离。

## 5. 验证

- [ ] 5.1 运行新增目录布局、`UserScope` 构造、`resolve_within` 和配置字段测试。
- [ ] 5.2 运行现有 webapp API 测试，确认所有依赖原有 `output_dir`、`cache_dir` 的路径逻辑未受影响。
- [ ] 5.3 运行 `openspec validate add-user-data-path-resolver --strict`。
- [ ] 5.4 确认本 change 未新增或重命名任何 LLM operation_name。

## Why

多用户系统的第二步是为每个用户建立独立的物理存储根，并提供带路径安全保证的逻辑路径解析入口。没有这层基础，后续对课程内容、材料读取、System B 存储、生成产物和缓存的用户隔离，只能各自在服务内部拼接用户目录，容易形成不一致的目录结构和重复的路径安全检查。

本 change 只交付用户目录布局定义、`UserScope` 名义类型和带边界校验的路径解析器，不接入任何业务服务的数据读写链路。

## What Changes

- 定义用户数据目录布局：`user_data/u_{id}/courses`、`user_data/u_{id}/artifacts`、`user_data/u_{id}/cache`；`u_0` 对应 `UserId(value=0)` 即 default 用户。
- `system_b` 数据目录定义为 `artifacts/system_b/`，在每个用户的 `artifacts` 目录下。
- 课程注册表跟随课程内容归入用户范围，位于用户的 `courses/` 目录下，不再是项目级共享资源。
- 新增 `UserScope` 名义类型，提供 `courses_dir()`、`artifacts_dir()`、`cache_dir()`、`system_b_dir()` 等带类型的目录访问器，以及 `resolve_within(target, relative)` 安全路径组合方法；`target` 为 `ScopeDir` 枚举成员（`COURSES`/`ARTIFACTS`/`CACHE`/`SYSTEM_B`，无 `ROOT`），由方法内部映射到对应访问器，调用方不得直接传入任意 `Path`。
- 新增 `resolve_user_scope(user: UserContext, user_data_dir: Path) -> UserScope`，将用户身份映射到对应的用户目录根。
- 新增 `user_data_dir` 配置字段，默认指向项目根下的 `user_data/`。
- `resolve_within` 对任意来源的相对路径执行 `.resolve()` 后，针对 `target` 映射出的具体子目录（而非共享的 `user_data/`，也不是用户根 `root()`）做 `is_relative_to` 边界检查；拒绝 `..` 穿越、绝对路径注入和相对路径经过的跨用户符号链接。本 change 不处理用户根或 target 基准目录自身被替换为符号链接的情况，该项后续单独调整。
- 明确本阶段不接入任何业务服务，不修改 `create_webapp`、`ViewerService`、`LearnerProfileService` 或课程注册表加载逻辑；接入工作由后续子 change 完成。

## Capabilities

### New Capabilities

- `user-data-path-resolver`：定义用户数据目录布局、`UserScope` 类型、路径解析器接口和路径安全契约。

### Modified Capabilities

无。

## Impact

- 后端新增用户目录布局规范和 `UserScope` 类型，供后续子 change 统一接入，不直接修改任何现有业务服务或路由。
- 后续依赖用户物理路径的子 change（课程内容、材料读取、System B、生成产物、缓存）必须通过 `UserScope` 的访问器和 `resolve_within` 方法获取路径，不得自行拼接用户目录。
- 本 change 不修改现有 `output_dir` / `cache_dir` 配置字段的行为；这些字段由后续接入子 change 逐步替换。
- 本 change 不迁移旧单用户数据；旧数据迁移由 `migrate-default-user-data` 完成。
- 完成本 change 不代表任何业务数据已经按用户隔离。

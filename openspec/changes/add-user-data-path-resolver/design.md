## Context

第一子 change `add-request-user-context` 已让用户数据 API 通过统一入口获得请求级 `UserContext`，但服务仍然读写单用户全局目录（`artifacts/`、`.cache/`、`courses/`）。本 change 在物理层建立 per-user 目录布局，并提供带路径安全保证的逻辑解析器，让后续子 change 有稳定的目录根和类型化入口可以依赖。

## Goals / Non-Goals

**Goals:**

- 定义用户数据目录布局，明确每个用户的存储根结构。
- 定义 `UserScope` 名义类型，提供带类型的目录访问器。
- 提供 `resolve_within` 安全路径组合方法，覆盖 `..` 穿越和相对路径经过的跨用户符号链接。
- 新增 `user_data_dir` 配置字段。
- 明确课程注册表归入每个用户的 `courses/` 目录。

**Non-Goals:**

- 不接入任何业务服务（`ViewerService`、`LearnerProfileService`、课程注册表加载等）。
- 不修改现有 `output_dir` / `cache_dir` 配置字段的现有行为。
- 不迁移旧单用户数据；迁移由 `migrate-default-user-data` 完成。
- 不定义用户注册、认证或鉴权逻辑。
- 不修改任何路由或 FastAPI dependency。

## Decisions

### 1. 用户数据目录布局

每个用户的数据根为 `user_data/u_{id.value}/`。该根下有三个顶层子目录：

| 子目录 | 用途 |
| --- | --- |
| `courses/` | 课程源文件和课程注册表 |
| `artifacts/` | 生成产物和 System B 数据 |
| `cache/` | 用户输入或用户材料派生的缓存 |

`cache/` 的归属规则：所有缓存默认 per-user，无例外。内容寻址缓存（`llm_calls`、`image_generation` 等）同样落入用户的 `cache/`，不设全局共享目录。当前每个用户维护独立课程内容，跨用户的 LLM prompt 碰撞率接近零，全局共享缓存的命中收益可以忽略；简化架构优先，避免因缓存分类未盘点清楚而引入隐性共享。若将来用户量显著增大且课程内容高度重叠，可另立子 change 将特定内容寻址缓存移至用户目录外全局共享，届时作为显式例外处理。本 change 不接入任何缓存路径。

`user_data/` 是所有用户数据的共享父目录，由 `user_data_dir` 配置字段指定，默认为项目根下的 `user_data/`。

`system_b` 数据目录位于每个用户的 `artifacts/system_b/` 下，与现有 `artifacts/system_b/` 的内部组织方式保持一致。

### 2. default 用户映射到 `u_0`

`UserId(value=0)` 对应目录名 `u_0`。目录名规则为 `u_{id.value}`，不填充零位、不做其他格式变换。

`u_0` 即为旧单用户全局数据迁移后的落点，`migrate-default-user-data` 负责将 `courses/`、`artifacts/` 迁移到 `user_data/u_0/courses/`、`user_data/u_0/artifacts/`。

### 3. 课程注册表跟随课程归入用户范围

`course_registry.json` 及所有课程源文件归入用户的 `courses/` 目录，每个用户独立维护自己的注册表和课程内容。`scope-course-content-by-user` 负责将注册表和课程加载逻辑从项目根切换到用户的 `courses_dir()`；本 change 只定义 `UserScope.courses_dir()` 访问器，不修改注册表加载代码。

### 4. `UserScope` 名义类型

`UserScope` 是一个冻结的值对象，构造时接受 `UserId` 和 `user_data_dir: Path`，派生出该用户的存储根，并暴露以下访问器：

- `root() -> Path`：`user_data_dir / f"u_{user_id.value}"`
- `courses_dir() -> Path`：`root / "courses"`
- `artifacts_dir() -> Path`：`root / "artifacts"`
- `cache_dir() -> Path`：`root / "cache"`
- `system_b_dir() -> Path`：从 `artifacts_dir()` 派生，即 `artifacts_dir() / "system_b"`，MUST NOT 自行重拼 `root / "artifacts" / "system_b"`。这样 `"artifacts"` 目录名只出现一处，改名时不会与 `artifacts_dir()` 脱钩，`system_b` 也始终保证落在 artifacts 之内。

下游代码必须通过这些访问器获取目录，不得自行拼接 `user_data_dir / f"u_{...}"` 或 `root / "..."` 字符串。

`UserScope` 构造时 MUST 在运行时校验 `user_id` 确实是 `UserId`，并校验 `user_data_dir` 已经是绝对路径。传入裸 `int`、相对路径或其他不符合契约的值时 MUST 立即抛出明确异常，不能等到后续访问器读取 `.value` 或业务代码打开文件时才失败。这样无论调用方通过 `resolve_user_scope` 还是直接构造 `UserScope`，都满足同一组不变量。

### 5. 路径安全：对 per-user 根做边界检查

`UserScope.resolve_within(target, relative)` 是供下游传入任意来源相对路径时使用的安全组合方法。第一个参数 `target` 是 `ScopeDir` 枚举成员，而非裸 `Path`；`ScopeDir` 只含 `COURSES`、`ARTIFACTS`、`CACHE`、`SYSTEM_B` 四个成员，`resolve_within` 内部据此调用对应访问器（`courses_dir()`、`artifacts_dir()`、`cache_dir()`、`system_b_dir()`）得到 base。`relative` 为来自外部来源的不可信相对路径。

之所以用枚举而不接受调用方直接传 `Path`：`base` 决定了边界画在哪，全部安全性都押在它上。若签名是裸 `Path`，调用方一旦传错基准（传了别的用户的目录、传了任意外部路径，或传了过宽的 `root()`），边界就围着错误的根来画，检查静默失效而代码不报错。枚举把"允许的基准"收敛到内部已知的四个子目录，调用方在类型层面就没有机会传错。

`ScopeDir` 故意不含 `ROOT`：以用户根为基准会放宽边界，让 `cache/` 下的不可信输入得以经 `.resolve()` 跨到 `artifacts/`，等于绕过了子目录粒度的隔离。不可信相对路径必须在某个具体子目录内解析。可信代码若需要用户根路径，直接调用 `root()` 访问器，不经过 `resolve_within`。

确定 base 后，其契约为：

1. 将 `base / relative` 调用 `.resolve()`，跟随所有符号链接，消除 `..` 和多余分隔符，得到落点的 realpath。此处 MUST 使用 `strict=False`（Python 默认）：目标文件通常尚不存在（如待写入的 `secret.json`），`strict=True` 会直接抛 `FileNotFoundError`。同时该步 MUST 真正跟随已存在的中间符号链接——不得用 `os.path.normpath` 或 pathlib 纯词法拼接替代，那些方法只做字符串层面的 `..` 折叠、不展开符号链接，会让步骤 3 的边界检查失效。
2. 同样对 `base` 调用 `.resolve()`，得到 base realpath；边界比较的两端 MUST 都是已解析路径。
3. 使用落点 realpath 的 `is_relative_to(解析后的 base)` 判断落点是否在 `base` 目录内。
4. 落点在 `base` 内则返回绝对路径；否则抛出专用异常。

边界比较的两端必须同为 realpath。若只解析落点而 `base` 保持未解析，一旦 `user_data_dir` 是相对路径，或其任一祖先目录本身是符号链接（如 macOS 的 `/tmp -> /private/tmp`、pytest 临时目录、容器 bind mount），`.resolve()` 会展开落点一侧的软链接，而未解析的 `base` 仍是原始形式，`is_relative_to` 这个纯前缀比较就会对不上，把**合法**路径误判为越界并全部拒绝。因此 `base` 也必须先 `.resolve()`。

边界检查的基准是 `target` 映射出的访问器输出（realpath），而不是 `root()` 或共享的 `user_data/` 父目录。以具体子目录为基准比以 `root()` 为基准更严格：

- `..` 穿越（`../../u_0/...`、`../courses/...`）被拒绝，因为 `.resolve()` 后落点逃出了 `base`。
- 跨子目录或跨用户的符号链接被拒绝：链接本身在 `base` 下，但 `.resolve()` 跟随后落点在 `base` 外，同样不满足 `is_relative_to(解析后的 base)`。

若对共享父目录 `user_data/` 做检查，则上述穿越均会被误判为合法。

**为什么第一参数是 `ScopeDir` 枚举而非裸 `Path`**：早期设计让调用方直接传 `base: Path`，约定"只能传本 scope 访问器的输出"。但这个约定无法在代码层面执行——`base` 是普通 `Path`，调用方传 `Path("/etc")`、传别的用户的目录、或传 `root()` 都能跑通，而边界就画在传进来的那个 `base` 上，传错即失效，且不会报错。改为 `ScopeDir` 枚举后，base 由 `resolve_within` 内部根据枚举成员调对应访问器得到，调用方没有机会传入任意路径，约束进入类型系统。

`ScopeDir` **有意不含 `ROOT`**。若允许以 `root()` 为基准，`cache/` 下的不可信输入就能通过合法解析跨到 `artifacts/`（落点仍在 `root()` 内，边界检查通过），子目录级隔离形同虚设。不可信相对路径必须绑定到某个具体子目录解析。可信代码若需要用户根路径，直接调 `root()` 访问器即可，不经过 `resolve_within`。

**威胁来源**：`resolve_within` 的主要防护对象是来自外部的不可信输入——`/api/assets?path=` 等 query param 和注册表字段（如 `artifact_path`、`system_b_path`）。这类外部输入是实际存在的攻击面，`..` 穿越和绝对路径注入是最直接的风险。跨用户符号链接（攻击者在 `u_1/` 下植入指向 `u_0/` 的软链接）是次要受益场景：当前代码库中没有用户可控的写入入口可植入符号链接；但 `resolve_within` 通过跟随符号链接的 `.resolve()` 同样覆盖了这一路径，代价几乎为零。

**TOCTOU 边界**：`resolve_within` 在**解析时**校验路径安全，不在 open/write 时校验。若将来引入用户上传或解压功能，接入该功能的子 change MUST 在实际打开文件时以 `O_NOFOLLOW` 或二次路径验证作为补充，不得将 `resolve_within` 当作完整的 open-time 防线。

**基准目录符号链接边界**：本 change 防护的是 `relative` 解析过程中经过的符号链接；若用户根或 `ScopeDir` 对应的 target 基准目录自身已被替换为指向其他用户的符号链接，当前“双端 realpath 后以 base 为边界”的算法会把该落点视为基准目录内部。本阶段没有允许用户替换这些受信任目录的写入入口，因此不扩展算法处理这一威胁；后续若开放相关文件系统能力，应以独立 change 校验名义用户根和 target 基准目录本身未被重定向。

目录访问器 (`courses_dir()` 等) 返回的是由 resolver 内部构造的受信任路径，不需要经过 `resolve_within`；`resolve_within` 只用于从外部来源（注册表字段、请求参数、相对路径字符串）获取的路径。

空字符串 `""` 和 `"."` 传入 `relative` 时，落点等于 `base` 自身，通常意味着调用方传了空路径的 bug，`resolve_within` MUST 直接抛异常拒绝，不返回 `base` 自身。若调用方需要 `base` 目录路径，应直接使用对应访问器。

`resolve_within` 和所有访问器 MUST 只做路径计算，MUST NOT 创建目录或写入文件。目录创建交给后续真正读写数据的接入子 change，本 change 的 resolver 是无副作用的纯函数。

### 6. 路由和配置接口

新增 `user_data_dir: Path = Path("user_data")` 配置字段，与现有 `output_dir`、`cache_dir` 并列。该默认值只是一个目录名；把它解析为项目根下的绝对路径（`项目根 / user_data`）由后续接入子 change 在 `create_webapp` 中完成，与现有 `artifacts` 目录（`main.py` 里 `resolved_project_root / "artifacts"`）的处理方式一致。本 change 不承诺也不实现"相对项目根解析"。

`resolve_user_scope` 函数签名为 `resolve_user_scope(user: UserContext, user_data_dir: Path) -> UserScope`，只接受 `UserContext`（从中取出 `user_id`），不接受裸 `int`，也不预先为后台任务增加 `UserId` 重载。该函数 MUST 在运行时拒绝非 `UserContext` 输入。传入的 `user_data_dir` MUST 是已解析的绝对路径；`resolve_user_scope` 和 `UserScope` 构造器都 MUST 在运行时拒绝相对路径。绝对路径由调用方（接入子 change 的 `create_webapp`）负责拼接项目根并 `.resolve()`；resolver 不依赖全局单例，也不猜测项目根在哪。要求绝对路径入参同时从源头消除了决策 5 里"基准根为相对路径导致两端解析不一致"的风险。现有 `output_dir`、`cache_dir` 字段保持不变；接入各子 change 负责在服务初始化时改用 `UserScope` 的访问器替换裸路径。

`resolve_within` 和所有访问器都是纯路径计算，MUST NOT 创建目录、写文件或以任何方式修改文件系统；目录创建由后续读写数据的接入子 change 负责。`resolve_within(target, "")` / `resolve_within(target, ".")` 等"落点等于 base 自身"的输入 MUST 抛异常，不得返回 base 本身——若调用方需要子目录路径，应直接使用对应访问器；空相对路径通常是调用方 bug，早报错更安全。

### 7. 本 change 不接入业务服务

本 change 不修改 `create_webapp`、`ViewerService.__init__`、`LearnerProfileService` 的初始化逻辑，也不修改 `load_project_course_registry` 或任何路由 handler。这些接入工作由后续业务隔离子 change 逐步完成，每个子 change 独立声明已接入和未接入的数据路径。

## Risks / Trade-offs

- [路径安全检查用错基准根] -> `resolve_within(target, relative)` 的 base 由 `ScopeDir` 枚举映射到访问器输出，调用方无法传入任意 `Path` 或以 `root()` 放宽边界，比以 `root()` 或共享父目录 `user_data/` 更严格；spec 和测试明确要求覆盖 `..` 穿越、绝对路径输入和跨用户符号链接 case。
- [调用方传入错误身份类型或相对用户数据根] -> `resolve_user_scope` 和 `UserScope` 构造器执行运行时校验，测试覆盖裸 `int`、非 `UserContext` 和相对 `user_data_dir`，不依赖项目当前未配置的静态类型检查器。
- [课程内容重复（共享课程场景）] -> 当前阶段课程为用户私有内容，per-user 注册表是正确模型；若未来需要共享课程库，另立子 change 处理，不影响现有布局。
- [旧数据迁移与新布局不对齐] -> 迁移子 change 按本 change 定义的 `u_0` 布局执行整棵目录平移，无需额外转换逻辑。
- [内容寻址缓存跨用户命中率损失] -> 有意接受：当前每用户独立课程内容，跨用户 prompt 碰撞率接近零，全局共享收益可忽略；全部 per-user 简化架构，消除因缓存分类未盘点导致的隐性共享风险。若未来用户量增大且课程内容高度重叠，另立子 change 将特定缓存移出用户目录。

## Open Questions

- `cache/` 下各子目录的具体落点由 `scope-user-cache-by-user` 接入时确定。本 change 确立的原则是：所有缓存默认 per-user，无全局共享例外；`scope-user-cache-by-user` 按此原则逐一接入，不得自行引入全局共享目录。

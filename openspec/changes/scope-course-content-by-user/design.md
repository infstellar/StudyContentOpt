## Context

`add-request-user-context` 已提供开发环境请求身份，`add-user-data-path-resolver` 已定义 `UserScope.courses_dir()` 和安全相对路径解析，但现有课程链路仍绕过两者：

- `courses/download_course_materials.sh` 直接请求上游 manifest，并写入项目级 `courses/<course_id>/<sub_id>/`。
- `course_inputs.py` 和 `course_registry.py` 从项目根推导 `courses/`，无法区分请求用户。
- `run_course_in_tmux.sh` 会直接读取和补写项目级 `course_registry.json`。
- `ArtifactMaterialService` 在 FastAPI 启动时加载一份全局注册表，并将其保存在共享服务实例中。

当前下载实现还存在一致性缺口：它在确认课次资料完整前替换既有目录；某个课次失败时会跳过该课次并继续覆盖本地 manifest；registry 写入也没有并发保护。把同一逻辑直接搬入 HTTP handler 会把这些问题放大为并发请求下的数据损坏风险。

本 change 是多用户总 change 的第三步，只建立用户级课程源数据边界。后续 viewer、System B、缓存和生成子 change 才会把各自服务切换到这里提供的用户级课程来源。

## Goals / Non-Goals

**Goals:**

- 让课程同步和课程元数据查询只能通过 StudyContentOpt `/api` 发起。
- 让每次请求从 `UserContext` 构造 `UserScope`，并只访问该用户的 `courses_dir()`。
- 提供不保存可变当前用户状态的课程内容服务，供当前路由和后续生成流程复用。
- 以稳定 `sub_id` 作为规范课次身份，并把排序序号降为展示字段。
- 让课次目录、课程 manifest 和课程注册表在失败与并发情况下保持一致。
- 把上游地址、下载来源、重试和超时保持为服务端配置，不允许业务客户端控制服务端网络或文件系统位置。
- 保留既有注册表 schema 和默认 artifact/System B 相对路径约定，但不在本 change 中访问对应目录。

**Non-Goals:**

- 不让 viewer 读取用户级 artifacts；该工作属于 `scope-viewer-artifacts-by-user`。
- 不隔离资源、缓存、System B 或生成产物，也不发起真实用户图运行。
- 不迁移项目级 `courses/` 到 `u_0`；该工作属于 `migrate-default-user-data`。
- 不增加课程删除、课次删除、垃圾回收或自动清理上游已移除课次的能力。
- 不增加后台 job、任务队列、轮询状态或断点续传；当前开发环境采用同步 HTTP 请求。
- 不提供原始 `course_registry.json`、manifest、字幕或 PDF 的通用下载 API；本 change 的读取 API只返回逻辑元数据，源文件只由服务端在用户作用域内解析。
- 不在本 change 中把 `study-content-opt run`、`run_course_in_tmux.sh` 的生成执行命令或独立 LangGraph/Studio 入口改成 HTTP；这些入口由 `scope-generation-output-by-user` 最终收口。本 change 仍会删除 `run_course_in_tmux.sh` 自己承担的 registry/manifest 解析和写入职责。
- 不新增 LLM operation，也不修改 `config/llm_route_chains.yaml` 或 `config/llm_route_chains.example.yaml`。

## Decisions

### 1. 使用窄化的同步课程 API

新增以下业务接口：

- `POST /api/courses/{course_id}/sync`：同步当前用户的一门课程。请求体必须为空对象，不能携带上游地址、下载 URL 或任何路径字段。
- `GET /api/courses`：列出当前用户已登记的课程及摘要。
- `GET /api/courses/{course_id}/lessons`：列出当前用户该课程的规范课次身份、展示顺序、标题、同步状态和源文件类型。
- `GET /api/courses/{course_id}/lessons/{lesson_id}`：读取单个课次的逻辑元数据。

同步接口先采用同步响应：完成后返回 `completed`、`partial` 或 `unchanged`；所有新课次失败时返回非 2xx 的 `failed`，四种结果都分别列出成功、失败和保留旧版本的课次。当前只面向本地开发，增加 job 表、后台 worker 和状态轮询会显著扩大状态管理面；如果后续出现反向代理超时或需要多人共享 worker，再单独提出异步任务 change。

读取接口不返回 `Path`、绝对路径、注册表中的 `artifact_path`/`system_b_path`、上游 `download_url` 或完整原始 manifest。后续生成 handler 可以在同一服务进程内调用课程内容服务解析源文件，但客户端仍只提交逻辑标识。

备选方案是把原始注册表和源文件直接作为 HTTP 资源暴露。该方案泄漏内部布局、把注册表 schema 变成公共 API，并增加大文件传输面；当前没有客户端需求，因此不采用。

### 2. 课程内容服务保持无用户状态

新增课程内容服务负责上游同步、registry/manifest 读写和课程查询。共享服务实例只保存不可变配置与上游客户端，不保存 `current_user_id`、`UserScope` 或当前课程目录。每个公开方法都显式接收 handler 从 `UserContext` 构造的 `UserScope`。

所有课程源数据路径从 `user_scope.courses_dir()` 开始，并使用 `UserScope.resolve_within(ScopeDir.COURSES, relative)` 校验课程 manifest、课次目录和源文件名。Registry 中的 `artifact_path` 和 `system_b_path` 只复用既有 schema 的安全相对路径语法校验；本 change 不把它们解析到 `courses_dir()`，也不提前检查 ARTIFACTS/SYSTEM_B 根内的 realpath 或符号链接。两个用户即使使用相同 `course_id` 和 `sub_id`，也会得到不同的物理课程目录和注册表。

保留现有 `CourseRegistry.load()` 和 `load_project_course_registry()` 的严格语义，避免改变尚未迁移的项目级调用方。课程内容服务新增用户级 registry 加载入口：文件不存在或内容为 `{"categories": {}}` 时返回 `CourseRegistry.empty()` 或等价空对象；非法 JSON、根节点错误或不合法的非空 category/material 仍返回明确数据错误，不得伪装成空状态或在同步时静默覆盖。首次成功同步按既有非空 schema 创建或更新 registry。服务不得因为某个新用户尚未同步课程而让 FastAPI 启动失败。

现有 `load_project_course_registry()` 和依赖项目级 registry 的下游调用暂时保留，供尚未实施的后续子 change 迁移；它们不属于本 change 新增 API 的实现路径。这样可以按总 change 规定的顺序逐个改造，而不要求第三步同时修改 viewer、System B 和生成。

### 3. `sub_id` 是唯一规范课次身份

上游 manifest 的稳定 `sub_id` 直接作为 API 和本地目录中的 `lesson_id`：

```text
material_key = courses_<course_id>_<sub_id>
course dir  = <user courses>/<course_id>/<sub_id>/
```

本地 manifest 的 `order` 只表示当前成功同步集合中的展示顺序。API 不把 `order` 解释为 `lesson_id`，避免重同步后序号变化指向另一课次。兼容旧序号的生成输入暂时保留在旧生成链路，最终处理方式由 `scope-generation-output-by-user` 决定；新课程 API 始终返回规范 `lesson_id`。

`course_id` 和 `lesson_id` 继续限制为纯数字逻辑标识。上游返回空值、重复 `sub_id` 或非法标识时，整份上游 manifest 校验失败，且不得写入用户目录。

### 4. 同步由服务端配置上游边界

StudyContentOpt 服务配置保存上游课程资料 API base URL、连接/读取超时、单文件重试次数和允许的下载 origin。默认只允许与上游 API base URL 相同的 origin；确需独立对象存储时，由维护者显式增加允许 origin。

业务请求和 `X-User-Id` 之外的客户端参数不能覆盖这些配置。上游 manifest 中的绝对下载 URL、相对 URL和重定向目标都必须解析后检查 origin；越界 URL 在读取响应体前失败。这样既保留上游使用预签名或独立对象存储的能力，也不会把课程同步 API 变成客户端可控的 SSRF 入口。

每个成功课次必须得到恰好一个字幕文本和一个 PDF 课件，并在提交前完成文件名清理、类型检查、可用 checksum 校验和本地实际 SHA-256 记录。一个课次缺少或重复必要源文件时，该课次同步失败。

### 5. 同步操作、共享 registry 和查询使用分层锁

系统使用三种职责不同的锁：

- `(UserScope, course_id)` 同步操作锁：覆盖完整同步请求，同一用户同一课程的第二个请求立即返回 409。
- `UserScope` registry 读写锁：保护该用户共享 `course_registry.json` 的 read-merge-write；同一用户不同课程可以并行下载，但 registry 提交必须串行。
- `(UserScope, course_id)` 课程数据读写锁：保护课程快照和 manifest 的发布；查询持有共享锁，提交持有独占锁。

所有需要多把数据锁的操作都先获取用户 registry 锁，再获取课程数据锁，禁止反向获取。课程查询使用相同顺序的共享锁，因此不会观察到目录切换窗口；不同用户完全独立，同一用户不同课程只在短暂 registry 提交阶段串行。

上述锁必须具有跨进程语义，不能只依赖单个 FastAPI 进程内的字典或 `asyncio.Lock`。

### 6. 课程同步按完整课程快照提交

同步流程如下：

1. 获取并完整校验上游 manifest；失败时不创建或修改任何用户课程文件。
2. 在用户 registry 共享锁内加载当前登记并做首次冲突预检；已有冲突在下载前失败。
3. 在当前用户课程根内构造完整课程 staging 快照：成功课次使用新下载并校验的文件；失败课次和上游缺项课次复制或链接其上一次已提交版本，并保留旧 manifest 元数据。
4. 下载结束后获取用户 registry 独占锁，再获取课程数据独占锁；重新加载 registry 并预计算最终登记计划。下载期间新出现的 material key、artifact path 或 category 冲突在发布课程快照前失败。
5. 在课程目录之外创建提交日志和 backup；日志只记录事务阶段、staging/backup 位置及旧对象是否存在。发布前完整备份旧 registry；旧 registry 不存在时明确记录原状态为不存在。
6. 把旧课程目录移到 backup，再把完整 staging 快照发布为课程目录；随后通过同目录临时文件和原子替换提交已预检的 registry。课程快照和 registry 都持久化后，才把日志阶段标记为已提交。
7. 标记已提交前任一步骤失败时，根据完整 backup 恢复旧课程目录和旧 registry；标记成功后再清理 backup、staging 和提交日志。registry 不使用提交前后摘要参与恢复。
8. 查询或后续同步发现标记已提交前中断的事务时，先按固定顺序取得 registry 与课程数据独占锁，一律回滚到完整旧版本，再降级或重新获取共享锁读取一致快照；发现已标记提交但尚未清理的日志时，只完成清理并保留新版。
9. 返回成功、失败和保留旧版本的课次结果。

同步允许部分成功，但必须在响应中显式标记 `partial`。如果所有上游课次都下载或校验失败，则同步结果为 `failed` 并返回非 2xx，即使旧版本因保留策略仍然可用；响应必须列出保留的旧课次。如果上游 manifest 本身非法，则直接返回上游/同步错误。任何失败都不得把空 manifest 写成成功结果。

本 change 不隐式删除上游 manifest 已移除的本地课次。自动镜像删除会把上游暂时缺项或权限故障放大为本地数据丢失；未来如确有需要，应通过显式删除或清理 change 定义确认、引用检查和恢复语义。

### 7. Registry 由同步服务维护，但不取得下游存储所有权

用户级 registry 延续现有 schema。对新课程，默认生成：

- `name`：优先使用可信上游课程名，缺失时使用 `course_id`。
- `system_b_path`：`<course_id>`。
- `material_key`：`courses_<course_id>_<sub_id>`。
- `artifact_path`：`<course_id>/<material_key>`。

这些字段只是在既有跨领域索引中登记稳定默认值。本 change 不创建、读取或删除 `artifacts/` 和 `system_b/` 下的任何内容。既有 category 名称、`system_b_path` 和 material 的 `artifact_path` 不被同步覆盖；出现重复 material key、重复 artifact path 或不一致登记时，同步返回冲突，不静默改写。

这样可以避免在第三步重设计 registry schema，同时把真正的 artifact/System B 消费切换留给各自子 change。

### 8. 脚本移除课程数据直读写

`courses/download_course_materials.sh` 改为调用 StudyContentOpt `POST /api/courses/{course_id}/sync`。它可以接收 StudyContentOpt API 地址和 `--user-id`，但 API 地址只决定客户端连接到哪个 StudyContentOpt 服务，不能作为上游课程服务地址传入业务 DTO。

脚本不得解析 registry/manifest、创建用户目录、下载上游文件或补写注册表。其退出码由 HTTP 状态和同步结果决定，并把 partial 与 unchanged 结果明确打印给用户。

`run_course_in_tmux.sh` 在本 change 中删除 `load_registry_candidate`、`write_registry_material`、本地 manifest 序号映射、自动登记提示和对应参数，不再直接维护课程数据。它暂时仍会启动旧的本地生成命令；`study-content-opt run` 内部的课程解析、生成命令本身、`enrich-material` 和 Studio helper 分别由 `scope-generation-output-by-user` 或 `scope-system-b-storage-by-user` 收口。本 change 的验收不得宣称这些生成/System B 链路已经具备多用户隔离。

### 9. 同步提供状态幂等，不引入请求幂等键

首版不接收或要求 `Idempotency-Key`，而是让课程同步本身具有状态幂等性。上游 manifest 校验通过后，服务根据会影响本地课程语义的稳定字段计算同步 fingerprint，例如课程 ID、规范 `sub_id`、标题、文件角色、稳定文件标识和声明 checksum；`generated_at`、预签名 URL 查询参数和其他易变传输字段不得进入 fingerprint。

如果 fingerprint 与已提交 manifest 相同，并且本地记录的实际 SHA-256 与当前文件一致，API 返回 `unchanged`，不下载课程文件、不替换课程快照、不重写 registry。如果上游没有足够稳定的 checksum 或文件标识，服务可以重新下载到 staging；下载后的实际 SHA-256 和语义元数据都与已提交版本相同时，仍返回 `unchanged` 并丢弃 staging，不发布新快照。

如果上游语义或文件内容发生变化，则按正常事务流程返回 `completed` 或 `partial`。无论是否能跳过下载，重复同步都不得重复创建 material、改变既有自定义 registry 字段或产生额外有效课次目录。第一次请求仍在执行时，重复并发请求继续返回 409；第一次已经完成但客户端未收到响应时，后续重试应安全得到 `unchanged` 或基于最新上游状态完成一次新同步。

## Risks / Trade-offs

- [Risk] 同步 HTTP 请求下载大文件时耗时较长，客户端或代理可能超时。→ Mitigation：当前仅面向本地开发，客户端使用明确的长读取超时；需要后台任务时另建 change，不在首版引入任务状态存储。
- [Risk] 课程目录和共享 registry 不能通过一次文件系统调用共同提交。→ Mitigation：发布完整课程快照，使用固定锁顺序、阶段日志以及课程目录和旧 registry 的完整 backup；标记提交前中断时一律回滚旧版本，查询使用同一组共享锁并在读取前完成恢复。
- [Risk] 部分成功会让本地同时包含新旧版本。→ Mitigation：manifest 反映实际可用版本，响应逐课次报告结果；失败课次保留上次成功版本优先于破坏性镜像。
- [Risk] registry 同时包含课程身份和下游相对路径，第三步仍与后续领域存在 schema 耦合。→ Mitigation：保留 schema 和既有值，只负责用户级文件与默认登记；下游目录的读写所有权不转入本 change。
- [Risk] 多进程 FastAPI worker 可能绕过纯内存锁或让不同课程覆盖共享 registry。→ Mitigation：同步操作锁、用户 registry 读写锁和课程数据读写锁都必须具有跨进程语义；同一用户的 registry 合并只能在独占锁内重新加载并提交。
- [Risk] 旧生成入口仍访问项目级 registry，阶段性系统不是完整多用户系统。→ Mitigation：明确标记为未接入范围；总 change 只有在生成、viewer、System B 等后续子 change 全部完成后才可完成。

## Migration Plan

1. 在服务端增加上游课程资料配置、用户级课程内容服务和 API DTO/路由，不读取项目级 `courses/` 作为 fallback。
2. 增加用户级 registry 空状态、课程查询、同步事务和跨进程互斥测试。
3. 将 `courses/download_course_materials.sh` 改为 HTTP 客户端，并删除其本地下载与文件写入实现。
4. 从 `run_course_in_tmux.sh` 删除课程 registry/manifest 解析、补写与相关参数，但暂不改变其生成命令。
5. 保留项目级旧数据不动；在 `migrate-default-user-data` 完成前，`u_0` 也不会自动读取旧 `courses/`，避免隐藏的双路径 fallback。
6. 回滚代码时停止调用新 API即可；已经写入 `user_data_dir/<user_id>/courses/` 的数据保持原样，不自动搬回项目根。

## Open Questions

无。

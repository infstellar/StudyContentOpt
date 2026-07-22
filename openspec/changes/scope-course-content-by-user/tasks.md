## 1. API 与配置契约

- [x] 1.1 定义课程同步请求、`completed`/`partial`/`unchanged`/`failed` 同步结果、课程摘要、课次摘要和课次详情 DTO；同步请求拒绝所有未声明字段，响应不包含服务端路径或上游下载 URL。
- [x] 1.2 在 `AppSettings` 中增加上游课程资料 API base URL、连接/读取超时、单文件重试次数和允许下载 origin 配置，并更新 `.env.example` 与配置测试。
- [x] 1.3 定义 `POST /api/courses/{course_id}/sync`、`GET /api/courses`、课次列表和课次详情路由契约，统一纯数字 `course_id`/规范 `lesson_id` 的 4xx 行为。

## 2. 用户级课程注册表与查询

- [x] 2.1 保留现有项目级严格 loader，新增用户级 registry 加载入口：缺失文件或空 `categories` 返回空 registry，非法 JSON 和不合法的非空 schema 明确失败且不得被同步覆盖。
- [x] 2.2 实现无可变用户状态的课程内容服务，所有公开方法显式接收 `UserScope`，不缓存当前用户、用户目录或跨请求 registry。
- [x] 2.3 实现用户级课程列表、课次列表和课次详情查询，只返回逻辑身份、展示元数据、同步状态和可公开校验摘要。
- [x] 2.4 使用 `UserScope.resolve_within(ScopeDir.COURSES, ...)` 校验课程 manifest、课次目录和源文件名；对 registry 的 artifact/System B 字段只做纯相对路径语法校验，不访问后续领域目录。
- [x] 2.5 实现内部课程源文件解析接口，按显式 `UserScope + course_id + lesson_id` 返回当前用户快照中恰好一个字幕和 PDF，且不回退项目级或其他用户目录。

## 3. 课程同步核心

- [x] 3.1 将 shell 内嵌的上游 manifest 获取、文件下载、重试、文件名清理和 SHA-256 校验逻辑迁入独立 Python 课程同步模块。
- [x] 3.2 校验上游 manifest 的课程身份、重复 `sub_id` 和文件清单，并只接受恰好一个字幕与一个 PDF 的完整课次。
- [x] 3.3 定义排除易变传输字段的稳定同步 fingerprint，并在 fingerprint 与本地 SHA-256 均未变化时返回 `unchanged`，不下载文件或发布新快照。
- [x] 3.4 在缺少可靠上游 checksum/稳定文件标识时允许下载到 staging 比较实际 SHA-256；内容与语义未变化时丢弃 staging 并返回 `unchanged`。
- [x] 3.5 在下载前对 registry 做首次冲突预检，并在用户级 registry 独占锁内重新加载最新版本后复检；保留既有自定义值，让初始冲突零下载副作用、新并发冲突零课程发布副作用地失败。
- [x] 3.6 对相对 URL、绝对 URL 和重定向目标执行服务端 allowlist 校验，确保未允许 origin 在读取响应体前失败。
- [x] 3.7 实现跨进程同步操作锁、用户级 registry 读写锁和课程数据读写锁，固定先 registry 后课程的获取顺序；重复同课程同步返回 409。
- [x] 3.8 构造包含新成功课次和可保留旧课次的完整课程 staging 快照，并实现只记录事务阶段、路径及旧对象是否存在的提交日志、课程目录 backup、旧 registry 完整 backup、发布和失败恢复。
- [x] 3.9 在同一提交事务中发布课程快照、原子更新 `.course_materials_manifest.json` 并应用最新 registry 合并计划，确保查询只能看到完整旧版或新版。
- [x] 3.10 实现提交恢复入口：标记完成前中断时一律从完整 backup 回滚旧版本；标记完成后仅清理残留，并让查询和后续同步在恢复前拒绝读取混合状态。
- [x] 3.11 确认同步不隐式删除上游已移除课次，不创建或写入 artifacts、System B、cache 或生成输出目录。

## 4. FastAPI 接入

- [x] 4.1 在 `create_webapp` 中组装无用户状态的课程内容服务，并让每个课程路由从 `UserContext` 构造当前请求的 `UserScope`。
- [x] 4.2 实现课程同步路由，把无效请求、上游失败、registry 冲突、同步占用以及 completed/partial/unchanged/failed 结果映射为明确 HTTP 响应。
- [x] 4.3 实现课程列表、课次列表和课次详情路由；当前用户不存在的课程/课次返回 404，且不泄漏其他用户是否存在同名数据。
- [x] 4.4 验证请求携带 `base_url`、`download_url`、`transcript_path`、`slide_path`、`courses_dir` 或 registry/manifest 路径字段时返回 4xx，且没有任何上游或文件系统副作用。

## 5. HTTP 客户端收口

- [x] 5.1 将 `courses/download_course_materials.sh` 改为 StudyContentOpt 课程同步 API 客户端，支持配置 StudyContentOpt API 地址并把 `--user-id` 转换为开发环境身份请求头。
- [x] 5.2 删除下载脚本中的上游直连、manifest/registry 解析和本地目录写入逻辑；API 不可用时以非零状态退出，不提供本地 fallback。
- [x] 5.3 更新脚本帮助和输出，明确客户端 API 地址不等于上游课程资料地址，并展示 completed/partial/unchanged/failed 结果。
- [x] 5.4 从 `run_course_in_tmux.sh` 删除本地 registry/manifest 解析、自动登记和 `--register-missing`/`--no-register` 参数，并更新黑盒测试；保留生成命令 HTTP 收口给生成子 change。
- [x] 5.5 明确记录 `study-content-opt run`、`enrich-material` 和 Studio helper 尚未接入；不在本 change 中扩张到生成或 System B 改造。

## 6. 自动化测试

- [x] 6.1 为课程内容服务增加测试，覆盖缺失/空/损坏 registry、首次同步、规范 `sub_id`、展示 order 和 registry 默认登记，并确认项目级严格 loader 行为不变。
- [x] 6.2 增加双用户同名课程/课次隔离测试，并交错调用同一共享服务实例，验证不存在跨请求用户状态泄漏。
- [x] 6.3 增加同步事务测试，覆盖非法 manifest、缺失/重复源文件、checksum 失败、部分成功、提交错误、标记完成前中断统一回滚、标记完成后清理中断保留新版、失败课次保留和上游缺项不删除。
- [x] 6.4 增加并发测试，覆盖同用户同课程返回 409、不同用户同课程并行、同用户不同课程合并 registry 不丢更新，以及查询与提交并发只读到一致快照。
- [x] 6.5 增加网络边界测试，覆盖相对 URL、允许的绝对 URL、未允许 origin 和跨 origin 重定向拒绝。
- [x] 6.6 增加 API 测试，覆盖逻辑 DTO、未知字段 4xx、路径字段零副作用、当前用户 404 和响应不泄漏内部路径。
- [x] 6.7 重写课程下载脚本黑盒测试，验证它只发 HTTP 请求、正确发送用户请求头、处理 partial/unchanged 结果，并且 API 失败时不直接下载或写文件。
- [x] 6.8 增加课程源文件解析测试，覆盖双用户同名课次、项目级 fallback 禁止、缺失/重复文件和符号链接逃逸拒绝。
- [x] 6.9 增加状态幂等测试，覆盖稳定 fingerprint 跳过下载、缺少上游 checksum 时下载后判定 unchanged、重复同步不重复登记，以及响应超时后的安全重试。

## 7. 文档与验证

- [x] 7.1 为新增和修改的模块、类、函数补充符合项目规则的中文 docstring，并同步更新受影响的运行说明。
- [x] 7.2 确认本 change 不新增或重命名任何 LLM operation，因此无需修改 `config/llm_route_chains.yaml` 和 `config/llm_route_chains.example.yaml`。
- [x] 7.3 使用项目虚拟环境运行课程 registry/input、用户路径、webapp API、下载脚本及新增课程同步测试。
- [x] 7.4 运行完整测试集、`git diff --check` 和 `openspec validate scope-course-content-by-user --strict`，并检查没有业务代码继续从本 change 新增入口绕过 `/api`。
- [x] 7.5 对照 proposal、design 和 spec 完成实现一致性验证，确认 viewer、资源、缓存、System B、生成和 default 用户迁移仍明确属于后续子 change。

验证备注：完整测试集共 `557 passed`，另有 2 个既有图/VLM 测试因当前环境未提供 `OPENAI_API_KEY` 失败；失败文件不属于本 change，课程相关测试全部通过。

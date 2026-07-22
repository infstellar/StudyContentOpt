## Why

课程源文件、课程资料 manifest 和 `course_registry.json` 仍位于项目级 `courses/`，下载脚本和课程启动脚本也会直接读写这些文件；即使请求身份和用户目录已经建立，相同课程 ID 的不同用户仍会共享并覆盖课程数据。需要把课程同步和查询收口到 StudyContentOpt `/api`，让服务端按请求用户解析课程目录，并为后续 viewer、System B 和生成流程提供稳定的用户级课程来源。

## What Changes

- 新增按请求用户同步课程资料的 `/api` 能力，请求只提交 `course_id` 等逻辑业务标识。
- 新增按请求用户列出课程和课次元数据的 `/api` 能力；API 不返回原始注册表、服务端绝对路径或注册表中的物理路径字段。
- 把课程源文件、`.course_materials_manifest.json` 和 `course_registry.json` 放入当前用户的 `UserScope.courses_dir()`，并自动登记成功同步的稳定课次身份。
- 规定 `sub_id` 是规范 `lesson_id`，下载顺序只作为展示字段，不作为持久身份。
- 规定课程同步的并发、部分失败、原子替换和既有有效数据保留语义，避免同步失败破坏已下载课程。
- 规定课程同步具有状态幂等性：相同上游语义和本地内容重复同步时返回 `unchanged`，不重复登记或发布课程快照；首版不引入 `Idempotency-Key`。
- 将上游课程资料服务地址和允许的下载来源保留为服务端配置；业务请求不得提交上游 base URL、下载 URL 或文件系统路径。
- **BREAKING**：`courses/download_course_materials.sh` 改为 StudyContentOpt HTTP 客户端，不再直接访问上游资料服务或写入本地 `courses/`；原 `--base-url` 不再表示上游服务地址。
- **BREAKING**：`run_course_in_tmux.sh` 删除本地 registry/manifest 解析、自动登记和相关 `--register-missing`/`--no-register` 参数；生成命令本身的 HTTP 收口仍由 `scope-generation-output-by-user` 完成。
- 明确现有 viewer artifacts、System B、缓存和课程图运行仍由后续子 change 接入用户作用域，本 change 不提前修改这些领域的存储。

## Capabilities

### New Capabilities

- `user-scoped-course-content`: 定义通过 StudyContentOpt `/api` 按用户同步和查询课程源数据、维护用户级课程 manifest 与注册表，以及课程身份、同步一致性和客户端边界。

### Modified Capabilities

无。

## Impact

- 影响 StudyContentOpt FastAPI 路由、请求/响应 DTO 和课程内容服务组装。
- 影响 `src/study_content_opt/course_inputs.py`、`src/study_content_opt/course_registry.py` 及其调用方式，使课程位置由 `UserScope` 而非项目根目录确定。
- 影响 `courses/download_course_materials.sh` 和 `run_course_in_tmux.sh` 及相关黑盒测试，移除脚本中的课程数据直读写。
- 影响课程资料同步实现，需要从 shell 内嵌 Python 迁入可由 HTTP handler 调用的服务模块。
- 影响用户级 registry 加载语义和课程 manifest，需要记录稳定同步 fingerprint 与本地文件 checksum。
- 不修改 viewer artifacts、System B、缓存、生成产物或真实用户 LangGraph 运行的数据范围；这些仍由总 change 中对应的后续子 change 负责。

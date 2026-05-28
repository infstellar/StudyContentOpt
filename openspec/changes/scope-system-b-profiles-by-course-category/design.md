## Context

System B 当前围绕用户主动提问建立问题记录、问题分析、自然语言画像和课程会话。现有实现把 `material_fingerprint` 作为材料版本边界：画像按 `material_key + material_fingerprint` 保存，问题分析按同一组合聚合，conversation 继续追问时也会检查指纹是否仍然匹配。

这个边界在静态产物下可以避免旧内容和新内容混用，但它不适合动态更新材料。材料内容一旦重新生成，指纹变化会让同一课程分类下的用户画像和会话连续性被切断。用户的学习状态应以课程分类为主要作用域，问题记录中的冻结上下文快照足以承担证据追溯职责。

本变更把 System B 的个性化边界改为显式登记的 `course_category`。课程分类不是从 `courses_xxxxx_xx` 名称兜底推断，而是来自课程注册表。未登记材料不能进入 System B 提问、画像读取或会话列表流程。`material_fingerprint` 不再作为 System B 画像、问题、分析和会话模型字段保留；历史数据迁移时只把它当作旧格式读取线索。手动绘图策略仍使用材料指纹做 stale 校验，这是独立于画像作用域的缓存/安全边界。

本变更不新增 LLM 调用层、不重命名 operation_name，也不新增策略执行入口；因此不需要同步修改 `config/llm_route_chains.yaml` 或 `config/llm_route_chains.example.yaml`。

## Goals / Non-Goals

**Goals:**

- 新增课程分类注册表，显式登记可被 System B 使用的 `material_key` 与 `course_category`。
- 将 `course_scope` 写入学习材料产物，使 artifact 自描述其课程分类和画像作用域。
- 将 System B 画像、问题分析聚合和课程会话列表边界统一改为 `course_category`。
- 从 System B 画像、问题、分析、会话模型、存储索引、画像/会话 API 响应、个性化边界和会话边界中移除 `material_fingerprint`，支持材料动态更新后的画像和会话连续性。
- 提供迁移脚本，把历史 artifacts 与 `artifacts/system_b` 存储迁移到课程分类作用域。
- 保持问题记录的上下文快照能力，历史证据仍可追溯到提问发生时的材料内容。

**Non-Goals:**

- 不实现课次级画像；当前课次信息量不足，画像直接按 `course_category` 聚合。
- 不实现证据老化、证据权重、证据提交或证据重算机制。
- 不实现跨课程共享；不同 `course_category` 默认隔离。
- 不实现多用户隔离。
- 不引入新的 Profile Service 或数据库迁移体系。
- 不改变 System A 的 LLM 路由或新增 LLM operation_name。

## Decisions

### 1. 课程注册表是唯一事实来源

新增 `courses/course_registry.json` 作为课程分类登记表。注册表负责把每个可提问 `material_key` 映射到一个 `course_category`，并提供可选的课程分类名称。运行时不得根据 `courses_xxxxx_xx` 名称解析作为兜底。

这样做可以把“哪些材料属于同一课程分类”变成可审计的数据契约，避免字符串命名习惯成为隐藏业务规则。新增课程未登记时，System B 应直接失败，并给出明确错误，提示维护注册表。

备选方案是在运行时继续从 `material_key` 解析前五位数字。该方案迁移成本低，但约束力不足，无法防止命名漂移或历史材料不符合规则，因此不采用。

### 2. artifact 固化 `course_scope`

注册表是事实来源，artifact 中的 `course_scope` 是生成或迁移时固化的快照。`course_scope` 至少包含：

```text
course_category: str
course_category_name: str | None
profile_scope_id: str
```

`profile_scope_id` 第一版固定为 `course_category:<course_category>`。System B 可以优先从当前 `learning_material.json` 读取 `course_scope`，但实现必须通过注册表校验该 scope 与 `material_key` 的登记一致。历史 artifact 由迁移脚本写入 `course_scope`。

这样让 artifact 在被拷贝、回放或测试时仍能自描述，同时避免人工分别维护每个 artifact 的分类字段。

### 3. System B 以 `profile_scope_id` 聚合画像和分析

`QuestionRecord`、`QuestionAnalysis`、`LearnerProfile` 和 `ConversationRecord` 新增或迁移到 `profile_scope_id` 字段，并移除 `material_fingerprint` 字段。对于当前版本，`profile_scope_id` 等价于课程分类画像作用域：

```text
profile_scope_id = course_category:<id>
```

画像保存和读取、问题分析列表、课程会话列表都按 `profile_scope_id` 查询。`material_key` 仍保留为问题发生位置和 artifact 来源信息，但不再决定画像边界。System B 个性化链路不再计算、存储或暴露 `material_fingerprint`；手动绘图策略保留现有指纹机制用于 stale 校验和缓存键。

这样 `courses_71998_9`、`courses_71998_10`、`courses_71998_11` 的问题分析会汇总到同一个课程分类画像中。

### 4. 问题记录只承担证据记录，不承担权重或老化

问题记录继续保存问题文本、提问锚点、`material_key` 和冻结的 `QuestionContextSnapshot`。冻结快照保存当时用于解答和分析的关键材料内容，是历史分析和审计的依据；因此即使材料动态更新，旧问题分析也不会因为重新读取新材料而漂移，不需要再保存材料内容哈希。

本变更不在问题记录中引入权重、时间衰减、证据状态机或证据提交流程。后续如果要处理证据老化，可以在新的机制中基于现有 `question_id` 和时间戳扩展，不影响本次的课程分类边界。

### 5. Conversation 不再因材料指纹变化拒绝继续追问

conversation 的主键仍然是 `conversation_id`。当客户端携带 `conversation_id` 继续追问时，系统只需确认该 conversation 存在且属于当前材料登记出的同一 `profile_scope_id`。材料内容动态更新不得因为旧指纹不同而阻断继续追问。

每轮问题仍然独立保存自己的 anchor 和上下文快照。conversation 只定义线程边界，不吞掉问题级证据追溯。

### 6. 迁移脚本一次性整理历史数据

迁移脚本读取注册表，并对历史数据执行以下动作：

- 为已登记的 `artifacts/courses_*/learning_material.json` 写入 `course_scope`。
- 将 `profiles.json` 从 `material_key::material_fingerprint` 键迁移为 `profile_scope_id` 键。
- 为 `questions.jsonl`、`analyses.jsonl`、`conversations.jsonl` 补写 `profile_scope_id`，并从迁移后的记录中移除 `material_fingerprint`。
- 对同一课程分类下多个旧画像进行合并，保留证据问题 ID，并通过摘要合并策略生成可读的历史汇总。
- 遇到未登记材料时失败，不根据名称兜底猜测。

第一版迁移可以以本地脚本形式提供，不引入数据库迁移框架。迁移前后应备份原文件或支持 dry-run，避免破坏当前调试数据。

## Risks / Trade-offs

- [同一课程分类下证据混合过粗] → 当前产品判断是课次信息量太少，第一版直接按 `course_category` 聚合；后续如需要更细粒度，可在新变更中引入 unit profile。
- [未登记材料导致提问功能不可用] → 这是强约束的预期行为；提供校验脚本和清晰错误信息降低维护成本。
- [历史画像合并可能不完美] → 迁移脚本保留原始问题、分析和证据 ID；合并摘要只作为当前画像初始值，后续新问题会继续更新。
- [移除指纹边界后旧证据可能长期参与画像] → 当前不处理证据老化；冻结快照保证证据可审计，未来老化机制单独设计。
- [API 字段调整影响前端或测试] → 保留 `material_key` 和问题级快照；前端读取画像和会话时通过当前材料解析 `profile_scope_id`，测试覆盖旧字段移除后的行为。

## Migration Plan

1. 新增课程注册表和解析模块。
2. 新增 `course_scope` 模型和 artifact 写入/校验逻辑。
3. 调整 System B 存储模型和查询逻辑，使用 `profile_scope_id`。
4. 提供迁移脚本，先 dry-run 检查未登记材料和待迁移文件，再执行写入。
5. 更新 webapp 接口和测试，确保当前材料解析到课程分类后读取同一课程画像。
6. 运行迁移脚本处理本地 `artifacts/system_b` 数据。

回滚时可以恢复迁移脚本生成的备份，并回退 System B 查询逻辑到旧的 `material_key + material_fingerprint`。由于本变更会改变存储 key，回滚前必须先恢复备份，不能混用新旧存储格式。

## Open Questions

当前没有阻塞实现的开放问题。课程分类名称可先在注册表中留空或使用人工维护名称；System B 只依赖稳定的 `course_category` 和 `profile_scope_id`。

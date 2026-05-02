## Context

当前项目已经有 `system_a` 负责离线内容生成，并通过 `webapp` 暴露 viewer API。viewer DTO 中已经存在 `InteractionContext`，可以定位到 material、period、section、slide 等阅读上下文；但系统还没有在线画像演进能力，也没有把用户主动提问记录为可追溯证据。

本次变更对应 `reportv3_engineering.md` 中的系统 B 第一阶段。目标不是实现完整 Profile Service，也不是接入所有隐式反馈，而是用用户主动提问建立一条最小画像演进链路：提问记录、上下文快照、单次问题分析、自然语言学习者画像。

问题分析需要稳定的课程级背景。当前代码已经存在 `OverviewStrategy`，但默认注册表中它被注释掉，且即使启用也会作为常规 all-periods 策略受 LLM-A 编排影响。因此本次变更同时把课程梗概从常规策略链路抽离出来，形成和原始资料解释层类似的 System A 稳定产物。

## Goals / Non-Goals

**Goals:**

- 在 `src/study_content_opt/system_b/` 下新增在线画像演进系统第一版代码边界。
- 把 `OverviewStrategy` 抽离为 System A 必备课程梗概层，保证新学习材料产物总是带有课程级梗概。
- 保存用户主动提问及其发生上下文，确保后续可以回放和审计。
- 基于单次提问、课程梗概和材料上下文生成自然语言分析，说明用户可能卡住的知识点和原因。
- 汇总多次问题分析，生成当前材料产物版本范围内的自然语言学习者画像。
- 让画像结论可以追溯到具体提问记录，提问记录再追溯到 section、slide、cite 或交互块等发生位置。
- 通过 `webapp` 暴露薄 API，让前端后续可以提交问题并读取当前画像；提交问题接口同步返回本次问题解答，但画像分析和画像更新异步进行；`system_b` 只作为应用服务被调用，不直接暴露 HTTP 端点。

**Non-Goals:**

- 不处理停留时长、点击、展开提示等隐式反馈。
- 不设计复杂结构化画像字段，不维护能力分数、时间衰减或长期用户人格标签。
- 不支持多用户身份体系；第一版系统只有一个当前用户，前端请求不传 `user_id`。
- 不实现自动再优化触发，不在本变更中让 `system_a` 消费画像。
- 不实现旧画像向新生成材料的自动迁移或跨产物版本合并。
- 不把 Profile Service 抽成独立顶级包；第一版画像能力先归入 `system_b`。
- 不引入 Celery、RQ 或外部持久化任务队列；画像更新第一版使用 webapp 进程内轻量后台任务。
- 不引入数据库迁移体系；本地开发阶段优先使用文件存储。

## Decisions

### 1. 把课程梗概从常规策略链路抽离为必备层

`OverviewStrategy` 的职责是从全局视角提炼学习目标、整体路线图、核心概念预览、重点难点和前置知识。这类内容不是某个 period 内的教学技巧，也不应由 LLM-A 决定是否执行；它更接近“课程级背景层”。本次变更将其从默认策略注册和 `StrategyPlan.global_strategy_names` 的常规策略链路中抽离，改为 assembly 的固定节点。

建议新增或复用以下对象：

```text
CourseOverview
  content: str
  source_period_ids: list[str]
  updated_at / generation metadata
```

`LearningMaterial` 新产物必须包含课程梗概。viewer 可以继续把它投影为 `before_all_sections` 里的导读内容，也可以额外提供明确字段；但 system_b 构造问题分析上下文时应读取稳定的课程梗概字段，而不是从任意 before-all section 中猜测。

课程梗概生成失败时必须显式失败，不设计静默回退或保守回退。原因是课程梗概会成为 system_b 分析问题的重要背景，如果允许生成一个降级但看似正常的梗概，会让后续画像依据变得不可靠。

备选方案一是重新启用 `OverviewStrategy(settings)` 并让 LLM-A 选择。该方案无法保证梗概存在，也会让 system_b 的上下文质量随策略编排波动，因此不采用。备选方案二是让 system_b 每次分析问题时临时汇总课程梗概。该方案会重复消耗 token，并导致同一课程背景在不同提问中漂移，因此不采用。备选方案三是在梗概失败时生成保守回退。该方案会掩盖课程级背景缺失问题，因此不采用。

### 2. 新增 `system_b` 作为在线画像演进边界

本次新增目录：

```text
src/study_content_opt/system_b/
  __init__.py
  models.py
  prompts.py
  service.py
  storage.py
```

`system_a` 继续只负责离线内容生成，不接收在线问题事件，也不写画像。`webapp` 只负责 API 入口和 DTO 适配，不拥有画像分析业务逻辑。`system_b` 暴露 Python service 接口给 `webapp` 调用，但不注册 FastAPI router，也不直接面对前端。

备选方案一是把逻辑直接放入 `webapp`。该方案初期文件更少，但会让 BFF 逐渐承担画像业务，后续难以被非 Web 入口复用，因此不采用。备选方案二是让 `system_b` 自己暴露 HTTP API。该方案会让前端同时依赖 viewer API 和 system_b API，增加系统边界耦合，因此也不采用。

### 3. 证据最小单位是提问记录，正文默认锚点是 section

画像结论追溯到 `question_id`，而不是直接追溯到 `section_id`。每条 `QuestionRecord` 保存自身锚点：

- `material_key` 必填，用于定位本次提问发生在哪个 artifacts 相对目录下的学习材料产物。
- `material_id` 必填。
- `material_fingerprint` 必填，用于标识提问时读取到的具体材料内容版本。
- `period_id` 视上下文填写。
- 每个正文 section 都可以发起提问，正文问题以 `section_id` 作为默认最小稳定锚点。
- 点开的 fragment/cite 详情中也可以发起提问；这类问题继续保存所在 `section_id` 作为正文上下文，同时额外保存 `cite_id` 或 fragment 来源标识。
- slide、quiz 等非正文问题保留对应的 `slide_id`、`interactive_block_id`，实现上也可以附带当前 section 作为兜底上下文。
- 如前端提供选中文本或上下文摘录，则保存 `selected_text` 和 `context_excerpt`。

这样做可以让画像结论先回答“依据哪些提问”，再由提问记录回答“这些提问发生在哪里”。fragment/cite 提问来自 section 内的展开详情，因此保留 section 锚点能让画像分析仍然拿到正文上下文；额外的来源锚点则用于更精细地解释用户到底针对哪段证据提问。后续如果 section 粒度太粗，可以追加 `char_range` 或 `chunk_id`，不需要改变画像证据模型。

当前代码中的 `LearningMaterial.material_id` 仍可能是固定值，例如 `learning_material_v1`，不能单独代表一次真实生成产物。因此第一版存储和画像隔离不能只依赖 `material_id`；应同时使用前端正在浏览的 `material_key` 和后端计算出的 `material_fingerprint`。

### 4. 提问发生时冻结上下文快照

用户学习过程中可能重新生成学习材料，导致相同 `material_key` 或相同锚点指向的新内容发生变化。为了让历史问题和画像证据可审计，`QuestionRecord` 必须保存提问发生时用于解答和分析的上下文快照，而不能只保存对当前 viewer material 的引用。

建议新增以下对象或等价字段：

```text
QuestionContextSnapshot
  material_key: str
  material_id: str
  material_fingerprint: str
  title: str
  course_overview: str
  period_summary: ...
  period_sections: list[...]
  question_section: ...
  citation_source: ... | None
  selected_text: str | None
  context_excerpt: str | None
```

`system_b` 在 `answer_question()` 中先通过 `ArtifactMaterialService.load_viewer_material(material_key)` 读取当前 viewer material，再根据请求锚点构造并落盘 `QuestionContextSnapshot`。同步问题解答和后续异步 `QuestionAnalysis` 都使用这份快照，不在异步阶段重新读取最新材料内容。

`material_fingerprint` 第一版固定由 `learning_material.json` 的规范化内容哈希生成，而不是由 viewer DTO 生成。建议使用原始 JSON 对象解析后再以稳定 key 顺序序列化，计算 SHA-256，并保存为短前缀或完整十六进制字符串。这样材料指纹更接近真实离线产物版本，不会因为 viewer DTO 的展示字段调整而无意义变化。它不需要暴露给前端，但问题记录、问题分析和画像存储都应保存它，便于判断历史证据属于哪一次材料产物。

### 5. 前端接入通过 section 与 fragment 提问入口完成

第一版前端接入不做完整聊天系统，而是在阅读流中提供轻量入口：

- 每个 section 提供一个提问按钮。
- 用户点开正文 cite/fragment 详情后，详情面板内也提供一个提问按钮。
- section 提问提交当前 `material_key`、`InteractionContext`、问题文本、可选选中文本和上下文摘录。
- fragment/cite 提问提交当前 section 上下文，同时提交被点开的 `cite_id` 或 fragment 来源信息。

前端只调用 `webapp` 新增的提交问题接口。`webapp` 将请求 DTO 转换为 `system_b.service.answer_question()` 或等价应用服务调用；该调用负责保存原始问题、组装上下文并同步生成本次问题解答。画像分析与画像汇总由后台异步任务继续处理，不进入提交问题接口的响应体。

### 6. 第一版采用单用户模型

第一版系统只有一个当前用户，因此前端请求不包含 `user_id`，画像读取也不需要按用户筛选。`webapp` 在调用 `system_b` 时可以使用固定内部用户键，例如 `singleton-user`，但这个键只用于存储和未来兼容，不属于前端 API 契约。

这样做可以避免在没有登录、账户和多用户隔离需求时提前引入身份复杂度。后续如果接入真实用户体系，只需要把固定内部用户键替换为认证上下文中的用户身份，并调整存储索引，不需要改变问题记录和画像证据的核心模型。

### 7. 画像正文采用自然语言，但使用稳定外壳

第一版不把画像拆成 `understanding_level`、`learning_style` 等字段。画像核心是自然语言摘要，描述用户在当前材料产物版本范围内可能卡住的知识点、可能缺失的前置知识和后续解释建议。

为了让系统可存储、可读取、可追溯，画像对象仍保留最小元数据：

- `profile_id`
- `material_key`
- `material_id`
- `material_fingerprint`
- `summary`
- `evidence_question_ids`
- `updated_at`

第一版画像范围是单用户、单材料产物版本。画像存取键建议使用 `material_key + material_fingerprint`，而不是只用 `material_id`。重新生成学习材料后，即使课程主题相同，也应生成新的画像范围；旧画像不自动迁移到新产物。

备选方案是直接把画像保存为纯文本文件。该方案过轻，无法稳定查询、版本隔离和追溯证据，因此不采用。

### 8. 问题解答、单次分析和画像汇总分开

提问进入系统后会产生三类相关但不同的结果：

1. `QuestionAnswer`：面向用户的本次问题解答，由提交问题接口同步返回。
2. `QuestionAnalysis`：面向画像系统的单次问题分析，异步生成，描述涉及知识点、可能卡住原因、可能缺少的知识和建议解释方向。
3. `LearnerProfile`：基于多次问题分析汇总出的自然语言画像，异步更新。

三者必须分开保存和建模。问题解答用于即时学习体验；问题分析和画像用于后续个性化优化。提交问题接口不得把当前画像作为响应返回。

如果解答 LLM 调用失败，系统仍必须保留原始 `QuestionRecord`，并返回明确的解答失败状态。异步画像分析失败时，系统也必须保留原始问题记录，并把分析状态标记为失败或待分析。这样不会因为任一 LLM 调用失败丢失用户行为证据。

画像分析和画像汇总第一版通过 webapp 进程内轻量后台任务触发，例如 FastAPI `BackgroundTasks` 或等价的应用内 task 调度。提交问题接口只等待问题记录、上下文快照和本次问题解答，不等待画像更新完成。后台任务不要求跨进程持久化恢复；如果任务失败，应把该问题的分析状态写为失败或待分析，并记录日志，后续再考虑重试队列或批处理补偿机制。

### 9. system_b 的问题分析上下文由后端组装

前端不负责拼装大量课程背景。前端只提交 `material_key`、问题文本、section/fragment/cite 锚点和可选上下文摘录。`webapp` 或 `system_b` 通过 `material_key`、`period_id`、`section_id` 和 `cite_id` 从当前 viewer material 中组装 LLM 解答上下文和分析上下文。

现有 `ArtifactMaterialService.load_viewer_material(material_key)` 是 `webapp` 中用于读取 `learning_material.json` 并转换成 viewer DTO 的服务方法。它返回的 `ViewerMaterial` 已经按前端阅读结构组织好材料标题、period、sections、interactive blocks、citation sources 和 slides。第一版上下文构建器应优先复用这条 viewer material 读取链路，避免 system_b 重新解析原始产物并得到与前端不一致的上下文。

分析上下文至少包含：

- 课程标题。
- 必备课程梗概层。
- 当前 period 的 `title`、`teaching_goal`、`topic_tags`。
- 当前 period 的所有 sections 内容。
- 当前提问 section 内容。
- 如果来自 fragment/cite，则包含该 citation source 的 `full_text` 和必要 provenance 摘要。
- 用户问题、选中文本和上下文摘录。

这些内容会先进入 `QuestionContextSnapshot`，再作为 LLM 解答与分析的输入。这样可以给 LLM 足够背景回答用户问题，并判断“用户可能不会的原因”，同时避免前端重复拼装课程内容或 provenance 结构，也避免异步画像任务读到重新生成后的新材料。

### 10. 第一版使用文件存储

本变更优先使用项目本地数据目录保存：

```text
artifacts/system_b/
  questions.jsonl
  analyses.jsonl
  profiles.json
```

文件存储便于本地开发、测试和调试。后续当需要并发写入、多用户隔离或部署持久化时，再替换为 SQLite 或外部数据库。

## Risks / Trade-offs

- [自然语言画像不够稳定] → 通过最小外壳、材料指纹、证据问题列表和单次分析记录约束画像来源，避免只有不可审计的自由文本。
- [课程梗概生成失败会影响问题分析背景] → 新产物必须生成梗概；实现时若 LLM 梗概节点失败，应让系统 A 显式失败，不设计回退。
- [提交问题接口等待画像更新会变慢] → 接口只同步生成本次问题解答；画像分析和画像更新异步执行。
- [section 粒度可能过粗] → 第一版允许保存 `selected_text`、`context_excerpt` 和非 section 锚点；后续可追加更细粒度字段。
- [文件存储不适合并发部署] → 第一版只面向本地和原型验证；实现时封装 `storage.py`，让未来替换存储层不影响 service 接口。
- [重新生成材料导致历史证据漂移] → 提问时冻结 `QuestionContextSnapshot`，画像按 `material_key + material_fingerprint` 隔离，异步分析不得重新读取最新材料作为历史问题背景。
- [LLM 分析失败影响用户体验] → 原始提问记录必须先落盘，分析失败只影响画像更新，不影响证据保存。
- [画像可能过度推断用户能力] → prompt 和输出模型都要求使用“可能”“推测”等措辞，并保留证据引用，不把单次问题定性为长期能力标签。

## Migration Plan

本变更新增能力，不需要迁移现有离线产物。部署时默认创建 `artifacts/system_b/` 存储目录；如果目录不存在，服务启动或首次写入时创建。

回滚时可以停止暴露新增 API，并保留已写入的 JSON/JSONL 文件用于调试；现有 `system_a` 和材料 viewer 读取链路不受影响。

## Open Questions

当前没有阻塞实现的开放问题。fragment/cite 提问第一版只要求前端提交 `section_id`、`cite_id` 或 fragment 来源标识、问题文本和可选上下文摘录；用于 LLM 解答与分析的大背景由后端根据材料详情统一组装。

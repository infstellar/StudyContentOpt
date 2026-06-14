## ADDED Requirements

### Requirement: PPT insertion runs after final section composition

系统 SHALL 在最终 section composition 完成后、artifact 渲染前执行 PPT 正文插入阶段。该阶段 MUST 使用当前最终正文生成 line snapshot，不得基于策略片段、未组合草稿或旧版 projection 选择插入位置。

#### Scenario: Generate insertion plan from final sections

- **WHEN** System A 已生成 `composed_sections` 且尚未执行 `render_artifacts`
- **THEN** 系统 SHALL 为每个包含 slide 的 period 构造基于最终 section content 的 line snapshot
- **THEN** 系统 SHALL 调用 PPT 插入阶段生成 line patch requests

#### Scenario: Skip insertion when no final sections exist

- **WHEN** 某个 period 没有最终 section content
- **THEN** 系统 SHALL 跳过该 period 的 PPT 插入
- **THEN** 系统 SHALL 不生成作用于空 section 的 patch

### Requirement: PPT insertion uses period-local LLM planning

系统 SHALL 按 period 分批调用 `ppt_line_insertion` LLM operation。每次调用 MUST 只要求模型在当前 period 内选择插入位置，因为 slide 已经按 period 分类完成。

#### Scenario: LLM receives period-local context

- **WHEN** 系统为 `period_003` 生成 PPT 插入计划
- **THEN** LLM 输入 SHALL 包含 `period_003` 的 section line snapshot
- **THEN** LLM 输入 SHALL 包含已归属 `period_003` 的 slide 摘要和图片 URL
- **THEN** LLM 输入 SHALL NOT 要求模型判断 slide 属于哪个 period

#### Scenario: Operation route is configured

- **WHEN** PPT 插入阶段触发 LLM 调用
- **THEN** 系统 SHALL 使用 operation_name `ppt_line_insertion`
- **THEN** `config/llm_route_chains.yaml` 和 `config/llm_route_chains.example.yaml` SHALL 包含该 operation 的路由配置
- **THEN** 该 operation 的默认路由 SHALL 使用 `provider=openai` 和 `model=gpt-5.5`

### Requirement: PPT insertion produces line patch requests

系统 SHALL 将 LLM 输出转换为 `insert_before` 或 `insert_after` line patch request，并通过 `MaterialLinePatchService` 应用。patch target MUST 使用 period-section-line 坐标，match text MUST 校验目标行原文。

#### Scenario: Apply insert-after patch

- **WHEN** LLM 输出要求把某页 PPT 插入到某个 section 的第 5 行之后
- **THEN** 系统 SHALL 生成 `op=insert_after` 的 line patch request
- **THEN** request target SHALL 包含对应 `period_id`、`section_id`、`start_line=5` 和 `end_line=5`
- **THEN** request match SHALL 包含第 5 行在 latest projection 中的原文
- **THEN** 系统 SHALL 通过 `MaterialLinePatchService` 应用该 request

#### Scenario: Reject conflicting batch atomically

- **WHEN** 某个 period 的 PPT patch batch 中任一 patch 与 latest projection 不匹配
- **THEN** 系统 SHALL 拒绝写入该 period 的整个 batch
- **THEN** 系统 SHALL 记录可诊断 validation issue
- **THEN** 系统 SHALL NOT 持久化该 batch 的部分 patch

### Requirement: PPT insertion content is Markdown image syntax

系统 SHALL 使用 Markdown 图片语法作为 PPT 插入内容的唯一渲染格式。patch payload MUST 使用 Markdown 文本表达图片和说明，不得要求 viewer 消费新的结构化 reading block。

#### Scenario: Persist Markdown image payload

- **WHEN** 系统为 `slide_0018` 生成插入 patch
- **THEN** patch payload SHALL 包含 `kind="markdown"`
- **THEN** patch payload content SHALL 包含 Markdown 图片语法 `![...](...)`
- **THEN** patch payload content SHALL 可包含紧随图片后的 Markdown caption

#### Scenario: Render same Markdown in artifacts and viewer

- **WHEN** 学习材料包含 PPT insertion line patches
- **THEN** `learning_material.md` SHALL 渲染出同一段 Markdown 图片内容
- **THEN** viewer section content SHALL 包含应用 patch 后的同一段 Markdown 图片内容

### Requirement: PPT image references use URL links

系统 SHALL 在 PPT Markdown 图片语法中使用 URL 链接。系统 MUST NOT 把本地文件系统绝对路径写入 patch payload 或最终 Markdown 正文。系统 SHALL 从 `.env` 配置读取公开资源 URL 前缀，并用该前缀拼接 slide 图片 URL。

#### Scenario: Use viewer asset URL

- **WHEN** slide 图片可通过 viewer asset route 访问且 `.env` 配置了 `SCO_PUBLIC_ASSET_BASE_URL`
- **THEN** Markdown 图片地址 SHALL 使用由该配置拼接出的可访问 URL
- **THEN** Markdown 图片地址 SHALL NOT 包含 `/home/`、Windows drive path 或其他本地绝对路径

#### Scenario: Fallback to relative asset URL in local development

- **WHEN** slide 图片可通过 viewer asset route 访问且 `SCO_PUBLIC_ASSET_BASE_URL` 为空
- **THEN** Markdown 图片地址 SHALL 使用 viewer 可访问的相对 URL
- **THEN** Markdown 图片地址 SHALL NOT 包含本地文件系统绝对路径

#### Scenario: Missing slide image URL

- **WHEN** 候选 slide 没有可访问图片 URL
- **THEN** 系统 SHALL 跳过该 slide 的图片插入或生成明确降级结果
- **THEN** 系统 SHALL 记录 validation issue 说明缺失的 slide id

### Requirement: PPT insertion allows repeated slide use

系统 SHALL 允许同一页 PPT 在同一个 period 内被多次插入。系统 MUST NOT 仅因 `slide_id` 重复而拒绝 LLM 输出。

#### Scenario: Same slide inserted twice

- **WHEN** LLM 输出两个 patch，二者引用同一个 slide URL 但目标 line 不同
- **THEN** 系统 SHALL 尝试按 batch 顺序应用这两个 patch
- **THEN** 系统 SHALL 仅在 target 或 match 冲突时拒绝 batch

### Requirement: PPT insertion filters low-value slides

系统 SHALL 避免插入标题页、过渡页、纯目录页、无信息页和与正文弱相关的 slide。系统 SHALL 优先插入能辅助理解公式、图形、曲线、框图、流程或关键视觉对照的 slide。

#### Scenario: Skip low-value slide

- **WHEN** 候选 slide 的类型为标题页、过渡页、纯目录页或 `other`
- **THEN** PPT 插入计划 SHALL 默认不为该 slide 生成插入 patch

#### Scenario: Insert near related explanation

- **WHEN** 候选 slide 展示的公式或图形与某一行正文解释强相关
- **THEN** LLM 输出的插入 target SHALL 位于该行附近
- **THEN** patch match SHALL 对应该 target 行在 latest projection 中的原文

### Requirement: Viewer displays patched Markdown content

viewer SHALL 在正文流中显示应用 line patches 后的 Markdown content。前端 MAY 继续使用现有 Markdown 渲染器，但 MUST 能显示插入的 PPT 图片和 caption。

#### Scenario: Viewer returns patched section content

- **WHEN** viewer BFF 读取包含 PPT line patches 的学习材料
- **THEN** 返回的 `ViewerSection.content` SHALL 包含应用 patch 后的 Markdown 图片内容
- **THEN** 前端正文流 SHALL 在目标 section 内显示该 PPT 图片

#### Scenario: Existing interactions remain available

- **WHEN** viewer 显示包含 PPT 图片的 patched section
- **THEN** 原有 cite hover、提问入口和文本润色入口 SHALL 继续可用
- **THEN** PPT 图片 SHALL NOT 导致正文容器在桌面或移动宽度下横向溢出

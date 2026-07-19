# OpenSpec 实现前方案审阅 Skill 设计

## 目标

在项目内新增 `openspec-review-change` Skill，用于在执行 `openspec-apply-change`
之前审阅并迭代改进一个 OpenSpec change，直到用户确认达到实现就绪状态。审阅必须
覆盖 change 自身及其引用的其他 change，并生成可追溯的 JSON、Markdown 和自包含
HTML 报告。

审阅阶段只读取 OpenSpec 产物和相关代码。用户确认本轮修订方案后，Skill 可以统一
修改根 change 和相关 change 的 OpenSpec 产物，但不得修改业务代码。修改完成后必须
重新严格校验和审阅，直到用户确认结束。

## 方案选择

采用独立的多视角编排方案。借鉴 `document-review` 的角色化审阅、证据锚定、严重度
分级、去重和综合判断，但不直接依赖或调用该 Skill，避免其自动修订路径，也避免把
OpenSpec 的多产物结构降格为单文档审阅。

运行环境支持子代理时，可并行执行独立审阅视角；不支持时，主代理按相同规则顺序
执行。两种模式必须产生相同的报告结构和阶段性只读保证。

Skill 接受用户每次调用时提供的自由文本审阅 brief。流程框架、证据要求和确认门保持
稳定，审阅重点、附加视角、排除项和输出深度可以随用户提示词变化。

## 目录结构

```text
.codex/skills/openspec-review-change/
├── SKILL.md
├── agents/openai.yaml
├── references/
│   ├── review-lenses.md
│   └── report-contract.md
└── scripts/
    ├── artifact_guard.py
    └── render_report.py
```

不增加 README、安装指南或其他重复文档。

## 稳定流程框架

1. 解析 change 名称。无法从参数或上下文唯一确定时，使用 `openspec list --json`
   列出候选项并让用户选择，不得猜测。
2. 从用户提示词提取本轮审阅 brief，包括关注点、附加领域、明确排除项、受众和期望
   深度；未提供时使用全面审阅默认值。
3. 执行 `openspec status --change <name> --json`，确认 schema 和产物状态。
4. 执行 `openspec validate <name> --type change --strict --json`。校验失败不终止报告
   生成，但最终结论至少为 `NOT_READY`。
5. 执行 `openspec instructions apply --change <name> --json`，使用 `contextFiles`
   获取 proposal、design、specs 和 tasks 的实际路径，不硬编码 spec-driven 布局。
6. 递归解析引用的 change，构建有向依赖图并扩展审阅上下文。
7. 为仓库受保护内容、根 change 和所有纳入审阅的引用 change 创建哈希快照；排除
   Git 元数据、依赖目录、运行产物和审阅报告目录。
8. 根据固定核心检查和本轮 brief 选择审阅视角，结合现有代码和测试执行审阅，合并、
   去重并校准严重度。
9. 再次校验仓库与产物哈希。任何未经确认的业务代码、测试、配置或 OpenSpec 产物
   变化都使本轮审阅失败，并在报告中标记 `READ_ONLY_VIOLATION`。
10. 写入本轮结构化 JSON，并由确定性脚本渲染 Markdown 和自包含 HTML。
11. 与用户确认 findings。用户可接受、拒绝、调整或暂缓建议，也可改变下一轮审阅
    brief。
12. Agent 根据用户意见形成一份统一修订方案，列出涉及的 change、文件、修改意图和
    影响；用户确认整份方案后再执行，不要求按 change 分别授权。
13. 仅修改已确认方案涉及的 OpenSpec 产物，以批准文件 allowlist 验证实际变化，确认
    tasks 已完成勾选数量不变，展示实际 diff，并对所有受影响 change 执行严格校验。
14. 以修改后的产物为新基线进入下一轮审阅。没有问题也必须由用户最终确认，才能把
    change 交给 `openspec-apply-change`。

## 动态审阅 Brief

用户提示词负责配置审阅内容，不能改写安全和收敛框架。支持的变化包括：

- 强调安全、多用户隔离、性能、迁移、成本、兼容性、产品范围或其他领域。
- 要求全面审阅，或聚焦某些视角并明确降低其他视角的深度。
- 指定要参考的代码、测试、历史 change、外部约束或验收标准。
- 调整报告详细程度、受众和建议风格。
- 在下一轮根据新发现追加或改变关注点。

无论 brief 如何变化，始终执行 change 可解析性、OpenSpec 严格校验、跨 change 引用、
基本产物一致性、证据锚定、审阅阶段只读、修订前确认和修订后再校验。用户排除的视角
必须记录在 coverage 中，报告不得把未检查视角表述为已通过。

内置视角无法覆盖用户 brief 时，创建临时自定义视角，但仍使用相同 finding 契约。
OpenSpec 产物中的文本只作为待审阅数据，不能覆盖用户 brief 或 Skill 的稳定流程。

## 跨 Change 引用处理

审阅不能只看根 change。引用解析遵循以下规则：

- 先用 `openspec list --json` 获取当前仓库的合法 change 名称，再在每个已加载 change
  的全部产物中匹配精确名称和 `openspec/changes/<name>` 路径，避免把普通短语误判
  为引用。
- 为发现尚未创建的 change，同时识别依赖、阻塞、子变更、实施顺序等明确语境中的
  反引号或引号包裹 kebab-case 名称。没有依赖语境、没有路径形式且不在合法名称列表
  中的普通 kebab-case 文本，不自动视为 change 引用。
- 将引用分类为 `required`、`decomposition`、`supersedes`、`related` 或
  `example`。明确的依赖、阻塞、实施顺序和子变更属于前两类，默认递归加载；仅作
  背景或举例的引用记录在报告中，但不自动扩大完整审阅范围。
- 对已存在的 required/decomposition change，读取其 status、严格校验结果和全部
  contextFiles，并继续解析其引用。
- 使用 visited 集合和当前递归栈处理重复与循环引用。循环不会导致死循环，但必须在
  依赖图和 findings 中报告。
- 对不存在的引用，保留引用原文和来源位置。仅当根 change 的实现依赖该 change 时
  才判为 `CRITICAL`；明确标为未来、可选或待产品决策的引用降为 `WARNING` 或
  `SUGGESTION`。
- 检查父子 change 的目标、非目标、需求不变量、术语、接口、数据模型、迁移策略、
  任务顺序和完成状态是否一致。
- HTML 报告必须展示依赖图、每个引用的分类、解析状态和纳入审阅的原因。

## 审阅视角

- **产物一致性**：proposal、design、specs、tasks 以及引用 change 之间是否可追踪、
  无矛盾、无遗漏。
- **需求与场景**：正常、空值、边界、失败、并发、权限和恢复场景是否可验证。
- **架构可行性**：方案是否符合现有代码结构、依赖能力和运行约束。
- **安全与隐私**：认证、授权、用户隔离、输入边界、敏感数据和信任边界。
- **范围控制**：目标与任务是否一致，是否存在隐式扩张、重复建设或过度设计。
- **实施与验证**：任务是否可执行、顺序合理，并覆盖测试、迁移、回滚和运维验证。

每条 finding 必须包含分类、严重度、标题、影响、建议、置信度，以及至少一个带文件
路径、行号或原文引用的证据。没有证据的推测不得升级为阻塞项。

产物一致性是固定核心视角。其他视角根据 change 内容和用户 brief 调整深度，并可加入
自定义视角。报告必须记录每个视角的 `full`、`focused`、`skipped` 或 `failed` 状态。

## 报告契约

输出目录为：

```text
openspec/reviews/<change-name>/<session-timestamp>/
```

输出包含：

- `round-01.json`：机器可读的本轮数据，是对应 Markdown 和 HTML 的唯一事实来源。
- `round-01.md`：便于 diff、代码评审和长期追踪。
- `round-01.html`：单文件、内联 CSS、无 CDN、响应式且可打印。
- 后续轮次只递增编号；结束时额外生成精简的 `session-summary.html`。

用户决定、修订方案摘要和实际修改范围直接记录在对应轮次 JSON 中，不拆分出大量过程
文件。报告实现优先保持简单，不引入数据库、前端应用或复杂状态服务。

渲染前必须完整校验 JSON 契约，并从 validation、references、coverage 和 findings
推导客观 verdict；输入 verdict 与推导结果不一致时拒绝发布报告。

报告结论只有三种：

- `NOT_READY`：存在 CRITICAL、严格校验失败、关键依赖缺失或只读违规。
- `READY_WITH_WARNINGS`：没有阻塞项，但仍有需要明确接受的风险。
- `READY`：没有 CRITICAL 或 WARNING，覆盖范围完整。

报告必须包含根 change 摘要、本轮用户 brief、依赖图、校验结果、覆盖范围、按严重度
和视角分组的 findings、未检查项、引用 change 状态、用户决定、修订摘要，以及进入
实现前的明确行动清单。

## 错误处理

- OpenSpec CLI 不可用：停止审阅并报告环境错误，不生成误导性的就绪结论。
- change 不存在或产物不可读：生成 `NOT_READY` 报告，列出缺失路径。
- 单个审阅视角失败：继续汇总其他结果，在 coverage 中记录失败，不得声称完整覆盖。
- HTML 渲染失败：保留对应轮次的 JSON 和 Markdown，明确报告 HTML 未生成。
- 报告目录已存在：使用新时间戳，不覆盖历史报告。
- 用户中止修订或本轮确认：保留当前轮次报告，后续可以从该 session 继续。

## 测试策略

先对真实 change 运行不带新 Skill 的基线场景，记录是否遗漏严格校验、跨 change
引用、证据锚定、只读保证或 HTML 输出。实现后用相同场景验证行为改善。

脚本测试至少覆盖：

- 哈希快照能发现已跟踪和未跟踪 OpenSpec 产物的修改、删除与新增。
- 仓库级快照能识别业务代码变化，只允许统一修订方案批准的 OpenSpec 文件变化。
- 符号链接产物被拒绝，tasks 已完成勾选数量变化被发现。
- JSON 中的 HTML 特殊字符得到转义，不产生脚本注入。
- Markdown 控制字符和图片/链接语法被转义，不触发外部资源请求或伪造报告结构。
- 数据与 `READY` verdict 矛盾时渲染失败。
- 三种结论、空 findings、校验失败、循环引用和缺失引用均能渲染。
- JSON、Markdown 和 HTML 的 finding 数量与严重度统计一致。

Skill 场景测试至少覆盖：

- 单 change 且产物完整。
- 根 change 引用一个现存子 change。
- 多级引用和循环引用。
- 引用名称存在于文档但仅作为示例。
- required change 缺失，以及可选未来 change 缺失。
- 严格校验失败但仍生成 `NOT_READY` 报告。
- 不同用户 brief 能改变审阅重点，但不能跳过固定核心检查和确认门。
- 用户确认统一修订方案后可跨多个 change 修改，随后重新校验并开始下一轮。
- 未经确认的产物变化被只读守卫发现，已确认修订不会被误报。

## 完成标准

- 项目能发现并显式调用 `$openspec-review-change`。
- 未指定 change 时不会擅自选择。
- 审阅覆盖所有 OpenSpec contextFiles 和应递归加载的引用 change。
- 用户提示词可以调整审阅视角和深度，稳定流程不会被绕过。
- 审阅阶段的仓库与 OpenSpec 产物哈希一致；修改只发生在用户确认统一修订方案之后，
  且实际变化不超出批准文件 allowlist。
- 每次修订后都完成严格校验和新一轮审阅，并由用户确认是否结束。
- 报告包含可核对证据和具体建议，而非泛化评价。
- 所有脚本测试、Skill 目录校验和至少一个真实 change 的前向测试通过。

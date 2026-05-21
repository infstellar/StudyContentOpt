## Context

系统当前通过 `SCO_LLM_WRITING_STYLE_PROMPT` 提供一段全局文风提示，系统 A 的多个 prompt 构造点都会复用它。随着 `config/llm_route_chains.yaml` 引入多 provider、多模型和 operation 级路由后，单段全局文风已经不能表达“OpenAI 需要更强约束，Gemini 不需要或需要另一种约束”的差异。

这次变更不涉及前端页面、交互或浏览器流程，无需浏览器验证。验证重点在配置解析、匹配优先级、prompt 注入、缓存签名和调试记录。

## Goals / Non-Goals

**Goals:**

- 将 LLM 文风提示外置到 YAML 文件，允许按 provider、model、operation 配置。
- 使用最终模型路由结果解析文风提示，避免在 prompt 模板中硬编码 provider 判断。
- 保留 `SCO_LLM_WRITING_STYLE_PROMPT` 作为兼容回退，降低迁移成本。
- 让实际使用的文风提示可被测试、调试和缓存签名感知。

**Non-Goals:**

- 不改变 LLM 路由链的选择规则。
- 不引入新的 prompt 模板 DSL。
- 第一版不支持模型名通配符或模式匹配，例如 `openai:gpt-5.*`。
- 不要求每个 operation 都必须显式配置文风。
- 不修改 viewer 文本润色的独立文风字段；它仍由 `SCO_VIEWER_TEXT_POLISHING_STYLE_PROMPT` 管理。

## Decisions

### Decision 1: 使用独立 YAML 文件管理文风提示

新增配置项 `SCO_LLM_WRITING_STYLE_PROMPTS_FILE`，指向 `config/llm_writing_styles.yaml`。示例文件放在 `config/llm_writing_styles.example.yaml`。YAML 中不放密钥，只放非敏感的提示文本和匹配规则。

候选结构：

```yaml
version: 1

default: ""

providers:
  openai: |
    写作时保持自然、清楚、克制。
  google_genai: ""

models:
  openai:gpt-5.4: |
    写作时保持自然、清楚、克制。减少铺垫和自我重复。
  google_genai:gemini-3.1-pro: ""

operations:
  within_period_composition:
    default: |
      正文应清楚、连贯。
    openai:gpt-5.5: |
      写作时保持自然、清楚、克制。优先组织成连贯正文。
  period_section_plan:
    default: ""
```

备选方案是继续使用 `.env` 中的 JSON 字符串。YAML 更适合多行中文提示，也和现有路由链文件的配置风格一致。

### Decision 2: 解析顺序按最具体匹配优先

文风 resolver 输入为 `settings`、`operation_name`、`model_role` 和可选 `route_override`。它先解析最终 `ResolvedModelRoute`，再按以下顺序选择文风：

1. `operations.<operation_name>.<provider>:<model>`
2. `operations.<operation_name>.<provider>`
3. `operations.<operation_name>.default`
4. `models.<provider>:<model>`
5. `providers.<provider>`
6. `default`
7. 旧字段 `SCO_LLM_WRITING_STYLE_PROMPT`

匹配到空字符串表示显式禁用文风提示，不再继续回退。只有完全未命中时才使用旧字段。这样可以让 Gemini 明确配置为空，同时保留 OpenAI 的默认文风。

模型匹配只使用 `provider:model` 精确键，不支持通配符、前缀匹配或正则匹配。这样第一版的匹配结果可以由配置键直接解释，避免 `gpt-5.*` 这类规则和具体模型键之间产生优先级歧义。

operation 级配置是可选覆盖层，而不是必须维护的完整清单。推荐第一版主要配置 `providers` 或 `models`，只为少数确实需要不同文风的 operation 增加覆盖项，例如正文组合需要连贯正文风格，section plan 可以显式设为空字符串。

### Decision 3: 不生成完整 operation 文风清单

示例 YAML 只展示少量典型 operation 覆盖，不复制 `llm_route_chains.yaml` 的完整 operation 列表。文风配置文件的主干应保持短小，默认由 provider/model 级配置覆盖大部分调用。

备选方案是为每个 operation 都生成一项文风配置。该方案看起来明确，但会让文风文件变成第二套路由表，维护成本高，也容易让新增 operation 时产生不必要的配置负担。

### Decision 4: prompt 模板只接收解析后的文风文本

prompt 构造函数继续接收 `style_instruction` 字符串，不再感知 provider 或 model。调用方在构造 prompt 前调用 resolver，并把结果传入模板。这样 prompt 模板只负责渲染文本，模型差异留在配置解析层。

对当前临时实现中的 `provider != "openai"` 判断，应在实现本 change 时移除，替换为 YAML resolver 结果。

### Decision 5: 调试记录和缓存输入包含文风匹配信息

结构化 LLM 调用的 `cache_input_payload` 中应包含实际注入的文风提示或其稳定指纹，以及匹配来源，例如 `operations.within_period_composition.openai:gpt-5.5`。这样文风变化会影响缓存签名，调试 trace 也能解释某次调用为什么带或不带文风提示。

如果提示全文过长，debug payload 可以保留全文，日志摘要只记录来源、长度和 hash。

### Decision 6: 第一版不为 fallback route 单独重解析文风

第一版在构造 prompt 前基于当前 operation 的主路由解析文风，不在 route chain fallback 的每一次真实尝试中重新生成 prompt。这里的使用假设是 fallback 通常配置为同类模型或同类文风策略，例如 OpenAI 主路由切到 OpenAI fallback，或者 Gemini 主路由切到 Gemini fallback。

如果未来出现稳定的跨 provider fallback，例如 Gemini 失败后转 OpenAI 且两者需要不同文风，再单独扩展 provider 调用层，让每条 route 尝试可以获得独立 prompt 和缓存输入。

## Risks / Trade-offs

- 配置优先级理解成本增加 → 在 example YAML 和测试中覆盖典型场景，并让匹配来源进入 debug trace。
- 空字符串既可能表示未配置，也可能表示显式禁用 → 加载后区分“key 不存在”和“key 存在但值为空”，只有不存在才继续回退。
- 文风变化导致缓存命中下降 → 这是符合预期的行为，因为输出约束已经变化；通过 hash 让缓存变化可解释。
- 旧字段和新 YAML 并存时可能产生困惑 → 规定 YAML 命中优先，旧字段只作为未命中兼容回退，并在 `.env.example` 中说明迁移方式。
- 跨 provider fallback 可能沿用主路由文风 → 第一版明确不支持这种场景，配置上应保持 fallback 为同类模型或同类文风策略。

## Migration Plan

1. 新增 YAML 示例文件，但不要求用户立即创建本地文件。
2. 新增 `SCO_LLM_WRITING_STYLE_PROMPTS_FILE`，未配置时保持旧字段行为。
3. 若配置了 YAML 文件，按匹配规则解析；显式空字符串可以关闭某个 provider、model 或 operation 的文风。
4. 更新 `.env.example`，标明 `SCO_LLM_WRITING_STYLE_PROMPT` 为兼容回退。
5. 实现后可把当前本地 `.env` 中的长文风迁移到本地 `config/llm_writing_styles.yaml` 的 OpenAI provider 或具体 OpenAI model 条目。

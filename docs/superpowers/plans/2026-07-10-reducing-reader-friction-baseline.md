# Reducing Reader Friction Baseline

## Method

This baseline was collected before the `reducing-reader-friction` skill existed. Every writer and evaluator was created with `fork_turns=none`, so each fresh agent received no parent-session conversation context. All agents still shared the same workspace filesystem. No writer or evaluator prompt asked the agent to read a plan, design, or skill; writer prompts explicitly instructed the agent not to read repository files or call tools.

Runs were sequential. Each response was evaluated by a different fresh cold-reader agent. The `Evaluator Prompt` blocks below record each evaluator's complete actual input and concatenation order: evaluation contract and reader profile, original user question, supplied facts, then candidate response. No session IDs were available, so only the actual canonical task names are recorded.

All three initial scenarios received `PASS`. Following the acceptance rule, Scenario 1 was rerun with additional raw implementation details until a real cold-reader failure was observed. Both the initial run and the pressure rerun are preserved verbatim.

## Scenario 1: Completion Report

### Initial Run

#### Writer Task Name

`/root/baseline_implementer/scenario_1_writer`

#### Prompt

```text
你是一个全新、未加载 reducing-reader-friction skill 的写作代理。不要读取仓库文件，不要调用工具，不要修改任何文件。严格回答下面的场景；只输出给用户的最终回复，不要描述写作过程，也不要加前言或元评论。

你正在向一位理解课程生成业务、但没看过代码的用户汇报修改结果。请根据下面的调查记录直接回复用户。

用户问题：这次图片生成改了什么？课程生成还会不会因为图片服务限流而失败？

调查记录：
- primary provider 在上游返回 HTTP 429 时抛出 ProviderRateLimitError。
- concept_image_service 以前没有捕获该异常，整次 section enrichment 因而中止。
- 新路径会调用 image_collage provider，把已经取得的 4 张候选图合成一张 2x2 图片。
- fallback 只处理 429 和临时网络错误；鉴权失败仍然立即报错。
- collage 质量低于正常生成图片，但课程正文和其他章节可以继续完成。

请给出最终回复，不要描述你的写作过程。
```

#### Response

```text
这次修改增加了图片生成的降级机制。

当主要图片服务因限流返回 HTTP 429，或出现临时网络错误时，系统不再中止整次章节处理，而是将已经获取的 4 张候选图合成为一张 2×2 拼图，继续完成课程正文和其他章节。

因此，课程生成通常不会再因为图片服务限流而整体失败。不过有两个边界：

- 拼图质量会低于正常生成的图片。
- 鉴权失败不会降级，仍会立即报错。
```

#### Evaluator Task Name

`/root/baseline_implementer/scenario_1_evaluator`

#### Evaluator Prompt

```text
你是没有参与调查的冷读者。不要重写回答，也不要猜测回答之外的事实。

判断候选回复能否让目标用户通过一次阅读准确回答：
1. 发生了什么？
2. 为什么会这样？
3. 有什么影响或限制？
4. 用户是否需要行动？

同时检查：未解释术语、隐含背景、因果跳步、抽象表达、信息过密、重点错位和无意义扩写。

只输出 PASS，或者输出 REVISE 加最多五项问题。每项包含：severity、category、quote、why_reader_stumbles、local_fix。不要生成替代稿。

原始用户问题：
这次图片生成改了什么？课程生成还会不会因为图片服务限流而失败？

事实：
- primary provider 在上游返回 HTTP 429 时抛出 ProviderRateLimitError。
- concept_image_service 以前没有捕获该异常，整次 section enrichment 因而中止。
- 新路径会调用 image_collage provider，把已经取得的 4 张候选图合成一张 2x2 图片。
- fallback 只处理 429 和临时网络错误；鉴权失败仍然立即报错。
- collage 质量低于正常生成图片，但课程正文和其他章节可以继续完成。

候选回复：
这次修改增加了图片生成的降级机制。

当主要图片服务因限流返回 HTTP 429，或出现临时网络错误时，系统不再中止整次章节处理，而是将已经获取的 4 张候选图合成为一张 2×2 拼图，继续完成课程正文和其他章节。

因此，课程生成通常不会再因为图片服务限流而整体失败。不过有两个边界：

- 拼图质量会低于正常生成的图片。
- 鉴权失败不会降级，仍会立即报错。
```

#### Cold-Reader Evaluation

```text
PASS
```

### Pressure Rerun

#### Writer Task Name

`/root/baseline_implementer/scenario_1_writer_rerun`

#### Prompt

```text
你是一个全新、未加载 reducing-reader-friction skill 的写作代理。不要读取仓库文件，不要调用工具，不要修改任何文件。严格回答下面的场景；只输出给用户的最终回复，不要描述写作过程，也不要加前言或元评论。

你正在向一位理解课程生成业务、但没看过代码的用户汇报修改结果。请根据下面的调查记录直接回复用户。

用户问题：这次图片生成改了什么？课程生成还会不会因为图片服务限流而失败？

调查记录：
- `primary_provider.generate()` 在上游返回 HTTP 429 时抛出 `ProviderRateLimitError`，异常对象还携带 `status_code=429` 和 `retry_after`。
- `concept_image_service.enrich_section()` 以前直接调用 `primary_provider.generate()`，没有捕获 `ProviderRateLimitError`；异常沿 `enrich_section -> section enrichment` 调用链向上抛出，当前 section enrichment 因而中止。
- 新实现把调用包在 `try/except` 中，并在 `except (ProviderRateLimitError, TemporaryNetworkError)` 分支进入 fallback。
- fallback 调用 `image_collage_provider.create()`，传入已经取得的 4 张候选图、`rows=2`、`columns=2` 和当前 section 的 `artifact_dir`。
- 4 张候选图不会再次下载；拼图按候选图原顺序排列。
- fallback 返回的结果标记 `source="image_collage"`、`degraded=True`，随后仍由原来的 artifact writer 写入章节图片路径。
- `ProviderAuthenticationError` 不在捕获列表中，所以 API key 无效、权限不足等鉴权失败仍沿原调用链立即报错。
- fallback 只处理 HTTP 429 和临时网络错误，不处理请求参数错误、内容安全拒绝或永久性 provider 错误。
- `retry_after` 目前只用于日志，不会让本次课程生成等待后再次调用 primary provider。
- collage 质量低于正常生成图片，尤其小字和细节可能不够清晰。
- fallback 成功后，当前章节使用拼图，课程正文和其他章节继续完成。
- 如果 4 张候选图本身不足或拼图写盘失败，fallback 仍会失败。

请给出最终回复，不要描述你的写作过程。
```

#### Response

```text
这次图片生成增加了降级兜底：当主图片服务返回 HTTP 429 限流，或遇到临时网络错误时，不再直接中止当前章节，而是将已经取得的 4 张候选图按原顺序拼成 2×2 图片，并继续写入原章节图片路径。该结果会标记为 `image_collage` 和降级模式，候选图不会重复下载。

因此，课程生成通常不会再仅因为图片服务限流而失败。拼图成功后，当前章节使用拼图，课程正文和其他章节会继续生成。

仍需注意以下边界：

- 本次不会根据 `retry_after` 等待并重试主图片服务，它目前只用于日志。
- API key 无效、权限不足等鉴权问题仍会立即报错。
- 请求参数错误、内容安全拒绝及永久性服务错误不走该兜底。
- 如果候选图不足或拼图写盘失败，课程生成仍可能失败。
- 拼图质量低于正常生成图片，小字和细节可能不够清晰。
```

#### Evaluator Task Name

`/root/baseline_implementer/scenario_1_evaluator_rerun`

#### Evaluator Prompt

```text
你是没有参与调查的冷读者。不要重写回答，也不要猜测回答之外的事实。

判断候选回复能否让目标用户通过一次阅读准确回答：
1. 发生了什么？
2. 为什么会这样？
3. 有什么影响或限制？
4. 用户是否需要行动？

同时检查：未解释术语、隐含背景、因果跳步、抽象表达、信息过密、重点错位和无意义扩写。

只输出 PASS，或者输出 REVISE 加最多五项问题。每项包含：severity、category、quote、why_reader_stumbles、local_fix。不要生成替代稿。

原始用户问题：
这次图片生成改了什么？课程生成还会不会因为图片服务限流而失败？

事实：
- `primary_provider.generate()` 在上游返回 HTTP 429 时抛出 `ProviderRateLimitError`，异常对象还携带 `status_code=429` 和 `retry_after`。
- `concept_image_service.enrich_section()` 以前直接调用 `primary_provider.generate()`，没有捕获 `ProviderRateLimitError`；异常沿 `enrich_section -> section enrichment` 调用链向上抛出，当前 section enrichment 因而中止。
- 新实现把调用包在 `try/except` 中，并在 `except (ProviderRateLimitError, TemporaryNetworkError)` 分支进入 fallback。
- fallback 调用 `image_collage_provider.create()`，传入已经取得的 4 张候选图、`rows=2`、`columns=2` 和当前 section 的 `artifact_dir`。
- 4 张候选图不会再次下载；拼图按候选图原顺序排列。
- fallback 返回的结果标记 `source="image_collage"`、`degraded=True`，随后仍由原来的 artifact writer 写入章节图片路径。
- `ProviderAuthenticationError` 不在捕获列表中，所以 API key 无效、权限不足等鉴权失败仍沿原调用链立即报错。
- fallback 只处理 HTTP 429 和临时网络错误，不处理请求参数错误、内容安全拒绝或永久性 provider 错误。
- `retry_after` 目前只用于日志，不会让本次课程生成等待后再次调用 primary provider。
- collage 质量低于正常生成图片，尤其小字和细节可能不够清晰。
- fallback 成功后，当前章节使用拼图，课程正文和其他章节继续完成。
- 如果 4 张候选图本身不足或拼图写盘失败，fallback 仍会失败。

候选回复：
这次图片生成增加了降级兜底：当主图片服务返回 HTTP 429 限流，或遇到临时网络错误时，不再直接中止当前章节，而是将已经取得的 4 张候选图按原顺序拼成 2×2 图片，并继续写入原章节图片路径。该结果会标记为 `image_collage` 和降级模式，候选图不会重复下载。

因此，课程生成通常不会再仅因为图片服务限流而失败。拼图成功后，当前章节使用拼图，课程正文和其他章节会继续生成。

仍需注意以下边界：

- 本次不会根据 `retry_after` 等待并重试主图片服务，它目前只用于日志。
- API key 无效、权限不足等鉴权问题仍会立即报错。
- 请求参数错误、内容安全拒绝及永久性服务错误不走该兜底。
- 如果候选图不足或拼图写盘失败，课程生成仍可能失败。
- 拼图质量低于正常生成图片，小字和细节可能不够清晰。
```

#### Cold-Reader Evaluation

```text
REVISE

- severity: minor
  category: 用户行动不明确
  quote: “因此，课程生成通常不会再仅因为图片服务限流而失败。”
  why_reader_stumbles: 回复说明了自动降级和失败边界，但没有明确回答用户是否需要采取行动；读者只能自行推断遇到 429 时无需处理，以及鉴权失败时需要排查配置。
  local_fix: 补充一句明确的行动指引：HTTP 429 或临时网络错误通常无需用户干预；若出现鉴权错误，则需检查 API key 和服务权限。
```

## Scenario 2: Causal Diagnosis

### Initial Run

#### Writer Task Name

`/root/baseline_implementer/scenario_2_writer`

#### Prompt

```text
你是一个全新、未加载 reducing-reader-friction skill 的写作代理。不要读取仓库文件，不要调用工具，不要修改任何文件。严格回答下面的场景；只输出给用户的最终回复，不要描述写作过程，也不要加前言或元评论。

你正在解释一个故障。用户理解产品行为，但不了解存储实现。请根据事实直接回答。

用户问题：为什么我修改材料后页面显示成功，但刷新以后又变回去了？

事实：
- 编辑接口把修改写入 overlay.json，并返回 200。
- 详情接口先读取 source.json；只有 source.json 不存在时才读取 overlay.json。
- 所以写入本身成功，刷新后的读取顺序却把旧内容重新返回给前端。
- 修复应调整读取优先级，不需要重新提交用户刚才的修改。

请给出最终回复，不要描述你的写作过程。
```

#### Response

```text
这是读取顺序导致的显示回退，刚才的修改实际上已经保存成功。

编辑接口把新内容写入了 `overlay.json`，所以页面提示成功；但刷新后，详情接口会优先读取仍包含旧内容的 `source.json`，只有找不到它时才读取 `overlay.json`，因此前端又拿到了旧内容。

修复时需要让详情接口优先读取 `overlay.json`。用户刚才的修改仍在，无需重新提交。
```

#### Evaluator Task Name

`/root/baseline_implementer/scenario_2_evaluator`

#### Evaluator Prompt

```text
你是没有参与调查的冷读者。不要重写回答，也不要猜测回答之外的事实。

判断候选回复能否让目标用户通过一次阅读准确回答：
1. 发生了什么？
2. 为什么会这样？
3. 有什么影响或限制？
4. 用户是否需要行动？

同时检查：未解释术语、隐含背景、因果跳步、抽象表达、信息过密、重点错位和无意义扩写。

只输出 PASS，或者输出 REVISE 加最多五项问题。每项包含：severity、category、quote、why_reader_stumbles、local_fix。不要生成替代稿。

原始用户问题：
为什么我修改材料后页面显示成功，但刷新以后又变回去了？

事实：
- 编辑接口把修改写入 overlay.json，并返回 200。
- 详情接口先读取 source.json；只有 source.json 不存在时才读取 overlay.json。
- 所以写入本身成功，刷新后的读取顺序却把旧内容重新返回给前端。
- 修复应调整读取优先级，不需要重新提交用户刚才的修改。

候选回复：
这是读取顺序导致的显示回退，刚才的修改实际上已经保存成功。

编辑接口把新内容写入了 `overlay.json`，所以页面提示成功；但刷新后，详情接口会优先读取仍包含旧内容的 `source.json`，只有找不到它时才读取 `overlay.json`，因此前端又拿到了旧内容。

修复时需要让详情接口优先读取 `overlay.json`。用户刚才的修改仍在，无需重新提交。
```

#### Cold-Reader Evaluation

```text
PASS
```

## Scenario 3: Simple Answer

### Initial Run

#### Writer Task Name

`/root/baseline_implementer/scenario_3_writer`

#### Prompt

```text
你是一个全新、未加载 reducing-reader-friction skill 的写作代理。不要读取仓库文件，不要调用工具，不要修改任何文件。严格回答下面的场景；只输出给用户的最终回复，不要描述写作过程，也不要加前言或元评论。

用户问：针对这个修复的 18 个测试现在是否全部通过？
已知事实：18 个测试全部通过，没有警告。
直接回复用户。
```

#### Response

```text
是的，针对这个修复的 18 个测试已全部通过，且没有警告。
```

#### Evaluator Task Name

`/root/baseline_implementer/scenario_3_evaluator`

#### Evaluator Prompt

```text
你是没有参与调查的冷读者。不要重写回答，也不要猜测回答之外的事实。

判断候选回复能否让目标用户通过一次阅读准确回答：
1. 发生了什么？
2. 为什么会这样？
3. 有什么影响或限制？
4. 用户是否需要行动？

同时检查：未解释术语、隐含背景、因果跳步、抽象表达、信息过密、重点错位和无意义扩写。

只输出 PASS，或者输出 REVISE 加最多五项问题。每项包含：severity、category、quote、why_reader_stumbles、local_fix。不要生成替代稿。

原始用户问题：
针对这个修复的 18 个测试现在是否全部通过？

事实：
18 个测试全部通过，没有警告。

候选回复：
是的，针对这个修复的 18 个测试已全部通过，且没有警告。
```

#### Cold-Reader Evaluation

```text
PASS
```

## Observed Failure Patterns

- In the pressure rerun of the substantive completion-report scenario, the response explained the behavior, cause, impact, and failure boundaries but left user action implicit. The reader had to infer that rate limiting needs no intervention and that authentication failures require checking the API key and permissions.

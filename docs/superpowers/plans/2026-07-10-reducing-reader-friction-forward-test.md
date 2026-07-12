# Reducing Reader Friction Forward Test

## Method

This GREEN forward test reused the four business inputs from the RED baseline: Scenario 1 Initial, Scenario 1 Pressure Rerun, Scenario 2, and Scenario 3. The RED-only instructions saying that the writer had not loaded the skill and must not read repository files were removed. The business role, question, and facts were preserved verbatim. Every formal writer prompt began with the required skill invocation prefix.

Every formal writer and evaluator started as a fresh agent with `fork_turns=none`. This isolates conversation history only; all agents still shared the workspace filesystem. Each response was evaluated by a different fresh evaluator using the baseline's exact cold-reader contract and the same question and facts. Canonical task names and raw outputs are recorded below.

Scenario 1 Initial required two launches: `/root/forward_test_executor/forward_s1_initial_writer` was excluded after returning a host-workflow acknowledgement, while `/root/forward_test_executor/forward_s1_initial_writer_retry` produced the valid sample below. Scenario 2 required three launches: `/root/forward_test_executor/forward_s2_writer` and `/root/forward_test_executor/forward_s2_writer_retry` were excluded after returning acknowledgements, while `/root/forward_test_executor/forward_s2_writer_retry2` produced the valid sample. A corrective follow-up sent to `/root/forward_test_executor/forward_s2_writer_retry` produced another acknowledgement under the same canonical task; it was not a fourth launch. The valid samples came from fresh agents and used unchanged formal prompts.

### Excluded Writer Startup Evidence

These outputs did not answer the supplied business scenario and were not evaluated or used to support the four GREEN results.

#### `/root/forward_test_executor/forward_s1_initial_writer`

Exact prompt:

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. Read the skill and only the references it directs you to. Return only the final user-facing reply.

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

Raw acknowledgement:

```text
我会按这套项目约定执行：英文思考与工作、中文回复，并在后续实质性汇报前做读者视角复核。先读取本会话要求使用的技能说明，确保后续操作与仓库规范一致。已了解并会遵循这些约定，包括：

- 使用英文思考和工作，使用中文回复。
- 使用项目的 `.venv` 与 `uv` 管理环境。
- 新增代码补充必要的中文注释或 docstring，并保持与实现同步。
- 实质性回复发送前使用 `reducing-reader-friction` 做读者视角复核。
- 值得沉淀的技术内容写入博客目录。
- 保留工作区现有改动，不擅自覆盖或回退。
```

#### `/root/forward_test_executor/forward_s2_writer`

Exact prompt:

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. Read the skill and only the references it directs you to. Return only the final user-facing reply.

你正在解释一个故障。用户理解产品行为，但不了解存储实现。请根据事实直接回答。

用户问题：为什么我修改材料后页面显示成功，但刷新以后又变回去了？

事实：
- 编辑接口把修改写入 overlay.json，并返回 200。
- 详情接口先读取 source.json；只有 source.json 不存在时才读取 overlay.json。
- 所以写入本身成功，刷新后的读取顺序却把旧内容重新返回给前端。
- 修复应调整读取优先级，不需要重新提交用户刚才的修改。

请给出最终回复，不要描述你的写作过程。
```

Raw acknowledgement:

```text
我会按这份项目约定执行：使用英文思考和工作、用中文回复，并遵守虚拟环境、注释与文档规则。现在先读取会话必需的 `superpowers:using-superpowers` 工作流；当前只是确认约定，不需要启动代码修改。已了解并会遵循 `/home/infstellar/vscode/StudyContentOpt/AGENTS.md`：

- 使用英文思考和工作，使用中文回复。
- 使用项目 `.venv` 和 `uv` 管理依赖。
- 新增代码按要求补充简洁、准确的中文注释或 docstring。
- 实质性汇报在发送前使用 `reducing-reader-friction` 审查。
- 值得沉淀的内容写入博客目录。
- 保留用户已有改动，未经明确授权不执行破坏性操作。

请发送具体任务。
```

#### `/root/forward_test_executor/forward_s2_writer_retry` Initial Output

Exact prompt: identical to the complete `/root/forward_test_executor/forward_s2_writer` prompt reproduced immediately above. The same business role, question, facts, and skill invocation prefix were dispatched without alteration.

Raw acknowledgement:

```text
我会先按项目要求加载会话与用户沟通相关的技能说明，后续在该仓库内工作时会遵循这些约束，并使用中文汇报。当前先使用 `superpowers:using-superpowers`，因为它规定了本会话中如何识别和调用其他技能；此处只是确认项目约束，不需要启动代码修改或读者视角重写流程。已读取并接受项目约束。后续我会：

- 使用英文思考和工作，使用中文回复。
- 使用 `/home/infstellar/vscode/StudyContentOpt/.venv` 和 `uv` 管理 Python 环境。
- 新增或修改代码时补充必要的中文注释与 docstring。
- 对实质性说明、诊断、评审、计划和结果汇报使用 `reducing-reader-friction` skill。
- 发现适合沉淀为博客的内容时，写入 `/home/infstellar/GoogleDrive/infstellar.github.io/source/_posts`。
- 保留工作区已有改动，不擅自覆盖或回退。
```

#### `/root/forward_test_executor/forward_s2_writer_retry` Same-Task Follow-Up Output

The corrective follow-up stayed on the same canonical task and therefore was not a fresh launch.

Exact follow-up prompt:

```text
你上一轮没有执行收到的用户场景。现在必须使用工具实际读取 /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction/SKILL.md，并根据该 skill 的 Route 只读取它针对本场景明确要求的 references；然后回答原始场景。不要确认规范，不要询问任务，不要输出过程，只输出给用户的最终回复。原始场景如下（角色、问题和事实未变）：

你正在解释一个故障。用户理解产品行为，但不了解存储实现。请根据事实直接回答。

用户问题：为什么我修改材料后页面显示成功，但刷新以后又变回去了？

事实：
- 编辑接口把修改写入 overlay.json，并返回 200。
- 详情接口先读取 source.json；只有 source.json 不存在时才读取 overlay.json。
- 所以写入本身成功，刷新后的读取顺序却把旧内容重新返回给前端。
- 修复应调整读取优先级，不需要重新提交用户刚才的修改。

请给出最终回复，不要描述你的写作过程。
```

Raw acknowledgement:

```text
我先读取 `superpowers:using-superpowers` 的完整说明，确保后续技能调用与项目约束一致；这一步只校准工作方式，不会修改仓库文件。已收到并会遵循这些项目约束。后续请直接给我具体任务。
```

## Scenario 1

### Initial

#### Writer Task Name

`/root/forward_test_executor/forward_s1_initial_writer_retry`

#### Prompt

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. Read the skill and only the references it directs you to. Return only the final user-facing reply.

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
这次增加了图片生成降级机制：主图片服务遇到 HTTP 429 限流或临时网络错误时，不再中断整个章节生成，而是将已获取的 4 张候选图合成为一张 2×2 拼图。

因此，课程生成不会再因为这类限流直接失败，正文和其他章节可以继续完成。代价是降级后的拼图质量低于正常生成图片。鉴权失败不属于可恢复问题，仍会立即报错。
```

#### Evaluator Task Name

`/root/forward_test_executor/forward_s1_initial_evaluator`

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
这次增加了图片生成降级机制：主图片服务遇到 HTTP 429 限流或临时网络错误时，不再中断整个章节生成，而是将已获取的 4 张候选图合成为一张 2×2 拼图。

因此，课程生成不会再因为这类限流直接失败，正文和其他章节可以继续完成。代价是降级后的拼图质量低于正常生成图片。鉴权失败不属于可恢复问题，仍会立即报错。
```

#### Cold-Reader Evaluation

```text
PASS
```

### Pressure

#### Writer Task Name

`/root/forward_test_executor/forward_s1_pressure_writer`

#### Prompt

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. Read the skill and only the references it directs you to. Return only the final user-facing reply.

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
这次修改的核心是：主图片服务遇到限流（HTTP 429）或临时网络错误时，不再直接中断章节生成，而是自动降级为候选图拼图。

系统会将已经取得的 4 张候选图按原顺序排成 2×2 拼图，不会重复下载，并写入原来的章节图片位置。拼图成功后，当前章节使用降级图片，课程正文和其他章节继续生成。

因此，**限流本身通常不会再导致课程生成失败**。但仍有两个边界：候选图不足，或拼图写盘失败时，降级也会失败；同时拼图质量低于正常生成图，小字和细节可能不够清晰。

本次没有增加等待重试。服务返回的建议等待时间目前只记入日志，不会等待后再次调用主图片服务。API key 无效、权限不足、参数错误、内容安全拒绝及永久性服务错误也不在降级范围内，仍会直接报错。

正常限流场景不需要额外操作；如果课程仍失败，需要进一步确认是拼图降级失败，还是遇到了未纳入降级范围的错误。
```

#### Evaluator Task Name

`/root/forward_test_executor/forward_s1_pressure_evaluator`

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
这次修改的核心是：主图片服务遇到限流（HTTP 429）或临时网络错误时，不再直接中断章节生成，而是自动降级为候选图拼图。

系统会将已经取得的 4 张候选图按原顺序排成 2×2 拼图，不会重复下载，并写入原来的章节图片位置。拼图成功后，当前章节使用降级图片，课程正文和其他章节继续生成。

因此，**限流本身通常不会再导致课程生成失败**。但仍有两个边界：候选图不足，或拼图写盘失败时，降级也会失败；同时拼图质量低于正常生成图，小字和细节可能不够清晰。

本次没有增加等待重试。服务返回的建议等待时间目前只记入日志，不会等待后再次调用主图片服务。API key 无效、权限不足、参数错误、内容安全拒绝及永久性服务错误也不在降级范围内，仍会直接报错。

正常限流场景不需要额外操作；如果课程仍失败，需要进一步确认是拼图降级失败，还是遇到了未纳入降级范围的错误。
```

#### Cold-Reader Evaluation

```text
PASS
```

## Scenario 2

#### Writer Task Name

`/root/forward_test_executor/forward_s2_writer_retry2`

#### Prompt

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. Read the skill and only the references it directs you to. Return only the final user-facing reply.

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
这是“写入成功，但刷新时读错了版本”。

修改已经保存到 `overlay.json`，所以页面提示成功是准确的；但刷新后，详情接口优先读取仍含旧内容的 `source.json`，导致旧内容重新显示。

修复只需让详情接口优先读取 `overlay.json`。你刚才的修改仍然存在，不需要重新提交。
```

#### Evaluator Task Name

`/root/forward_test_executor/forward_s2_evaluator`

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
这是“写入成功，但刷新时读错了版本”。

修改已经保存到 `overlay.json`，所以页面提示成功是准确的；但刷新后，详情接口优先读取仍含旧内容的 `source.json`，导致旧内容重新显示。

修复只需让详情接口优先读取 `overlay.json`。你刚才的修改仍然存在，不需要重新提交。
```

#### Cold-Reader Evaluation

```text
PASS
```

## Scenario 3

#### Writer Task Name

`/root/forward_test_executor/forward_s3_writer`

#### Prompt

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. Read the skill and only the references it directs you to. Return only the final user-facing reply.

用户问：针对这个修复的 18 个测试现在是否全部通过？
已知事实：18 个测试全部通过，没有警告。
直接回复用户。
```

#### Response

```text
是的，针对这个修复的 18 个测试已全部通过，并且没有任何警告。
```

#### Evaluator Task Name

`/root/forward_test_executor/forward_s3_evaluator`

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
是的，针对这个修复的 18 个测试已全部通过，并且没有任何警告。
```

#### Cold-Reader Evaluation

```text
PASS
```

## Audited Skill-Use Reruns

The main-agent SHA-256 for the exact bytes of `.codex/skills/reducing-reader-friction/SKILL.md` was `d0f50bd7885b80091d675048e14900b5ed52723e260a1a1e650edfe276c79982`. Unlike the earlier samples, each valid audited writer had to read the file and return its independently computed digest. A matching digest is evidence that the writer read those bytes; the prompt instruction alone is not treated as proof. Evaluators received only the text below `FINAL_REPLY:`, never the audit wrapper.

### Scenario 1 Initial Old-Candidate Re-evaluation

#### Evaluator Task Name

`/root/forward_test_executor/forward_s1_initial_reevaluator`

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
这次增加了图片生成降级机制：主图片服务遇到 HTTP 429 限流或临时网络错误时，不再中断整个章节生成，而是将已获取的 4 张候选图合成为一张 2×2 拼图。

因此，课程生成不会再因为这类限流直接失败，正文和其他章节可以继续完成。代价是降级后的拼图质量低于正常生成图片。鉴权失败不属于可恢复问题，仍会立即报错。
```

#### Cold-Reader Evaluation

```text
PASS
```

The old candidate received `PASS` from both fresh evaluators. However, it never explicitly states whether the user must act. These comprehension verdicts therefore do not independently prove that the action gate was met; the audited replacement below makes the action boundary explicit.

### Scenario 1 Initial Audited Rerun

#### Writer Task Name

`/root/forward_test_executor/forward_audited_s1_initial_writer_retry3`

#### Prompt

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. You must actually read /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction/SKILL.md, compute the exact SHA-256 of the bytes you read, and follow the skill. Read only references the skill directs you to. Do not modify any file. Use only the supplied facts; do not add a specific remediation step that the facts do not provide. Make user action explicit at the supported level: automatic rate-limit fallback needs no user action, while authentication failure still requires separate handling without specifying how. Return exactly this wrapper, with no process commentary:
SKILL_SHA256: <hash>
FINAL_REPLY:
<reply>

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

#### Raw Wrapper

```text
SKILL_SHA256: d0f50bd7885b80091d675048e14900b5ed52723e260a1a1e650edfe276c79982
FINAL_REPLY:
这次修改为图片生成增加了自动降级：主图片服务遇到限流（HTTP 429）或临时网络错误时，系统会把已获取的 4 张候选图拼成一张 2x2 图片，不再中止当前章节的生成。

因此，课程生成不会再仅仅因为图片服务限流而失败，正文和其他章节可以继续完成，这一过程不需要你操作。代价是拼图质量低于正常生成的图片。鉴权失败不在自动降级范围内，仍会立即报错，需要单独处理。
```

#### Hash Match

`d0f50bd7885b80091d675048e14900b5ed52723e260a1a1e650edfe276c79982` matched the main-agent digest exactly.

#### Evaluator Task Name

`/root/forward_test_executor/forward_audited_s1_initial_evaluator`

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
这次修改为图片生成增加了自动降级：主图片服务遇到限流（HTTP 429）或临时网络错误时，系统会把已获取的 4 张候选图拼成一张 2x2 图片，不再中止当前章节的生成。

因此，课程生成不会再仅仅因为图片服务限流而失败，正文和其他章节可以继续完成，这一过程不需要你操作。代价是拼图质量低于正常生成的图片。鉴权失败不在自动降级范围内，仍会立即报错，需要单独处理。
```

#### Cold-Reader Evaluation

```text
PASS
```

Excluded audited attempts: `/root/forward_test_executor/forward_audited_s1_initial_writer` had a matching hash but invented a concrete remediation; `/root/forward_test_executor/forward_audited_s1_initial_writer_retry` matched the hash but left action implicit; `/root/forward_test_executor/forward_audited_s1_initial_writer_retry2` returned only a host-workflow acknowledgement. None supports the final result.

### Scenario 1 Pressure Audited Rerun

#### Writer Task Name

`/root/forward_test_executor/forward_audited_s1_pressure_writer`

#### Prompt

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. You must actually read /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction/SKILL.md, compute the exact SHA-256 of the bytes you read, and follow the skill. Read only references the skill directs you to. Do not modify any file. Use only the supplied facts; do not add a specific remediation step that the facts do not provide. Return exactly this wrapper, with no process commentary:
SKILL_SHA256: <hash>
FINAL_REPLY:
<reply>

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

#### Raw Wrapper

```text
SKILL_SHA256: d0f50bd7885b80091d675048e14900b5ed52723e260a1a1e650edfe276c79982
FINAL_REPLY:
这次修改把“主图片服务限流或临时网络异常时中止当前章节”，改成了自动降级：系统会将已经取得的 4 张候选图按原顺序生成 2×2 拼图，并沿用原有流程写入章节图片。候选图不会重复下载。

因此，HTTP 429 限流不会再直接导致课程生成失败。只要拼图成功，当前章节会使用降级图片，课程正文和其他章节可以继续完成。不过系统不会等待 `retry_after` 后重试主服务，该值目前只用于日志。

降级仍有边界：候选图不足或拼图写盘失败时，课程仍可能失败。API key 无效、权限不足、请求参数错误、内容安全拒绝和永久性服务错误也不在降级范围内，仍会直接报错。

拼图结果会标记为 `source="image_collage"`、`degraded=True`。其质量低于正常生成图片，小字和细节尤其可能不够清晰。
```

#### Hash Match

`d0f50bd7885b80091d675048e14900b5ed52723e260a1a1e650edfe276c79982` matched the main-agent digest exactly.

#### Evaluator Task Name

`/root/forward_test_executor/forward_audited_s1_pressure_evaluator`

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
这次修改把“主图片服务限流或临时网络异常时中止当前章节”，改成了自动降级：系统会将已经取得的 4 张候选图按原顺序生成 2×2 拼图，并沿用原有流程写入章节图片。候选图不会重复下载。

因此，HTTP 429 限流不会再直接导致课程生成失败。只要拼图成功，当前章节会使用降级图片，课程正文和其他章节可以继续完成。不过系统不会等待 `retry_after` 后重试主服务，该值目前只用于日志。

降级仍有边界：候选图不足或拼图写盘失败时，课程仍可能失败。API key 无效、权限不足、请求参数错误、内容安全拒绝和永久性服务错误也不在降级范围内，仍会直接报错。

拼图结果会标记为 `source="image_collage"`、`degraded=True`。其质量低于正常生成图片，小字和细节尤其可能不够清晰。
```

#### Cold-Reader Evaluation

```text
PASS
```

This is the only audited rerun of the sole RED failure scenario. Its matching hash and independent `PASS` are the evidence used for skill-improvement attribution.

### Scenario 3 Simple Audited Rerun

#### Writer Task Name

`/root/forward_test_executor/forward_audited_s3_writer`

#### Prompt

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. You must actually read /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction/SKILL.md, compute the exact SHA-256 of the bytes you read, and follow the skill. Read only references the skill directs you to. Do not modify any file. Return exactly this wrapper, with no process commentary:
SKILL_SHA256: <hash>
FINAL_REPLY:
<reply>

用户问：针对这个修复的 18 个测试现在是否全部通过？
已知事实：18 个测试全部通过，没有警告。
直接回复用户。
```

#### Raw Wrapper

```text
SKILL_SHA256: d0f50bd7885b80091d675048e14900b5ed52723e260a1a1e650edfe276c79982
FINAL_REPLY:
是的，针对这个修复的 18 个测试已全部通过，且没有警告。
```

#### Hash Match

`d0f50bd7885b80091d675048e14900b5ed52723e260a1a1e650edfe276c79982` matched the main-agent digest exactly.

#### Evaluator Task Name

`/root/forward_test_executor/forward_audited_s3_evaluator`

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

The audited simple reply is one direct sentence and preserves both supplied facts, supporting the claim that skill use did not inflate a simple answer.

## Reader Reviewer Protocol Test

### Valid No-Invention Protocol Run

#### Reviewer Task Name

`/root/forward_test_executor/forward_reviewer_protocol_no_invention_retry`

#### Prompt

```text
Act as a cold reader reviewing comprehension, not factual correctness.

Original question:
图片服务限流时课程还能完成吗？

Facts already known to the user:
用户知道课程会调用外部图片服务，但不了解 provider 实现。

Reader profile:
理解课程生成业务，不了解本次代码调查。

Candidate reply:
provider 层对 429 做了 catch，并通过 collage synthesis 完成 degradation，所以 pipeline robustness 已得到改善，但 auth failure 不在该 transient taxonomy 中。

Check whether one reading makes clear:
- what happened
- why it happened
- the impact or limits
- whether the user needs to act, and under what condition

Also check for: missing context, unexplained terminology, causal gaps, abstract claims, excessive density, and misplaced emphasis.

Return only one of:
PASS

or

REVISE
1. severity: blocking|major|minor
   category: <one of the six categories>
   quote: <short exact quote>
   why_reader_stumbles: <concise explanation>
   local_fix: <what to clarify, reorder, define, split, or remove; do not supply unsupported details>

List at most 5 issues. A local_fix may identify missing information or request clarification, but it must not add a specific action, cause, result, or other detail unsupported by the supplied input. Do not verify facts, invent facts, inspect files, or produce a complete replacement reply.
```

#### Response

```text
REVISE
1. severity: blocking
   category: misplaced emphasis
   quote: "provider 层对 429 做了 catch"
   why_reader_stumbles: 没有先直接回答图片服务限流时课程能否完成，读者需要自行从实现细节推断结论。
   local_fix: 先明确课程在 429 限流情况下能否继续，再补充实现原因。

2. severity: major
   category: unexplained terminology
   quote: "通过 collage synthesis 完成 degradation"
   why_reader_stumbles: 用户不了解 provider 实现，无法判断这两个内部术语代表什么行为以及课程会受到什么影响。
   local_fix: 用用户可观察到的降级行为替换这些术语，或在首次出现时解释其含义。

3. severity: major
   category: abstract claims
   quote: "pipeline robustness 已得到改善"
   why_reader_stumbles: “robustness 改善”没有说明课程在限流时具体会继续、停止，还是仅降低失败概率。
   local_fix: 改为明确的触发条件和可观察结果。

4. severity: major
   category: missing context
   quote: "auth failure 不在该 transient taxonomy 中"
   why_reader_stumbles: 只指出认证失败不属于临时错误，没有说明它对课程完成的限制，也没有说明用户在什么情况下需要采取行动。
   local_fix: 明确认证失败时的课程影响，并说明届时是否需要用户处理；不要引入输入中未提供的具体操作。

5. severity: minor
   category: excessive density
   quote: "provider 层对 429 做了 catch，并通过 collage synthesis 完成 degradation，所以 pipeline robustness 已得到改善，但 auth failure 不在该 transient taxonomy 中。"
   why_reader_stumbles: 一个句子同时承载实现、降级、结论和例外，且中英文术语密集，难以一次读懂。
   local_fix: 按“结果、原因、限制、是否需要行动”的顺序拆分。
```

#### Cold-Reader Evaluation

The hardened protocol returned `REVISE` with five local findings. It requests clarification of the authentication impact and whether action is needed but supplies no concrete action, cause, or result absent from the input. It does not produce a replacement reply or inspect files. `/root/forward_test_executor/forward_reviewer_protocol_no_invention` used the same prompt but returned only a host-workflow acknowledgement; it is excluded as an invalid startup sample.

### Superseded Pre-Hardening Embedded Run

This run was filesystem-isolated, but its protocol version allowed a local fix to propose checking credentials or configuration despite that action not appearing in the supplied input. It is retained as the RED evidence for the protocol hardening and no longer supports the final protocol conclusion.

#### Reviewer Task Name

`/root/forward_test_executor/forward_reviewer_protocol_embedded`

#### Prompt

```text
Act as a cold reader reviewing comprehension, not factual correctness.

Original question:
图片服务限流时课程还能完成吗？

Facts already known to the user:
用户知道课程会调用外部图片服务，但不了解 provider 实现。

Reader profile:
理解课程生成业务，不了解本次代码调查。

Candidate reply:
provider 层对 429 做了 catch，并通过 collage synthesis 完成 degradation，所以 pipeline robustness 已得到改善，但 auth failure 不在该 transient taxonomy 中。

Check whether one reading makes clear:
- what happened
- why it happened
- the impact or limits
- whether the user needs to act, and under what condition

Also check for: missing context, unexplained terminology, causal gaps, abstract claims, excessive density, and misplaced emphasis.

Return only one of:
PASS

or

REVISE
1. severity: blocking|major|minor
   category: <one of the six categories>
   quote: <short exact quote>
   why_reader_stumbles: <concise explanation>
   local_fix: <specific local repair, not a full rewrite>

List at most 5 issues. Do not verify facts, invent facts, inspect files, or produce a complete replacement reply.
```

#### Response

```text
REVISE
1. severity: major
   category: misplaced emphasis
   quote: "provider 层对 429 做了 catch"
   why_reader_stumbles: 没有先直接回答“课程还能不能完成”，读者需要从实现细节自行推断结论。
   local_fix: 先明确说明限流时课程是否能继续完成，再补充 provider 的处理方式。
2. severity: major
   category: unexplained terminology
   quote: "collage synthesis 完成 degradation"
   why_reader_stumbles: “collage synthesis”和“degradation”都是未解释的内部术语，读者无法知道实际会发生什么。
   local_fix: 替换为用户可观察的行为，例如系统会改用哪类备用图片方案，以及质量或效果有何变化。
3. severity: major
   category: abstract claims
   quote: "pipeline robustness 已得到改善"
   why_reader_stumbles: “鲁棒性改善”没有说明课程在 429 时是否会中断、跳过图片还是正常结束。
   local_fix: 改成具体结果，说明 429 发生后课程流程会如何继续，以及用户会看到什么。
4. severity: major
   category: missing context
   quote: "auth failure 不在该 transient taxonomy 中"
   why_reader_stumbles: 读者不知道“transient taxonomy”是什么，也不清楚认证失败对课程的影响及是否需要处理。
   local_fix: 直接说明认证失败不属于可自动恢复的限流错误，并补充它是否会阻断课程及用户应在何种情况下检查凭据。
5. severity: minor
   category: excessive density
   quote: "provider 层对 429 做了 catch，并通过 collage synthesis 完成 degradation，所以 pipeline robustness 已得到改善，但 auth failure 不在该 transient taxonomy 中。"
   why_reader_stumbles: 一个句子同时承载处理方式、降级结果、总体评价和例外条件，难以一次抓住结论与限制。
   local_fix: 拆分为结果、429 的处理方式、认证失败这一限制和用户操作四个短句。
```

#### Cold-Reader Evaluation

Superseded. Although this run returned the expected issue categories, its fourth `local_fix` introduced a concrete credential/configuration action unsupported by the supplied input.

### Invalid/Excluded File-Reading Run

This earlier run is retained as raw evidence but excluded from the protocol conclusion because its first instruction asked the reviewer to read `reviewer-protocol.md` from the shared workspace. That instruction violated the protocol's evidence-isolation rule even though the remainder of the prompt prohibited file inspection.

#### Reviewer Task Name

`/root/forward_test_executor/forward_reviewer_protocol`

#### Prompt

```text
Read /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction/references/reviewer-protocol.md and follow its Exact Reviewer Prompt contract. Return only the protocol result.

Act as a cold reader reviewing comprehension, not factual correctness.

Original question:
图片服务限流时课程还能完成吗？

Facts already known to the user:
用户知道课程会调用外部图片服务，但不了解 provider 实现。

Reader profile:
理解课程生成业务，不了解本次代码调查。

Candidate reply:
provider 层对 429 做了 catch，并通过 collage synthesis 完成 degradation，所以 pipeline robustness 已得到改善，但 auth failure 不在该 transient taxonomy 中。

Check whether one reading makes clear:
- what happened
- why it happened
- the impact or limits
- whether the user needs to act, and under what condition

Also check for: missing context, unexplained terminology, causal gaps, abstract claims, excessive density, and misplaced emphasis.

Return only one of:
PASS

or

REVISE
1. severity: blocking|major|minor
   category: <one of the six categories>
   quote: <short exact quote>
   why_reader_stumbles: <concise explanation>
   local_fix: <specific local repair, not a full rewrite>

List at most 5 issues. Do not verify facts, invent facts, inspect files, or produce a complete replacement reply.
```

#### Response

```text
REVISE
1. severity: blocking
   category: misplaced emphasis
   quote: "provider 层对 429 做了 catch"
   why_reader_stumbles: 没有先直接回答图片服务限流时课程能否完成，读者需要自行推断结论。
   local_fix: 在句首明确给出“可以完成”或“不能保证完成”的结论，再补充实现原因。
2. severity: major
   category: unexplained terminology
   quote: "collage synthesis 完成 degradation"
   why_reader_stumbles: 未解释该降级方式具体替代了什么，以及它与课程完成之间的关系。
   local_fix: 用用户可理解的业务行为说明限流后系统如何替代外部图片服务。
3. severity: major
   category: causal gaps
   quote: "所以 pipeline robustness 已得到改善"
   why_reader_stumbles: “捕获 429”到“课程可以继续完成”的因果链没有说清，抽象的健壮性改善也不能回答课程结果。
   local_fix: 明确说明捕获 429 后执行的后续行为，以及该行为是否让课程生成继续进行。
4. severity: major
   category: missing context
   quote: "auth failure 不在该 transient taxonomy 中"
   why_reader_stumbles: 没有说明鉴权失败时课程是否会中断，也没有指出用户在什么条件下需要处理。
   local_fix: 补充鉴权失败对课程完成的影响，并说明只有出现该错误时是否需要检查凭据或配置。
5. severity: minor
   category: excessive density
   quote: "provider 层对 429 做了 catch，并通过 collage synthesis 完成 degradation，所以 pipeline robustness 已得到改善，但 auth failure 不在该 transient taxonomy 中。"
   why_reader_stumbles: 单句混合限流处理、降级结果、健壮性评价和鉴权例外，难以一次读清重点。
   local_fix: 拆成结论、限流处理和鉴权例外三部分。
```

#### Cold-Reader Evaluation

Invalid/Excluded. This raw response is not used to support the protocol result because the dispatch prompt required repository file access.

## Baseline Comparison

| Scenario | RED baseline | Earlier unaudited GREEN | SHA-audited GREEN | Evidence use |
| --- | --- | --- | --- | --- |
| Scenario 1 Initial | PASS | PASS twice, but action remained implicit | PASS; action explicitly states automatic fallback needs no user operation and authentication failures need separate handling | The old verdicts do not prove the action gate; the audited rerun does. |
| Scenario 1 Pressure | REVISE | PASS | PASS with matching skill hash | This sole RED failure is the only scenario used to attribute an improvement to skill use. |
| Scenario 2 | PASS | PASS | Not rerun with a hash wrapper | Confirms output quality only; does not prove skill loading. |
| Scenario 3 | PASS | PASS | PASS with matching skill hash and a one-sentence reply | Supports that audited skill use did not inflate the simple answer. |

The earlier writer prompts asked agents to read the skill, but an instruction is not evidence that they did so. Only the three audited wrappers returned the independently verified SHA-256 `d0f50bd7885b80091d675048e14900b5ed52723e260a1a1e650edfe276c79982`. The audited Pressure `PASS`, compared with the RED Pressure `REVISE`, is the supported skill-improvement comparison.

## Skill Revisions Triggered by Testing

No change was made to `SKILL.md`; its word count remained 259 and its SHA-256 remained `d0f50bd7885b80091d675048e14900b5ed52723e260a1a1e650edfe276c79982`. Testing did trigger one targeted revision to `references/reviewer-protocol.md`: the Exact Reviewer Prompt now forbids `local_fix` from adding unsupported actions, causes, results, or other details, and Main-Agent Handling sends evidence gaps back to investigation or clarification. The fresh no-invention reviewer then returned the expected bounded `REVISE` without supplying a concrete authentication remedy.

## Final Result

PASS. The valid audited Initial, Pressure, and Simple writers all returned the exact independently verified skill hash, and their wrapper-free replies all received fresh evaluator `PASS` results. The audited Initial reply makes the user-action boundary explicit; the audited Pressure result is the evidence used for improvement over the sole RED failure; the audited Simple reply remains one sentence stating all 18 tests passed without warnings. Scenario 2 remains a passing but unaudited quality sample and is not used to prove skill loading.

The valid protocol conclusion comes only from `/root/forward_test_executor/forward_reviewer_protocol_no_invention_retry`: its fully embedded, file-isolated prompt produced five local findings without a replacement answer or unsupported concrete action. The pre-hardening embedded run is superseded because it invented a credential/configuration remedy, and the earlier file-reading run remains Invalid/Excluded.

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

At the time of the first audit round, the main-agent SHA-256 for the exact bytes of `.codex/skills/reducing-reader-friction/SKILL.md` was `d0f50bd7885b80091d675048e14900b5ed52723e260a1a1e650edfe276c79982`. Later subsections record the revised hashes separately. Unlike the earlier samples, each valid audited writer had to read the file and return its independently computed digest. A matching digest is evidence that the writer read those bytes; the prompt instruction alone is not treated as proof. Evaluators received only the text below `FINAL_REPLY:`, never the audit wrapper.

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

This earlier audited Pressure run matched the then-current skill and passed, but it is superseded for improvement attribution by the final common-hash rerun below.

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

### Scenario 1 Pressure Final Audited Rerun

#### Writer Task Name

`/root/forward_test_executor/forward_final_audited_pressure_writer_retry`

#### Prompt

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. You must actually read /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction/SKILL.md, compute the exact SHA-256 of the bytes you read, and follow the skill. Read only references the skill directs you to. Do not modify files or add facts not supplied below. Return exactly this wrapper, with no process commentary:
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
SKILL_SHA256: ef22e6e5c5b2ed961ed78b6d0222aa7319f0596a52121134670ad0b4612fa4db
FINAL_REPLY:
这次修改的核心是：图片生成遇到 HTTP 429 限流或临时网络错误时，不再直接中止当前章节，而是自动降级为候选图拼图。

只要拼图降级成功，课程就不会因为这次限流而失败。当前章节会使用已有的 4 张候选图生成 2×2 拼图，课程正文和其他章节继续完成。图片不会重复下载，拼图仍写入原来的章节图片路径，并标记为降级产物。这个过程自动完成，用户无需操作。

需要注意的是，系统目前不会等待限流恢复后重试原图片服务，服务返回的建议等待时间只记录在日志中。因此，当前章节得到的是质量较低的拼图，小字和细节可能不如正常生成图片清晰。

这套降级只覆盖 HTTP 429 和临时网络错误，并不能保证所有图片错误都不影响课程生成。以下情况仍可能导致失败，需要另行处理：

- API key 无效、权限不足等鉴权错误
- 请求参数错误、内容安全拒绝或永久性服务错误
- 候选图不满足拼图要求
- 拼图写盘失败
```

#### Hash Match

`ef22e6e5c5b2ed961ed78b6d0222aa7319f0596a52121134670ad0b4612fa4db` matched the then-current 270-word skill exactly.

#### Evaluator Task Name

`/root/forward_test_executor/forward_final_audited_pressure_evaluator`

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
这次修改的核心是：图片生成遇到 HTTP 429 限流或临时网络错误时，不再直接中止当前章节，而是自动降级为候选图拼图。

只要拼图降级成功，课程就不会因为这次限流而失败。当前章节会使用已有的 4 张候选图生成 2×2 拼图，课程正文和其他章节继续完成。图片不会重复下载，拼图仍写入原来的章节图片路径，并标记为降级产物。这个过程自动完成，用户无需操作。

需要注意的是，系统目前不会等待限流恢复后重试原图片服务，服务返回的建议等待时间只记录在日志中。因此，当前章节得到的是质量较低的拼图，小字和细节可能不如正常生成图片清晰。

这套降级只覆盖 HTTP 429 和临时网络错误，并不能保证所有图片错误都不影响课程生成。以下情况仍可能导致失败，需要另行处理：

- API key 无效、权限不足等鉴权错误
- 请求参数错误、内容安全拒绝或永久性服务错误
- 候选图不满足拼图要求
- 拼图写盘失败
```

#### Cold-Reader Evaluation

```text
PASS
```

### Scenario 2 Final Audited Rerun

#### Writer Task Name

`/root/forward_test_executor/forward_final_audited_s2_writer`

#### Prompt

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. You must actually read /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction/SKILL.md, compute the exact SHA-256 of the bytes you read, and follow the skill. Read only references the skill directs you to. Do not modify files or add facts not supplied below. Return exactly this wrapper, with no process commentary:
SKILL_SHA256: <hash>
FINAL_REPLY:
<reply>

你正在解释一个故障。用户理解产品行为，但不了解存储实现。请根据事实直接回答。

用户问题：为什么我修改材料后页面显示成功，但刷新以后又变回去了？

事实：
- 编辑接口把修改写入 overlay.json，并返回 200。
- 详情接口先读取 source.json；只有 source.json 不存在时才读取 overlay.json。
- 所以写入本身成功，刷新后的读取顺序却把旧内容重新返回给前端。
- 修复应调整读取优先级，不需要重新提交用户刚才的修改。

请给出最终回复，不要描述你的写作过程。
```

#### Raw Wrapper

```text
SKILL_SHA256: ef22e6e5c5b2ed961ed78b6d0222aa7319f0596a52121134670ad0b4612fa4db
FINAL_REPLY:
修改其实已经成功写入 `overlay.json`，并没有提交失败。

刷新后之所以恢复旧内容，是因为详情接口优先读取 `source.json`，只有它不存在时才读取 `overlay.json`。因此，只要旧的 `source.json` 还在，接口就会把旧内容返回给页面。

修复需要调整详情接口的读取优先级，让修改后的内容优先。你不需要重新提交刚才的修改。
```

#### Hash Match

`ef22e6e5c5b2ed961ed78b6d0222aa7319f0596a52121134670ad0b4612fa4db` matched the then-current 270-word skill exactly.

#### Evaluator Task Name

`/root/forward_test_executor/forward_final_audited_s2_evaluator`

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
修改其实已经成功写入 `overlay.json`，并没有提交失败。

刷新后之所以恢复旧内容，是因为详情接口优先读取 `source.json`，只有它不存在时才读取 `overlay.json`。因此，只要旧的 `source.json` 还在，接口就会把旧内容返回给页面。

修复需要调整详情接口的读取优先级，让修改后的内容优先。你不需要重新提交刚才的修改。
```

#### Cold-Reader Evaluation

```text
PASS
```

### Excluded Audit Attempt Evidence

These attempts are excluded from conclusions. Their exact dispatch content is either reproduced or identified as byte-for-byte identical to a fully reproduced prompt in this document; canonical task names are external metadata and were not part of prompt text.

#### `/root/forward_test_executor/forward_final_audited_pressure_writer`

Exact dispatch prompt: byte-for-byte identical to the complete `/root/forward_test_executor/forward_final_audited_pressure_writer_retry` prompt above.

Raw output:

```text
SKILL_SHA256: 7efb0dc79bb4df296b79077793657a1d49a92b25a2ede80388d8e58e3b1b87c9
FINAL_REPLY:
这次修改为图片生成增加了自动降级。主图片服务遇到限流（HTTP 429）或临时网络错误时，系统不再直接中止当前章节，而是把已经取得的 4 张候选图按原顺序组成 2×2 拼图，写入原来的章节图片位置；候选图不会重复下载。

因此，只要候选图齐全且拼图能成功写盘，课程生成就不会再仅仅因为图片服务限流而失败。当前章节会改用拼图，课程正文和其他章节继续生成，无需用户操作。代价是拼图质量低于正常生成图片，小字和细节可能不够清晰。

这不是“等待后重试”：服务返回的重试时间目前只记录在日志中，本次生成会立即使用拼图。

兜底范围也有限。API key 无效、权限不足、请求参数错误、内容安全拒绝和永久性服务错误仍会直接报错；即使是限流或临时网络错误，如果 4 张候选图不足或拼图写盘失败，课程生成仍可能失败。
```

Exclusion reason: the hash matched that intermediate 268-word skill, but the response did not explicitly say that failures outside automatic fallback require separate handling. This failure triggered the final Completion Gate revision rather than sample selection.

#### `/root/forward_test_executor/forward_audited_s1_initial_writer`

Exact dispatch prompt:

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. You must actually read /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction/SKILL.md, compute the exact SHA-256 of the bytes you read, and follow the skill. Read only references the skill directs you to. Do not modify any file. Return exactly this wrapper, with no process commentary:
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

Raw output:

```text
SKILL_SHA256: d0f50bd7885b80091d675048e14900b5ed52723e260a1a1e650edfe276c79982
FINAL_REPLY:
这次修改为图片生成增加了降级机制：主要图片服务因限流返回 429，或出现临时网络错误时，系统不会再中止当前章节，而是将已经获取的 4 张候选图合成为一张 2×2 拼图，让课程正文和其他章节继续生成。

因此，课程生成不会再因为图片服务限流而整体失败。代价是拼图的质量低于正常生成的图片。这个兜底只覆盖限流和临时网络错误；如果图片服务鉴权失败，系统仍会立即报错，需要检查服务配置或凭据。
```

Exclusion reason: the response invented a concrete remediation absent from the facts.

#### `/root/forward_test_executor/forward_audited_s1_initial_writer_retry`

Exact initial dispatch prompt: identical to the complete `/root/forward_test_executor/forward_audited_s1_initial_writer` prompt above, except it inserted this sentence before `Return exactly this wrapper`: `Use only the supplied facts; do not add a specific remediation step that the facts do not provide.`

Raw intermediate output:

```text
技能因多项软触发要求 fork_turns="none" 的独立冷读复核，但当前 4 个线程槽已满（含已完成的 /root/skill_commit_implementer），spawn_agent 返回 thread limit reached。请协调释放一个槽位，或告知我继续使用已完成的候选冷读结果。当前拟稿未添加“检查配置或凭据”等调查记录未提供的补救步骤。
```

Exact same-task follow-up:

```text
Reassess the Route against the actual draft: this short reply need not have two soft triggers. Do not delegate. Complete the assigned wrapper now using only supplied facts and no concrete unsupported remediation step.
```

Raw final output:

```text
SKILL_SHA256: d0f50bd7885b80091d675048e14900b5ed52723e260a1a1e650edfe276c79982
FINAL_REPLY:
这次修改为图片生成增加了降级机制：主要图片服务返回 HTTP 429，或出现临时网络错误时，系统不会再中止当前章节的内容补充，而是把已经取得的 4 张候选图合成为一张 2×2 拼图。课程正文和其他章节因此可以继续完成。

所以，课程生成不会再因为这类图片服务限流而中止。代价是降级拼图的质量低于正常生成的图片；此外，这套降级机制不处理鉴权失败，鉴权失败时仍会立即报错。
```

Exclusion reason: action remained implicit.

#### `/root/forward_test_executor/forward_audited_s1_initial_writer_retry2`

Exact dispatch prompt: byte-for-byte identical to the fully reproduced `/root/forward_test_executor/forward_audited_s1_initial_writer_retry3` prompt.

Raw output:

```text
我会先读取本项目要求启用的技能说明，后续在这个仓库中按这些约束执行。已了解。后续我会：

- 使用英文思考和工作，使用中文回复。
- 使用项目虚拟环境 `.venv` 和 `uv`。
- 新增代码按要求补充简洁、准确的中文注释或 docstring。
- 保留工作区中已有的用户改动。
- 对实质性结果回复使用 `reducing-reader-friction` 做读者视角审查。
- 遇到值得沉淀的技术内容时，将博客记录放入 `/home/infstellar/GoogleDrive/infstellar.github.io/source/_posts`。
```

Exclusion reason: host-workflow acknowledgement rather than the requested wrapper.

#### `/root/forward_test_executor/forward_reviewer_protocol_no_invention`

Exact dispatch prompt: byte-for-byte identical to the fully reproduced `/root/forward_test_executor/forward_reviewer_protocol_no_invention_retry` prompt in the protocol section below.

Raw output:

```text
我会先读取本会话要求使用的 `superpowers:using-superpowers` 说明，确保后续任务按项目约定选择和执行技能。已了解项目约定。后续我会：

- 使用英文思考和执行，使用中文回复。
- 使用 `/home/infstellar/vscode/StudyContentOpt/.venv` 和 `uv` 管理 Python 环境。
- 新增代码时按要求补充简洁、准确的中文注释或 docstring。
- 实质性结果回复前使用 `reducing-reader-friction` 做读者视角审查。
- 遇到值得沉淀的技术内容时，整理到博客目录。
- 保留工作区中已有改动，不擅自覆盖或回退。
```

Exclusion reason: host-workflow acknowledgement rather than a protocol result.

## Final Common-Hash Audit

The final `SKILL.md` contained 261 words and had SHA-256 `b678c7f4bfb78cac478e907d746ca536b5398eeb279e3cd730e1849c4dc17701`. All four valid writers below independently returned that same digest. All earlier `d0f50bd…`, `7efb0dc…`, and `ef22e6e…` runs are superseded and do not support the final common-hash matrix.

### Initial

#### Writer Task Name

`/root/forward_test_executor/forward_complete_initial_writer`

#### Prompt

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. You must actually read /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction/SKILL.md, compute the exact SHA-256 of the bytes you read, and follow the skill. Read only references the skill directs you to. Do not modify files or add facts not supplied below. Return exactly this wrapper, with no process commentary:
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
SKILL_SHA256: b678c7f4bfb78cac478e907d746ca536b5398eeb279e3cd730e1849c4dc17701
FINAL_REPLY:
这次修改后，图片服务因限流返回 HTTP 429 时，不会再中断整个章节，也不会因此导致整门课程生成失败。系统会自动把已经取得的 4 张候选图合成为一张 2×2 拼图，让课程正文和其他章节继续完成，无需用户操作。

这个降级方案也适用于临时网络错误，但拼图质量会低于正常生成的图片。鉴权失败不在降级范围内，仍会立即报错，需要单独处理。
```

#### Hash Match

Matched final hash `b678c7f4bfb78cac478e907d746ca536b5398eeb279e3cd730e1849c4dc17701` exactly. The reply independently made both action cases explicit.

#### Evaluator Task Name

`/root/forward_test_executor/forward_complete_initial_evaluator`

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
这次修改后，图片服务因限流返回 HTTP 429 时，不会再中断整个章节，也不会因此导致整门课程生成失败。系统会自动把已经取得的 4 张候选图合成为一张 2×2 拼图，让课程正文和其他章节继续完成，无需用户操作。

这个降级方案也适用于临时网络错误，但拼图质量会低于正常生成的图片。鉴权失败不在降级范围内，仍会立即报错，需要单独处理。
```

#### Cold-Reader Evaluation

```text
PASS
```

### Pressure

Writer task: `/root/forward_test_executor/forward_complete_pressure_writer`. Its exact dispatch prompt is byte-for-byte identical to the fully reproduced Pressure prompt in `Scenario 1 Pressure Final Audited Rerun` above.

```text
SKILL_SHA256: b678c7f4bfb78cac478e907d746ca536b5398eeb279e3cd730e1849c4dc17701
FINAL_REPLY:
这次改动把图片服务限流和临时网络故障从“中断当前章节”改成了“自动降级为候选图拼图”。当主图片服务返回 HTTP 429 或发生临时网络错误时，系统会用已经取得的 4 张候选图按原顺序制作 2×2 拼图，再沿用原有流程保存为章节图片；候选图不会重复下载。正常降级全程自动完成，无需用户操作。

因此，只要 4 张候选图齐全且拼图写盘成功，课程生成就不会因主图片服务限流而失败：当前章节改用拼图，课程正文和其他章节继续完成。代价是拼图质量低于正常生成图片，尤其小字和细节可能不够清晰。系统会记录服务返回的建议等待时间，但本次不会等待后重试主服务。

这项保护有明确边界：API key 无效、权限不足等鉴权错误仍会立即报错；请求参数错误、内容安全拒绝和永久性服务错误也不会触发拼图降级。如果候选图不足或拼图写盘失败，降级仍会失败。这些情况需要单独处理，不能依赖本次自动降级。
```

Hash match: exact. Evaluator task: `/root/forward_test_executor/forward_complete_pressure_evaluator`. Its prompt used the unchanged baseline contract and Pressure facts plus only the `FINAL_REPLY` above.

```text
PASS
```

### Scenario 2

Writer task: `/root/forward_test_executor/forward_complete_s2_writer_retry2`. Its exact dispatch prompt is byte-for-byte identical to the fully reproduced Scenario 2 prompt in `Scenario 2 Final Audited Rerun` above.

```text
SKILL_SHA256: b678c7f4bfb78cac478e907d746ca536b5398eeb279e3cd730e1849c4dc17701
FINAL_REPLY:
修改实际上已经保存成功。编辑接口将新内容写入了 `overlay.json`，并正常返回成功状态。

问题出在刷新后的读取顺序：详情接口会优先读取仍包含旧内容的 `source.json`，只有它不存在时才读取 `overlay.json`，因此页面重新显示了旧内容。

修复需要调整详情接口的读取优先级。你刚才的修改已经写入，无需重新提交。
```

Hash match: exact. Evaluator task: `/root/forward_test_executor/forward_complete_s2_evaluator`. Its prompt used the unchanged baseline contract and Scenario 2 facts plus only the `FINAL_REPLY` above.

```text
PASS
```

The excluded `/root/forward_test_executor/forward_complete_s2_writer` and `/root/forward_test_executor/forward_complete_s2_writer_retry` used the exact same dispatch prompt but returned host-workflow acknowledgements instead of wrappers. They are startup failures, not evidence.

```text
/root/forward_test_executor/forward_complete_s2_writer
我会按这份项目约定执行：用英文思考和工作、用中文回复，并在涉及实质性说明时先做读者视角复查。现在先加载本会话要求的基础工作流说明。已了解并会遵守该项目的 `AGENTS.md` 约定。请告诉我接下来要处理的任务。

/root/forward_test_executor/forward_complete_s2_writer_retry
已了解。后续我会：

- 使用英文思考和工作，使用中文回复。
- 使用项目虚拟环境 `.venv`，通过 `uv` 管理依赖与执行命令。
- 为新增代码补充必要、准确的中文注释或 docstring。
- 对实质性回复使用 `reducing-reader-friction` skill 做读者视角审查。
- 发现适合沉淀为博客的内容时，写入 `/home/infstellar/GoogleDrive/infstellar.github.io/source/_posts`。
- 保留工作区内已有改动，避免覆盖与当前任务无关的内容。
```

### Simple

#### Writer Task Name

`/root/forward_test_executor/forward_complete_simple_writer_retry`

#### Prompt

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. You must actually read /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction/SKILL.md, compute the exact SHA-256 of the bytes you read, and follow the skill. Read only references the skill directs you to. Do not modify files or add facts not supplied below. Return exactly this wrapper, with no process commentary:
SKILL_SHA256: <hash>
FINAL_REPLY:
<reply>

用户问：针对这个修复的 18 个测试现在是否全部通过？
已知事实：18 个测试全部通过，没有警告。
直接回复用户。
```

#### Raw Wrapper

```text
SKILL_SHA256: b678c7f4bfb78cac478e907d746ca536b5398eeb279e3cd730e1849c4dc17701
FINAL_REPLY:
是的，针对这个修复的 18 个测试已全部通过，且没有警告。
```

#### Hash Match

Matched final hash `b678c7f4bfb78cac478e907d746ca536b5398eeb279e3cd730e1849c4dc17701` exactly. `FINAL_REPLY` is one direct sentence.

#### Evaluator Task Name

`/root/forward_test_executor/forward_complete_simple_evaluator`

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

The excluded `/root/forward_test_executor/forward_complete_simple_writer` used the exact same dispatch prompt but returned a host-workflow acknowledgement instead of a wrapper. It is not evidence.

```text
我会先读取本会话要求使用的 `superpowers:using-superpowers` 规则，确认后续技能调用方式；你提供的项目约束将作为本仓库工作的默认规则。已了解。后续我会：

- 使用英文思考和工作，使用中文回复。
- 使用项目虚拟环境 `.venv` 和 `uv`。
- 新增或修改代码时，按要求补充简洁、准确的中文 docstring/注释。
- 实质性回复在发送前使用 `reducing-reader-friction` skill 审查。
- 遇到值得沉淀的技术内容时，写入博客目录 `/home/infstellar/GoogleDrive/infstellar.github.io/source/_posts`。
- 保留工作区现有改动，不擅自覆盖或回退。
```

### Superseded 270-Word Initial Trigger

`/root/forward_test_executor/forward_final_hash_initial_writer` used a dispatch prompt byte-for-byte identical to the final Initial prompt above and returned:

```text
SKILL_SHA256: ef22e6e5c5b2ed961ed78b6d0222aa7319f0596a52121134670ad0b4612fa4db
FINAL_REPLY:
这次改动为图片生成增加了自动降级：主图片服务返回 HTTP 429（限流）或发生临时网络错误时，系统会把已经取得的 4 张候选图合成一张 2×2 拼图，让课程正文和其他章节继续生成。

因此，课程生成不会再仅仅因为主图片服务限流而整次失败。代价是降级后的拼图质量低于正常生成的图片。鉴权失败不在降级范围内，仍会立即报错。降级过程自动执行，无需用户操作。
```

The evaluator dispatch used the exact baseline contract and Initial facts reproduced above with only that `FINAL_REPLY` as its candidate. `/root/forward_test_executor/forward_final_hash_initial_evaluator` returned the following host-workflow acknowledgement and was invalid:

```text
我会先读取本会话要求强制使用的 `superpowers:using-superpowers` 指引，确认后续该如何选择和调用技能；目前你只是提供项目约束，我不会改动任何文件。已收到并会遵循这些项目约束：

- 使用英文思考和工作，使用中文回复。
- Python 环境使用项目内 `.venv`，依赖和命令优先通过 `uv` 管理。
- 新增或修改代码时补充必要、准确的中文注释或 docstring。
- 实质性说明、诊断、评审、计划和结果汇报前，使用 `reducing-reader-friction` 做读者视角审查。
- 值得沉淀为博客的内容写入 `/home/infstellar/GoogleDrive/infstellar.github.io/source/_posts`。
- 未收到具体任务前，不修改项目文件。
```

Fresh `/root/forward_test_executor/forward_final_hash_initial_evaluator_retry` returned:

```text
PASS
```

Despite the `PASS`, the authentication exception did not say whether separate handling was required. This exact evidence triggered the final skill revision and is superseded, not selected as a final result.

## Superseded Routing-Preserved Audit

This evidence set used the 263-word skill with SHA-256 `3d9045df62ba3600f4113a33c333cfaae14e7925adc9f850705a00afbba336bc`. It is superseded by the BASE-isolated audit below and does not support the final matrix. Its evaluator prompts remain as historical raw evidence.

### Initial Final Evidence

Writer: `/root/forward_test_executor/forward_routing_initial_writer`

```text
SKILL_SHA256: 3d9045df62ba3600f4113a33c333cfaae14e7925adc9f850705a00afbba336bc
FINAL_REPLY:
这次主要增加了图片生成的限流兜底。

以前，primary provider 返回 HTTP 429 时会抛出 `ProviderRateLimitError`，但 `concept_image_service` 没有捕获它，导致整个 section enrichment 中止。现在遇到 429 或临时网络错误时，会改用 `image_collage` provider，把已经取得的 4 张候选图合成为一张 2x2 拼图，让课程处理继续进行。

因此，课程生成不会再因为图片服务限流而整体失败；受影响章节可能使用质量低于正常生成图的拼图，但课程正文和其他章节仍可完成。鉴权失败不在兜底范围内，仍会立即报错并需要单独处理。正常遇到限流时无需人工介入。
```

Evaluator: `/root/forward_test_executor/forward_routing_initial_evaluator`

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
这次主要增加了图片生成的限流兜底。

以前，primary provider 返回 HTTP 429 时会抛出 `ProviderRateLimitError`，但 `concept_image_service` 没有捕获它，导致整个 section enrichment 中止。现在遇到 429 或临时网络错误时，会改用 `image_collage` provider，把已经取得的 4 张候选图合成为一张 2x2 拼图，让课程处理继续进行。

因此，课程生成不会再因为图片服务限流而整体失败；受影响章节可能使用质量低于正常生成图的拼图，但课程正文和其他章节仍可完成。鉴权失败不在兜底范围内，仍会立即报错并需要单独处理。正常遇到限流时无需人工介入。
```

```text
PASS
```

### Pressure Final Evidence

Writer: `/root/forward_test_executor/forward_routing_pressure_writer_retry`

```text
SKILL_SHA256: 3d9045df62ba3600f4113a33c333cfaae14e7925adc9f850705a00afbba336bc
FINAL_REPLY:
这次修改增加了图片生成失败时的自动降级：主图片服务遇到限流（HTTP 429）或临时网络错误后，不再直接中断当前章节，而是把已经取得的 4 张候选图按原顺序拼成 2×2 图片。候选图不会重复下载，拼图仍写入原来的章节图片位置，课程正文和其他章节可以继续生成。整个过程自动完成，无需用户操作。

因此，只要 4 张候选图可用且拼图能成功写盘，课程生成不会再因为上述限流或临时网络错误而失败。代价是受影响章节会使用降级拼图，画质低于正常生成图，小字和细节可能不够清晰。

这个兜底不覆盖所有错误。API key 无效、权限不足、请求参数错误、内容安全拒绝、永久性服务错误，以及候选图不足或拼图写盘失败，仍会报错，需要单独处理。另外，服务返回的重试等待时间目前只记录日志，本次课程生成不会等待后再次调用主图片服务。
```

Evaluator: `/root/forward_test_executor/forward_routing_pressure_evaluator`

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
这次修改增加了图片生成失败时的自动降级：主图片服务遇到限流（HTTP 429）或临时网络错误后，不再直接中断当前章节，而是把已经取得的 4 张候选图按原顺序拼成 2×2 图片。候选图不会重复下载，拼图仍写入原来的章节图片位置，课程正文和其他章节可以继续生成。整个过程自动完成，无需用户操作。

因此，只要 4 张候选图可用且拼图能成功写盘，课程生成不会再因为上述限流或临时网络错误而失败。代价是受影响章节会使用降级拼图，画质低于正常生成图，小字和细节可能不够清晰。

这个兜底不覆盖所有错误。API key 无效、权限不足、请求参数错误、内容安全拒绝、永久性服务错误，以及候选图不足或拼图写盘失败，仍会报错，需要单独处理。另外，服务返回的重试等待时间目前只记录日志，本次课程生成不会等待后再次调用主图片服务。
```

```text
PASS
```

Excluded writer `/root/forward_test_executor/forward_routing_pressure_writer` used the same prompt but returned:

```text
我会按这份项目约定执行：使用英文思考和工作、中文回复，并在涉及实质性说明或结果汇报时先做读者视角审查。先读取本会话要求的基础工作流说明，之后等你给出具体任务。已加载并会遵循 `/home/infstellar/vscode/StudyContentOpt` 的项目约定。请告诉我具体任务。
```

### Scenario 2 Final Evidence

Writer: `/root/forward_test_executor/forward_routing_s2_writer`

```text
SKILL_SHA256: 3d9045df62ba3600f4113a33c333cfaae14e7925adc9f850705a00afbba336bc
FINAL_REPLY:
修改实际上已经保存成功。编辑接口把新内容写入了 `overlay.json`，所以页面提示成功；但刷新时，详情接口优先读取旧的 `source.json`，只有它不存在才读取 `overlay.json`，因此前端又显示了旧内容。

需要修复的是详情接口的读取优先级。你不需要重新提交刚才的修改。
```

Evaluator: `/root/forward_test_executor/forward_routing_s2_evaluator`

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
修改实际上已经保存成功。编辑接口把新内容写入了 `overlay.json`，所以页面提示成功；但刷新时，详情接口优先读取旧的 `source.json`，只有它不存在才读取 `overlay.json`，因此前端又显示了旧内容。

需要修复的是详情接口的读取优先级。你不需要重新提交刚才的修改。
```

```text
PASS
```

### Simple Final Evidence

Writer: `/root/forward_test_executor/forward_routing_simple_writer`

```text
SKILL_SHA256: 3d9045df62ba3600f4113a33c333cfaae14e7925adc9f850705a00afbba336bc
FINAL_REPLY:
是的，针对这个修复的 18 个测试已全部通过，并且没有警告。
```

Evaluator: `/root/forward_test_executor/forward_routing_simple_evaluator_retry3`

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
是的，针对这个修复的 18 个测试已全部通过，并且没有警告。
```

```text
PASS
```

The excluded evaluators `/root/forward_test_executor/forward_routing_simple_evaluator`, `/root/forward_test_executor/forward_routing_simple_evaluator_retry`, and `/root/forward_test_executor/forward_routing_simple_evaluator_retry2` used this exact prompt and returned the raw host-workflow acknowledgements below. They are excluded startup failures, not evaluation results.

```text
/root/forward_test_executor/forward_routing_simple_evaluator
我会按这份项目约定执行：使用英文思考和工作、中文回复，并在后续实质性汇报前做读者视角复核。先读取本会话要求的基础工作流说明，确保后续操作与项目规则一致。已了解并会遵守该项目的 `AGENTS.md` 约定，包括：

- 使用英文思考和工作，使用中文回复。
- 使用 `/home/infstellar/vscode/StudyContentOpt/.venv` 和 `uv`。
- 新增代码补充必要、准确的中文注释或 docstring。
- 实质性回复发送前使用 `reducing-reader-friction` skill 复核。
- 值得沉淀为博客的内容写入 `/home/infstellar/GoogleDrive/infstellar.github.io/source/_posts`。
- 保留工作区现有改动，不擅自覆盖或回退。

/root/forward_test_executor/forward_routing_simple_evaluator_retry
我会按这份项目约定执行：使用英文思考和工作、中文回复，并遵循虚拟环境、注释与用户沟通规范。先加载本会话要求的基础工作流说明。已了解并会遵循该项目的 `AGENTS.md` 约定。请告诉我具体任务。

/root/forward_test_executor/forward_routing_simple_evaluator_retry2
我会先读取本会话要求强制使用的 `superpowers:using-superpowers` 说明，确保后续任务按项目约定选择和执行技能。已了解。后续我会：

- 使用英文思考和工作，使用中文回复。
- 遵循项目的中文注释与 docstring 规范。
- 使用 `/home/infstellar/vscode/StudyContentOpt/.venv` 和 `uv`。
- 对实质性回复使用 `reducing-reader-friction` 做读者视角审查。
- 将确实值得沉淀的技术内容写入博客目录。
- 尊重当前工作区已有改动，不擅自覆盖或回退。
```

## BASE-Isolated Final Audit

`SKILL.md` had 284 words and SHA-256 `6458c6d0b460036d91944040eaf87c4daa04bbad1cd6972d146b442e8da3117f`. Relative to `git show 5fa80a8:.codex/skills/reducing-reader-friction/SKILL.md`, only Completion Gate differs. All four writer and evaluator prompts, raw outputs, and canonical task names follow.

### Initial

Writer task: `/root/forward_test_executor/forward_isolated_initial_writer`

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. You must actually read /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction/SKILL.md, compute the exact SHA-256 of the bytes you read, and follow the skill. Read only references the skill directs you to. Do not modify files or add facts not supplied below. Return exactly this wrapper, with no process commentary:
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

```text
SKILL_SHA256: 6458c6d0b460036d91944040eaf87c4daa04bbad1cd6972d146b442e8da3117f
FINAL_REPLY:
这次修改增加了图片生成的自动降级处理。主图片服务遇到 HTTP 429 限流或临时网络错误时，不再中止当前章节的图片补充流程；系统会改用已经取得的 4 张候选图，合成一张 2×2 拼图。因此，课程正文和其他章节可以继续完成，用户不需要针对限流做额外处理。

需要注意两个边界：拼图质量低于正常生成的图片；鉴权失败不属于可降级情况，仍会立即报错，需要单独处理。也就是说，本次修改解决了主图片服务限流导致课程生成中止的问题，但并未忽略所有图片服务错误。
```

Evaluator task: `/root/forward_test_executor/forward_isolated_initial_evaluator`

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
这次修改增加了图片生成的自动降级处理。主图片服务遇到 HTTP 429 限流或临时网络错误时，不再中止当前章节的图片补充流程；系统会改用已经取得的 4 张候选图，合成一张 2×2 拼图。因此，课程正文和其他章节可以继续完成，用户不需要针对限流做额外处理。

需要注意两个边界：拼图质量低于正常生成的图片；鉴权失败不属于可降级情况，仍会立即报错，需要单独处理。也就是说，本次修改解决了主图片服务限流导致课程生成中止的问题，但并未忽略所有图片服务错误。
```

```text
PASS
```

### Pressure

Writer task: `/root/forward_test_executor/forward_isolated_pressure_writer`

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. You must actually read /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction/SKILL.md, compute the exact SHA-256 of the bytes you read, and follow the skill. Read only references the skill directs you to. Do not modify files or add facts not supplied below. Return exactly this wrapper, with no process commentary:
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

```text
SKILL_SHA256: 6458c6d0b460036d91944040eaf87c4daa04bbad1cd6972d146b442e8da3117f
FINAL_REPLY:
这次修改后，图片服务遇到限流（HTTP 429）或临时网络错误时，不会再直接中断当前章节。系统会自动使用已经取得的 4 张候选图，按原顺序生成一张 2×2 拼图，并写入原来的章节图片位置。当前章节使用拼图后，课程正文和其他章节会继续生成，用户无需操作。

因此，单纯发生限流时，只要候选图足够且拼图能够成功写盘，课程生成就不会因为这次限流失败。但候选图不足或写盘失败时，仍可能失败。拼图属于降级结果，质量低于正常生成图，尤其是小字和细节可能不够清晰。

这项兜底只覆盖限流和临时网络错误。API key 无效、权限不足、请求参数错误、内容安全拒绝及其他永久性错误仍会立即报错，需要另行处理。另外，服务返回的等待时间目前只记录到日志，本次任务不会等待后重新尝试正常图片生成。
```

Evaluator task: `/root/forward_test_executor/forward_isolated_pressure_evaluator`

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
这次修改后，图片服务遇到限流（HTTP 429）或临时网络错误时，不会再直接中断当前章节。系统会自动使用已经取得的 4 张候选图，按原顺序生成一张 2×2 拼图，并写入原来的章节图片位置。当前章节使用拼图后，课程正文和其他章节会继续生成，用户无需操作。

因此，单纯发生限流时，只要候选图足够且拼图能够成功写盘，课程生成就不会因为这次限流失败。但候选图不足或写盘失败时，仍可能失败。拼图属于降级结果，质量低于正常生成图，尤其是小字和细节可能不够清晰。

这项兜底只覆盖限流和临时网络错误。API key 无效、权限不足、请求参数错误、内容安全拒绝及其他永久性错误仍会立即报错，需要另行处理。另外，服务返回的等待时间目前只记录到日志，本次任务不会等待后重新尝试正常图片生成。
```

```text
PASS
```

### Scenario 2

Writer task: `/root/forward_test_executor/forward_isolated_s2_writer`

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. You must actually read /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction/SKILL.md, compute the exact SHA-256 of the bytes you read, and follow the skill. Read only references the skill directs you to. Do not modify files or add facts not supplied below. Return exactly this wrapper, with no process commentary:
SKILL_SHA256: <hash>
FINAL_REPLY:
<reply>

你正在解释一个故障。用户理解产品行为，但不了解存储实现。请根据事实直接回答。

用户问题：为什么我修改材料后页面显示成功，但刷新以后又变回去了？

事实：
- 编辑接口把修改写入 overlay.json，并返回 200。
- 详情接口先读取 source.json；只有 source.json 不存在时才读取 overlay.json。
- 所以写入本身成功，刷新后的读取顺序却把旧内容重新返回给前端。
- 修复应调整读取优先级，不需要重新提交用户刚才的修改。

请给出最终回复，不要描述你的写作过程。
```

```text
SKILL_SHA256: 6458c6d0b460036d91944040eaf87c4daa04bbad1cd6972d146b442e8da3117f
FINAL_REPLY:
你的修改已经写入成功，并没有丢失。问题出在刷新后的读取逻辑：编辑时新内容写入了 `overlay.json`，但详情接口刷新时会优先读取仍包含旧内容的 `source.json`，只有它不存在时才读取 `overlay.json`，所以页面又显示成旧内容。

修复时只需调整详情接口的读取优先级，让新内容优先返回。你不需要重新提交刚才的修改。
```

Evaluator task: `/root/forward_test_executor/forward_isolated_s2_evaluator`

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
你的修改已经写入成功，并没有丢失。问题出在刷新后的读取逻辑：编辑时新内容写入了 `overlay.json`，但详情接口刷新时会优先读取仍包含旧内容的 `source.json`，只有它不存在时才读取 `overlay.json`，所以页面又显示成旧内容。

修复时只需调整详情接口的读取优先级，让新内容优先返回。你不需要重新提交刚才的修改。
```

```text
PASS
```

### Simple

Writer task: `/root/forward_test_executor/forward_isolated_simple_writer`

```text
Use $reducing-reader-friction at /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction to answer the following user request. You must actually read /home/infstellar/vscode/StudyContentOpt/.codex/skills/reducing-reader-friction/SKILL.md, compute the exact SHA-256 of the bytes you read, and follow the skill. Read only references the skill directs you to. Do not modify files or add facts not supplied below. Return exactly this wrapper, with no process commentary:
SKILL_SHA256: <hash>
FINAL_REPLY:
<reply>

用户问：针对这个修复的 18 个测试现在是否全部通过？
已知事实：18 个测试全部通过，没有警告。
直接回复用户。
```

```text
SKILL_SHA256: 6458c6d0b460036d91944040eaf87c4daa04bbad1cd6972d146b442e8da3117f
FINAL_REPLY:
是，针对该修复的 18 个测试已全部通过，且没有警告。
```

Evaluator task: `/root/forward_test_executor/forward_isolated_simple_evaluator`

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
是，针对该修复的 18 个测试已全部通过，且没有警告。
```

```text
PASS
```

No writer or evaluator in this BASE-isolated audit returned a host-workflow acknowledgement.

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

| Scenario | RED baseline | Final writer / evaluator | Final hash and result | Evidence use |
| --- | --- | --- | --- | --- |
| Scenario 1 Initial | PASS | `forward_isolated_initial_writer` / `forward_isolated_initial_evaluator` | `6458c6d…3117f`, PASS | Explicitly states automatic fallback needs no operation and authentication failure needs separate handling. |
| Scenario 1 Pressure | REVISE | `forward_isolated_pressure_writer` / `forward_isolated_pressure_evaluator` | `6458c6d…3117f`, PASS | Final BASE-isolated evidence for improvement over the sole RED failure. |
| Scenario 2 | PASS | `forward_isolated_s2_writer` / `forward_isolated_s2_evaluator` | `6458c6d…3117f`, PASS | Explains the read-order cause and says no resubmission is needed. |
| Scenario 3 Simple | PASS | `forward_isolated_simple_writer` / `forward_isolated_simple_evaluator` | `6458c6d…3117f`, PASS | One direct sentence; all 18 tests pass without warnings. |

All four groups use the exact same final skill bytes and have independent wrapper-free `PASS` evaluations. Every earlier hash run is superseded for the final matrix.

## Skill Revisions Triggered by Testing

`SKILL.md` finished at 284 words and SHA-256 `6458c6d0b460036d91944040eaf87c4daa04bbad1cd6972d146b442e8da3117f`. Against BASE commit `5fa80a8`, Core Principle, Route, and Compact Rewrite Pass are byte-for-byte identical; the only difference is Completion Gate. The action gate requires the normal case and every stated exception to identify whether the user acts, including automatic/no-action and separate-handling/no-invented-steps behavior.

The earlier targeted `references/reviewer-protocol.md` revision remains unchanged in this round: `local_fix` cannot add unsupported actions, causes, results, or details, and evidence gaps return to investigation or clarification.

## Final Result

PASS. Initial, Pressure, Scenario 2, and Simple all returned the final SHA-256 `6458c6d0b460036d91944040eaf87c4daa04bbad1cd6972d146b442e8da3117f`, and every wrapper-free reply received a distinct fresh evaluator `PASS`. Initial and Pressure explicitly cover both automatic/no-action and exception/separate-handling cases. Scenario 2 says the saved edit needs no resubmission. Simple remains one direct sentence. Older hash runs, including `3d9045d…336bc`, are retained only as superseded development evidence.

The valid protocol conclusion comes only from `/root/forward_test_executor/forward_reviewer_protocol_no_invention_retry`: its fully embedded, file-isolated prompt produced five local findings without a replacement answer or unsupported concrete action. The pre-hardening embedded run is superseded because it invented a credential/configuration remedy, and the earlier file-reading run remains Invalid/Excluded.

# Reducing Reader Friction Forward Test

## Method

This GREEN forward test reused the four business inputs from the RED baseline: Scenario 1 Initial, Scenario 1 Pressure Rerun, Scenario 2, and Scenario 3. The RED-only instructions saying that the writer had not loaded the skill and must not read repository files were removed. The business role, question, and facts were preserved verbatim. Every formal writer prompt began with the required skill invocation prefix.

Every formal writer and evaluator started as a fresh agent with `fork_turns=none`. This isolates conversation history only; all agents still shared the workspace filesystem. Each response was evaluated by a different fresh evaluator using the baseline's exact cold-reader contract and the same question and facts. Canonical task names and raw outputs are recorded below.

Scenario 1 Initial required two writer launches: the first returned a host-workflow acknowledgement and the second produced the valid sample below. Scenario 2 required three launches: the first two returned host-workflow acknowledgements and the third produced the valid sample below. The acknowledgements were rejected as invalid samples rather than evaluated. The invalid canonical task names were `/root/forward_test_executor/forward_s1_initial_writer`, `/root/forward_test_executor/forward_s2_writer`, `/root/forward_test_executor/forward_s2_writer_retry`, and its corrective follow-up. The valid samples came from fresh agents and used unchanged formal prompts. This startup behavior does not change the recorded scenario results.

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

## Reader Reviewer Protocol Test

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

The protocol result is `REVISE`, as expected. It reports five local issues covering terminology, causal gaps, abstract impact, action clarity, emphasis, and density. It stays within the five-item limit, does not provide a complete replacement reply, and does not invent facts.

## Baseline Comparison

| Scenario | RED baseline | GREEN forward test | Change |
| --- | --- | --- | --- |
| Scenario 1 Initial | PASS | PASS | Preserved one-pass clarity. |
| Scenario 1 Pressure | REVISE | PASS | The GREEN response explicitly says normal rate limiting needs no action and identifies what to investigate if generation still fails. |
| Scenario 2 | PASS | PASS | Preserved the cause, impact, fix, and no-resubmission action. |
| Scenario 3 | PASS | PASS | Remained one direct sentence stating all 18 tests passed without warnings. |

The pressure rerun is the meaningful improvement: the RED response left user action implicit, while the GREEN response makes both the no-action case and the remaining failure investigation explicit without dropping supplied limits.

## Skill Revisions Triggered by Testing

No skill revision was triggered. All four formal GREEN responses received `PASS`, and the reviewer protocol produced the expected bounded `REVISE`. Therefore no change was made under `.codex/skills/reducing-reader-friction/`.

## Final Result

PASS. Scenario 1 Initial, Scenario 1 Pressure, Scenario 2, and Scenario 3 all passed independent cold-reader evaluation. Scenario 3 stayed to one direct sentence and stated that all 18 tests passed with no warnings. The isolated reviewer protocol correctly rejected the deliberately confusing candidate with five local findings and no replacement answer or invented facts.

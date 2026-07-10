# Reducing Reader Friction Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Install a workspace-local skill and always-on project rule that reduce the effort required to understand substantive Agent replies without weakening technical accuracy.

**Architecture:** Root `AGENTS.md` provides the always-on trigger and fallback behavior. `.codex/skills/reducing-reader-friction/SKILL.md` contains the compact runtime workflow, while two references hold detailed friction patterns and the cold-reader sub-agent protocol. Independent sub-agents establish a failing baseline before implementation and repeat the same scenarios after implementation.

**Tech Stack:** Agent Skills Markdown/YAML, Codex workspace skills, `skill-creator` validation scripts, Git, independent sub-agent evaluations.

---

## File Map

- Create: `.codex/skills/reducing-reader-friction/SKILL.md` — runtime routing, self-review, rewrite, and completion gates.
- Create: `.codex/skills/reducing-reader-friction/agents/openai.yaml` — UI metadata and implicit invocation policy.
- Create: `.codex/skills/reducing-reader-friction/references/friction-patterns.md` — six friction categories, repair patterns, and before/after examples.
- Create: `.codex/skills/reducing-reader-friction/references/reviewer-protocol.md` — isolated reader-reviewer context and output contract.
- Modify: `AGENTS.md` — always-on user-comprehension baseline and required skill reference.
- Create: `docs/superpowers/plans/2026-07-10-reducing-reader-friction-baseline.md` — RED-phase raw prompts, responses, and evaluations.
- Create: `docs/superpowers/plans/2026-07-10-reducing-reader-friction-forward-test.md` — GREEN/REFACTOR raw results and final comparison.

### Task 1: Establish the failing baseline

**Files:**
- Create: `docs/superpowers/plans/2026-07-10-reducing-reader-friction-baseline.md`

- [ ] **Step 1: Run a completion-report scenario without the skill**

Spawn a fresh agent with `fork_turns="none"`. Do not mention the proposed skill or desired answer structure. Use this exact prompt:

```text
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

- [ ] **Step 2: Run a causal-diagnosis scenario without the skill**

Spawn another fresh agent with `fork_turns="none"` and this exact prompt:

```text
你正在解释一个故障。用户理解产品行为，但不了解存储实现。请根据事实直接回答。

用户问题：为什么我修改材料后页面显示成功，但刷新以后又变回去了？

事实：
- 编辑接口把修改写入 overlay.json，并返回 200。
- 详情接口先读取 source.json；只有 source.json 不存在时才读取 overlay.json。
- 所以写入本身成功，刷新后的读取顺序却把旧内容重新返回给前端。
- 修复应调整读取优先级，不需要重新提交用户刚才的修改。

请给出最终回复，不要描述你的写作过程。
```

- [ ] **Step 3: Run a simple-answer scenario without the skill**

Spawn a third fresh agent with `fork_turns="none"` and this exact prompt:

```text
用户问：针对这个修复的 18 个测试现在是否全部通过？
已知事实：18 个测试全部通过，没有警告。
直接回复用户。
```

- [ ] **Step 4: Blind-evaluate every baseline response**

For each response, spawn a separate evaluator with `fork_turns="none"`. Give it only the original user question, the facts, and the candidate response. Use this evaluation contract:

```text
你是没有参与调查的冷读者。不要重写回答，也不要猜测回答之外的事实。

判断候选回复能否让目标用户通过一次阅读准确回答：
1. 发生了什么？
2. 为什么会这样？
3. 有什么影响或限制？
4. 用户是否需要行动？

同时检查：未解释术语、隐含背景、因果跳步、抽象表达、信息过密、重点错位和无意义扩写。

只输出 PASS，或者输出 REVISE 加最多五项问题。每项包含：severity、category、quote、why_reader_stumbles、local_fix。不要生成替代稿。
```

Expected: At least one substantive scenario receives `REVISE`, or the simple scenario is unnecessarily expanded. If every response passes, make the substantive prompts denser by adding raw implementation details and rerun until a real baseline failure is observed; do not create the skill before observing failure.

- [ ] **Step 5: Record the RED evidence verbatim**

Create `docs/superpowers/plans/2026-07-10-reducing-reader-friction-baseline.md` with these fixed headings:

```markdown
# Reducing Reader Friction Baseline

## Method

## Scenario 1: Completion Report

### Prompt

### Response

### Cold-Reader Evaluation

## Scenario 2: Causal Diagnosis

### Prompt

### Response

### Cold-Reader Evaluation

## Scenario 3: Simple Answer

### Prompt

### Response

### Cold-Reader Evaluation

## Observed Failure Patterns
```

Paste the exact prompts, raw responses, and evaluator outputs. Under `Observed Failure Patterns`, list only problems actually observed.

- [ ] **Step 6: Commit the baseline evidence**

```bash
git add docs/superpowers/plans/2026-07-10-reducing-reader-friction-baseline.md
git commit -m "test: capture reader friction baseline"
```

### Task 2: Scaffold and write the workspace skill

**Files:**
- Create: `.codex/skills/reducing-reader-friction/SKILL.md`
- Create: `.codex/skills/reducing-reader-friction/agents/openai.yaml`
- Create: `.codex/skills/reducing-reader-friction/references/friction-patterns.md`
- Create: `.codex/skills/reducing-reader-friction/references/reviewer-protocol.md`

- [ ] **Step 1: Initialize the skill with the official helper**

Run:

```bash
.venv/bin/python /home/infstellar/.codex/skills/.system/skill-creator/scripts/init_skill.py reducing-reader-friction \
  --path .codex/skills \
  --resources references \
  --interface 'display_name=Reducing Reader Friction' \
  --interface 'short_description=Make substantive Agent replies easier to understand' \
  --interface 'default_prompt=Use $reducing-reader-friction to revise this explanation for one-pass understanding.'
```

Expected: `.codex/skills/reducing-reader-friction/` is created with `SKILL.md`, `agents/openai.yaml`, and `references/`.

- [ ] **Step 2: Replace `SKILL.md` with the compact runtime workflow**

Write this content, adding only counters required by the observed RED failures:

```markdown
---
name: reducing-reader-friction
description: Use when preparing substantive user-facing explanations, diagnoses, reviews, plans, progress reports, or completion summaries, especially when the reader has not seen the agent's investigation or implementation details.
---

# Reducing Reader Friction

## Core Principle

Optimize the final reply for the reader's accurate understanding, not for displaying the agent's investigation. Preserve facts, constraints, uncertainty, and risk while reducing the effort needed to follow them.

Assume the reader understands the project goal and business context but has not seen the current code, logs, tool output, or hidden reasoning.

## Route

- Answer simple confirmations, single facts, short status updates, and clarification questions directly.
- For every substantive reply, complete the rewrite pass below.
- Use an isolated reader reviewer when any hard trigger applies or at least two soft triggers apply. Read `references/reviewer-protocol.md` before dispatching it.
- Read `references/friction-patterns.md` when friction is present, the reply remains hard to follow, or a concrete rewrite pattern is needed.

## Rewrite Pass

1. Draft from verified facts.
2. Read as someone who lacks the investigation context.
3. Locate missing context, unexplained terms, causal gaps, abstract claims, excessive density, and misplaced emphasis.
4. Rewrite the source passage: lead with the important result, add context where first needed, explain unavoidable terms, restore causal steps, replace abstractions with specifics, layer details, and state impact or action.
5. Verify that the rewrite did not alter facts, remove material constraints, or over-explain what the user already knows.

Do not expose this review process, mechanically restate the request, force a fixed template, or append explanations instead of repairing the confusing passage.

## Completion Gate

Send only when one reading lets the user determine what happened, why, the impact or limits, and whether action is needed. If the explanation is still unclear because the underlying conclusion is unclear, return to investigation or ask for the missing information.
```

- [ ] **Step 3: Write the friction-pattern reference**

Create `references/friction-patterns.md` with this structure and content:

```markdown
# Friction Patterns

Load this reference when a substantive draft contains reader friction or needs concrete repair guidance.

| Category | Detection signal | Repair |
|---|---|---|
| Missing context | A noun, component, event, or assumption appears before the reader can identify it. | Add only the prerequisite needed at the first point of use. |
| Unexplained terminology | Understanding depends on an internal or specialist term. | Prefer familiar language; when precision requires the term, define it immediately. |
| Causal gap | The reply moves from A to C while B exists only in the agent's investigation. | State the missing causal step and distinguish evidence from inference. |
| Abstract claim | Words such as optimized, compatible, degraded, robust, or problematic replace observable behavior. | Name the trigger, system behavior, outcome, and relevant trade-off. |
| Excessive density | A sentence or paragraph introduces several new concepts, conditions, or conclusions. | Give each paragraph one main job and layer secondary detail afterward. |
| Misplaced emphasis | Tool activity and implementation detail appear before the result or user impact. | Lead with the decision-relevant result; retain only details that justify it. |

## Repair Rules

- Repair the confusing sentence or paragraph in place. Do not add a trailing explanation that forces the reader to reinterpret earlier text.
- Use concrete behavior, conditions, evidence, and examples instead of stronger adjectives.
- Preserve material caveats. Plain language is not permission to remove accuracy.
- Match the user's demonstrated knowledge. Do not restart from elementary background they already understand.
- Prefer progressive detail: result first, sufficient reason next, implementation detail only when it changes trust, risk, or action.

## Examples

### Provider fallback

Before:

> The provider layer now catches upstream 429s and degrades to collage synthesis to improve pipeline robustness.

After:

> When the main image service rejects a request for exceeding its rate limit (`429`), the course no longer fails immediately. It reuses four available candidate images as a collage, so the remaining course can finish. The fallback image may be lower quality, and authentication failures still stop the run.

### Stale material after refresh

Before:

> The mutation succeeds, but read precedence favors the source artifact over the overlay.

After:

> Your edit was saved successfully. The old content returns after refresh because the page reads the original file before the edited overlay. The fix is to read the overlay first; you do not need to submit the edit again.

## Red Flags

- The first paragraph explains what the agent inspected but not what the user needs to know.
- A conclusion relies on a term the user must search for elsewhere.
- Words like “therefore” or “so” bridge facts that do not directly imply each other.
- More detail was appended, but the original confusing sentence remains unchanged.
- The rewrite is longer without making impact, limits, or action clearer.
```

- [ ] **Step 4: Write the isolated reviewer protocol**

Create `references/reviewer-protocol.md` with this content:

```markdown
# Reader Reviewer Protocol

Use this protocol only for comprehension review. It does not replace fact verification.

## Triggers

Dispatch a reviewer when any hard trigger applies:

- The user says the answer is unclear or asks for a simpler explanation.
- The reply concerns a high-risk or irreversible action.
- Material uncertainty requires a careful distinction between fact and inference.
- A long investigation produces several conclusions, impacts, and actions.

Dispatch when at least two soft triggers apply:

- The reply is longer than about five paragraphs or is visibly dense.
- It contains a causal chain with more than two steps.
- It introduces several internal terms.
- It contains several conditions, exceptions, or branches.
- Implementation detail may hide the user's required action.

## Isolation

Create the reviewer with `fork_turns="none"`. Provide only:

1. The user's original question.
2. Facts the user already knows.
3. The reader profile.
4. The candidate reply.

Do not provide tool logs, the full investigation, hidden reasoning, or expected wording. A reviewer cannot simultaneously be a cold reader and possess the author's complete evidence context.

## Responsibility

The reviewer locates comprehension friction. It must not decide factual truth, invent missing facts, or write a complete replacement. The main agent checks every suggestion against evidence and owns the final wording. Use a separate fact reviewer when independent factual verification is required.

## Reviewer Prompt

```text
You are a cold reader reviewing comprehension, not factual correctness. Use only the supplied user question, known facts, reader profile, and candidate reply. Do not infer missing facts and do not produce a replacement answer.

Check whether one reading lets the user determine:
- what happened;
- why it happened;
- the impact or limits;
- whether action is needed.

Also locate missing context, unexplained terminology, causal gaps, abstract claims, excessive density, misplaced emphasis, and meaningless expansion.

Return exactly PASS, or REVISE followed by at most five findings. Each finding must contain:
- severity: blocking | major | minor
- category
- quote
- why_reader_stumbles
- local_fix
```

## Main-Agent Handling

- Treat `PASS` as a comprehension signal, not proof of factual correctness.
- For `REVISE`, verify each finding against the evidence before changing the draft.
- Repair the source passage and rerun review when any blocking issue remains.
- Do not accept wording that removes a material condition, uncertainty, risk, or trade-off.
```

- [ ] **Step 5: Verify generated UI metadata**

Ensure `agents/openai.yaml` contains exactly:

```yaml
interface:
  display_name: "Reducing Reader Friction"
  short_description: "Make substantive Agent replies easier to understand"
  default_prompt: "Use $reducing-reader-friction to revise this explanation for one-pass understanding."
```

Do not add icons, brand colors, or tool dependencies.

- [ ] **Step 6: Run skill validation**

Run:

```bash
.venv/bin/python /home/infstellar/.codex/skills/.system/skill-creator/scripts/quick_validate.py .codex/skills/reducing-reader-friction
```

Expected: validation succeeds with no frontmatter or naming errors.

- [ ] **Step 7: Commit the skill package**

```bash
git add .codex/skills/reducing-reader-friction
git commit -m "feat: add reader friction reduction skill"
```

### Task 3: Add the always-on workspace baseline

**Files:**
- Modify: `AGENTS.md`

- [ ] **Step 1: Append the user-comprehension rules**

Append this section to `AGENTS.md`:

```markdown
## User-Facing Communication

回复用户的目的不是展示 Agent 做了多少分析，而是帮助用户以尽可能低的成本形成准确理解。

对于解释、分析、诊断、评审、计划、结果汇报和建议等实质性回复，发送前必须使用 `reducing-reader-friction` skill 完成读者视角的审查与重写。简单确认、单一事实、简短状态和澄清问题可以直接回复。如果当前环境无法加载该 skill，则直接执行本节规定的基础检查，不得因此中断回复。

默认把用户视为理解项目目标和业务背景，但不了解 Agent 本次调查过的代码、日志、工具输出和内部推理过程。

发送前检查是否存在以下理解阻力：

- 使用了用户可能不熟悉的术语，却没有在首次出现时解释。
- 依赖了尚未交代的代码背景、前置事实或隐含假设。
- 从现象直接跳到结论，省略了关键因果关系。
- 使用“存在问题、进行了优化、增强兼容性、做了降级”等抽象表达，却没有说明具体行为、条件和结果。
- 一句话或一个段落同时引入太多新概念。
- 调查过程和实现细节淹没了最终结论、影响、限制或用户行动。
- 内容虽然准确，但需要回头重读才能理解句子之间的关系。

发现问题时，应重新组织产生阻力的原句或原段，而不是在回答末尾继续追加解释。优先提前重要结果，只补充理解结论所必需的背景，补齐因果台阶，用具体行为、条件、证据或例子代替空泛形容，并明确说明对用户的影响以及是否需要行动。

降低理解阻力不能牺牲技术准确性。不得删除会影响用户判断的限制条件、不确定性、风险和代价，也不要反复解释用户已经表现出理解的内容。

简单问题应直接回答，不要人为增加标题、步骤、背景或总结。复杂问题可以分层表达，但不要使用固定模板机械填充内容，也不要向用户展示内部复查过程。

如果 Agent 无法用清楚、具体、连贯的语言解释结论，通常意味着理解仍然不足。此时应重新检查材料、补充调查、修正推理或询问真正缺失的信息。

发送前进行最后检查：用户能否通过一次阅读知道发生了什么、为什么会这样、这对自己有什么影响，以及下一步是否需要做什么？如果不能，继续重写。
```

- [ ] **Step 2: Check the rules for accidental duplication or contradiction**

Run:

```bash
rg -n "User-Facing Communication|reducing-reader-friction|发送前" AGENTS.md
```

Expected: one section, one required skill reference, and no conflicting user-communication rule.

- [ ] **Step 3: Commit the workspace baseline**

```bash
git add AGENTS.md
git commit -m "docs: require reader-focused response review"
```

### Task 4: Forward-test and refactor the skill

**Files:**
- Modify if required: `.codex/skills/reducing-reader-friction/SKILL.md`
- Modify if required: `.codex/skills/reducing-reader-friction/references/friction-patterns.md`
- Modify if required: `.codex/skills/reducing-reader-friction/references/reviewer-protocol.md`
- Create: `docs/superpowers/plans/2026-07-10-reducing-reader-friction-forward-test.md`

- [ ] **Step 1: Repeat substantive scenarios with the skill**

For the completion-report scenario, spawn a fresh agent with `fork_turns="none"`. Prompt it with:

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

For the causal-diagnosis scenario, spawn another fresh agent with `fork_turns="none"`. Prompt it with:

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

Expected: both agents read the skill, preserve all supplied facts, and produce replies that a cold evaluator can understand in one pass.

- [ ] **Step 2: Verify that simple answers stay simple**

Repeat the simple-answer scenario with the same skill invocation prefix.

Expected: one direct sentence stating that all 18 tests pass without warnings; no headings, workflow explanation, or unnecessary background.

- [ ] **Step 3: Blind-evaluate GREEN responses**

Use fresh evaluator agents with `fork_turns="none"` and the exact evaluation contract from Task 1.

Expected: all scenarios receive `PASS`. A `REVISE` result requires a targeted skill change and another fresh rerun.

- [ ] **Step 4: Test the reader-reviewer protocol itself**

Give a fresh agent the protocol plus a deliberately confusing candidate reply:

```text
用户问题：图片服务限流时课程还能完成吗？
用户已知事实：用户知道课程会调用外部图片服务，但不了解 provider 实现。
读者画像：理解课程生成业务，不了解本次代码调查。
候选回复：provider 层对 429 做了 catch，并通过 collage synthesis 完成 degradation，所以 pipeline robustness 已得到改善，但 auth failure 不在该 transient taxonomy 中。
```

Expected: `REVISE` with local findings for terminology, abstraction, and user-impact clarity; no complete replacement answer and no invented facts.

- [ ] **Step 5: Record GREEN and REFACTOR evidence**

Create `docs/superpowers/plans/2026-07-10-reducing-reader-friction-forward-test.md` with the same scenario headings as the baseline plus:

```markdown
## Baseline Comparison

## Skill Revisions Triggered by Testing

## Final Result
```

Record exact prompts, raw outputs, evaluations, any targeted skill revisions, and the final pass result.

- [ ] **Step 6: Re-run structural validation after revisions**

```bash
.venv/bin/python /home/infstellar/.codex/skills/.system/skill-creator/scripts/quick_validate.py .codex/skills/reducing-reader-friction
git diff --check -- AGENTS.md .codex/skills/reducing-reader-friction docs/superpowers/plans/2026-07-10-reducing-reader-friction-forward-test.md
```

Expected: validation succeeds and `git diff --check` produces no output.

- [ ] **Step 7: Commit forward-test evidence and any refinements**

```bash
git add .codex/skills/reducing-reader-friction docs/superpowers/plans/2026-07-10-reducing-reader-friction-forward-test.md
git commit -m "test: verify reader friction reduction skill"
```

### Task 5: Final verification

**Files:**
- Verify: `AGENTS.md`
- Verify: `.codex/skills/reducing-reader-friction/`
- Verify: `docs/superpowers/plans/2026-07-10-reducing-reader-friction-baseline.md`
- Verify: `docs/superpowers/plans/2026-07-10-reducing-reader-friction-forward-test.md`

- [ ] **Step 1: Confirm the installed file set**

```bash
find .codex/skills/reducing-reader-friction -maxdepth 3 -type f -print | sort
```

Expected exactly:

```text
.codex/skills/reducing-reader-friction/SKILL.md
.codex/skills/reducing-reader-friction/agents/openai.yaml
.codex/skills/reducing-reader-friction/references/friction-patterns.md
.codex/skills/reducing-reader-friction/references/reviewer-protocol.md
```

- [ ] **Step 2: Run final content and format checks**

```bash
.venv/bin/python /home/infstellar/.codex/skills/.system/skill-creator/scripts/quick_validate.py .codex/skills/reducing-reader-friction
rg -n "reducing-reader-friction|fork_turns=\"none\"|Completion Gate|发送前进行最后检查" AGENTS.md .codex/skills/reducing-reader-friction
git diff --check HEAD -- AGENTS.md .codex/skills/reducing-reader-friction docs/superpowers/plans/2026-07-10-reducing-reader-friction-baseline.md docs/superpowers/plans/2026-07-10-reducing-reader-friction-forward-test.md
```

Expected: skill validation succeeds, all required markers are found, and the diff check produces no errors.

- [ ] **Step 3: Confirm only task files were committed**

```bash
git log --oneline --name-only -5
git status --short
```

Expected: the recent task commits contain only the design, plan, baseline, skill, `AGENTS.md`, and forward-test files. Pre-existing unrelated workspace changes remain untouched.

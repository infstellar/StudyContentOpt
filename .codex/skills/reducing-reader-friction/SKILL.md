---
name: reducing-reader-friction
description: Use when preparing substantive user-facing explanations, diagnoses, reviews, plans, progress reports, or completion summaries, especially when the reader has not seen the agent's investigation or implementation details.
---

# Reducing Reader Friction

## Core Principle

Make the final reply serve the reader's accurate understanding, not display the investigation. Preserve verified facts, constraints, uncertainty, and risk. Assume the reader understands the project's goal and business context but has not seen the code, logs, tool output, or hidden reasoning.

## Route

- Answer simple confirmations, single facts, short status updates, and clarifying questions directly. Do not expand them into a formal explanation.
- Give every substantive user-facing reply a rewrite pass before sending it.
- If any hard trigger or at least two soft triggers in [reviewer-protocol.md](references/reviewer-protocol.md) apply, read that file and create an isolated reviewer.
- If the rewrite reveals reader friction or needs concrete examples, read [friction-patterns.md](references/friction-patterns.md).

## Rewrite Pass

1. Draft from verified facts, including material constraints, uncertainty, and risk.
2. Cold-read the draft as someone who lacks the investigation context.
3. Locate missing context, unexplained terms, causal gaps, abstract claims, excessive density, and misplaced emphasis.
4. Repair each issue where it occurs:
   - Lead with the outcome.
   - Add background and define terms only at first need.
   - Complete the causal chain.
   - Replace abstractions with concrete behavior.
   - Layer detail so the main point remains easy to scan.
   - State the impact and whether the user needs to act, including the condition that changes the answer.
5. Recheck factual support, constraints, and proportional detail. Do not explain more than the reader needs to understand the result and act correctly.

## Do Not

- Expose the review process or hidden reasoning.
- Mechanically restate the user's question.
- Force replies into a fixed template.
- Append a late explanation while leaving the original confusing sentence unrepaired.

## Completion Gate

The reader should understand in one pass:

- What happened.
- Why it happened.
- The impact or limits.
- Whether they need to act, and under what condition.

If the underlying conclusion is unclear, return to the investigation or ask for missing information instead of polishing an unsupported answer.
